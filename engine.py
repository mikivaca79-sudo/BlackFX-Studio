"""BlackFX Direct: pure Python control model; Equalizer APO runs the audio DSP."""
from dataclasses import dataclass, asdict
import json, math, cmath, os, tempfile
from pathlib import Path

FREQS=(31,62,125,250,500,1000,2000,4000,8000,16000)
DEFAULT_Q=1.4
HOME=Path(os.environ.get("LOCALAPPDATA") or Path.home())/"BlackFX Direct"
SETTINGS=HOME/"settings.json"

def clamp(v,lo,hi,default):
    try:
        n=float(v)
        return max(lo,min(hi,n)) if math.isfinite(n) else default
    except (TypeError,ValueError,OverflowError):return default

def vector(v,base,lo,hi):
    if not isinstance(v,(list,tuple)) or len(v)!=10:return list(base)
    return [clamp(x,lo,hi,d) for x,d in zip(v,base)]

@dataclass
class State:
    gains:list
    freqs:list
    qs:list
    bass:float=0.
    clarity:float=0.
    preamp:float=0.
    master:float=100.
    width:float=100.
    balance:float=0.
    headroom:bool=True
    bypass:bool=False
    @classmethod
    def flat(cls):return cls([0.]*10,list(FREQS),[DEFAULT_Q]*10)
    @classmethod
    def from_dict(cls,d):
        if not isinstance(d,dict):return cls.flat()
        return cls(vector(d.get("gains"),[0.]*10,-12,12),
                   vector(d.get("freqs"),FREQS,20,18000),
                   vector(d.get("qs"),[DEFAULT_Q]*10,.2,8),
                   clamp(d.get("bass"),-12,12,0),clamp(d.get("clarity"),-12,12,0),
                   clamp(d.get("preamp"),-18,6,0),clamp(d.get("master"),0,100,100),
                   clamp(d.get("width"),0,150,100),clamp(d.get("balance"),-100,100,0),
                   d.get("headroom") is not False,d.get("bypass") is True)

def atomic_write(path, payload):
    """Write on same filesystem and replace; no modification of unrelated files."""
    path=Path(path)
    fd,tmp=tempfile.mkstemp(prefix=".blackfx-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(payload);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass

def load_settings(path=SETTINGS):
    try:d=json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError):return State.flat(),{},False,False
    if not isinstance(d,dict):return State.flat(),{},False,False
    presets={}
    raw=d.get("presets",{})
    if isinstance(raw,dict):
        for name,value in list(raw.items())[:64]:
            if isinstance(name,str) and 0<len(name)<=48 and isinstance(value,dict):
                presets[name]=asdict(State.from_dict(value))
    # Only the explicit user action enables audio; no blind route switch on startup.
    return State.from_dict(d.get("state")),presets,d.get("enabled") is True,d.get("auto_start") is True

def save_settings(state,presets,enabled,path=SETTINGS,auto_start=False):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    atomic_write(path,json.dumps({"state":asdict(state),"presets":presets,"enabled":bool(enabled),"auto_start":bool(auto_start)},ensure_ascii=False,indent=2).encode())

def filters(s):
    if s.bypass:return []
    bands=[("PK",f,g,q) for f,g,q in zip(s.freqs,s.gains,s.qs) if abs(g)>.000001]
    if s.bass:bands.append(("LS",110.,s.bass,math.sqrt(.5)))
    if s.clarity:bands.append(("PK",3800.,s.clarity,.65))
    return bands

def biquad(kind,f,db,q,fs):
    """RBJ cookbook: same peaking / low-shelf shapes sent to Equalizer APO."""
    A=10**(db/40);w=2*math.pi*f/fs;c=math.cos(w);si=math.sin(w)
    if kind=="PK":
        a=si/(2*q)
        b=(1+a*A,-2*c,1-a*A);den=(1+a/A,-2*c,1-a/A)
    else:
        alpha=si/math.sqrt(2);t=2*math.sqrt(A)*alpha
        b=(A*((A+1)-(A-1)*c+t),2*A*((A-1)-(A+1)*c),A*((A+1)-(A-1)*c-t))
        den=((A+1)+(A-1)*c+t,-2*((A-1)+(A+1)*c),(A+1)+(A-1)*c-t)
    return b,den

def response(s,points,fs=48000):
    bank=[biquad(k,f,g,q,fs) for k,f,g,q in filters(s) if f<fs/2]
    result=[]
    for f in points:
        z=cmath.exp(-2j*math.pi*min(f,fs*.499999)/fs);z2=z*z;h=1.
        for b,a in bank:
            h*=abs((b[0]+b[1]*z+b[2]*z2)/(a[0]+a[1]*z+a[2]*z2))
        result.append(20*math.log10(max(h,1e-15))+(0 if s.bypass else s.preamp))
    return result

def headroom_db(s):
    if not s.headroom or s.bypass:return 0.
    # Estimate actual cascade, including adjacent band overlap. No true peak guarantee.
    pts=[20*1000**(i/383) for i in range(384)] + [f for _,f,_,_ in filters(s)]
    gain=max(max(response(s,pts,fs)) for fs in (44100,48000,96000))
    width_gain=20*math.log10(max(1.,s.width/100))
    return max(0.,gain+width_gain)

def preamp_db(s):
    # 0 is near-silence (not endpoint mute); bypass preserves user control.
    master=20*math.log10(max(.000001,s.master/100))
    return master+(0 if s.bypass else s.preamp-headroom_db(s))

def render(s,enabled=True,test=False):
    """ASCII-only official config commands. Post-mix only, never capture."""
    s=State.from_dict(asdict(s))
    lines=["# BlackFX Direct 4.0 | managed file; do not hand-edit",
           "Stage: post-mix","Channel: all"]
    if not enabled:
        return ("\n".join(lines+["# State: disabled","# BlackFX bypassed at APO level",""])).encode("ascii")
    if test:lines += ["# State: test","Preamp: -12.00 dB"]
    else:
        lines += ["# State: enabled",f"Preamp: {preamp_db(s):.5f} dB"]
        for k,f,g,q in filters(s):
            # Guard Nyquist dynamically: APO uses actual audio device rate.
            lines += [f"If: sampleRate > {2*f:.3f}"]
            if k=="PK":lines.append(f"Filter: ON PK Fc {f:.3f} Hz Gain {g:.4f} dB Q {q:.5f}")
            else:lines.append(f"Filter: ON LS Fc {f:.3f} Hz Gain {g:.4f} dB")
            lines += ["EndIf:"]
        if not s.bypass and (s.width!=100 or s.balance!=0):
            w=s.width/100;m=(1+w)/2;d=(1-w)/2
            ll=1-max(0,s.balance/100);rr=1+min(0,s.balance/100)
            def term(a,ch):return f"{a:.7f}*{ch}"
            # Simultaneous assignment, only when two output channels exist.
            lines += ["If: outputChannelCount == 2",
                      f"Copy: L={term(ll*m,'L')}+{term(ll*d,'R')} R={term(rr*d,'L')}+{term(rr*m,'R')}",
                      "EndIf:"]
    return ("\n".join(lines)+"\n").encode("ascii")
