"""Validated UI state and private, per-user profiles. No Windows audio changes."""
from dataclasses import dataclass, field, asdict
from pathlib import Path
import math, os, json, tempfile
FREQS=(31,62,125,250,500,1000,2000,4000,8000,16000)
HOME=Path(os.environ.get("LOCALAPPDATA") or Path.home())/"BlackFX Studio Native"
SETTINGS=HOME/"settings.json"

def number(value,lo,hi,default):
    try:
        x=float(value)
        return max(lo,min(hi,x)) if math.isfinite(x) else default
    except (TypeError,ValueError,OverflowError):return default

def vector(v,base,lo,hi):
    if not isinstance(v,(tuple,list)) or len(v)!=10:return list(base)
    return [number(x,lo,hi,d) for x,d in zip(v,base)]

@dataclass
class State:
    gains:list=field(default_factory=lambda:[0.]*10)
    freqs:list=field(default_factory=lambda:list(FREQS))
    qs:list=field(default_factory=lambda:[1.4]*10)
    bass:float=0
    clarity:float=0
    preamp:float=0
    master:float=70
    width:float=100
    balance:float=0
    threshold:float=-18
    ratio:float=2
    attack_ms:float=10
    release_ms:float=150
    ceiling:float=-1
    headroom:bool=True
    bypass:bool=False
    compressor:bool=False
    @classmethod
    def validated(cls,d):
        if not isinstance(d,dict):return cls()
        s=cls(vector(d.get("gains"),[0.]*10,-12,12),vector(d.get("freqs"),FREQS,20,18000),vector(d.get("qs"),[1.4]*10,.2,8))
        for name,lo,hi in (("bass",-12,12),("clarity",-12,12),("preamp",-24,6),("master",0,100),("width",0,150),("balance",-100,100),("threshold",-48,0),("ratio",1,12),("attack_ms",1,100),("release_ms",20,1000),("ceiling",-6,-.1)):
            setattr(s,name,number(d.get(name),lo,hi,getattr(s,name)))
        s.headroom=d.get("headroom") is not False;s.bypass=d.get("bypass") is True;s.compressor=d.get("compressor") is True
        return s

def load(path=SETTINGS):
    try:d=json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError,ValueError):return State(),{}
    if not isinstance(d,dict):return State(),{}
    raw=d.get("presets",{});ps={}
    if isinstance(raw,dict):
        for k,v in list(raw.items())[:64]:
            if isinstance(k,str) and 0<len(k)<=48 and isinstance(v,dict):ps[k]=asdict(State.validated(v))
    return State.validated(d.get("state")),ps

def save(s,presets,path=SETTINGS):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".blackfx-",suffix=".tmp",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump({"state":asdict(s),"presets":presets},f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass
