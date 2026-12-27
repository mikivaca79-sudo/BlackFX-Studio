"""Streaming PCM WAV input and atomic 24-bit WAV export. No codec downloads."""
from pathlib import Path
import array, sys, wave, os, math, tempfile, random, struct
from dataclasses import dataclass
from native_api import Engine
BLOCK=2048

class Cancelled(Exception):pass

@dataclass(frozen=True)
class Info:
    path:Path
    rate:int
    channels:int
    width:int
    frames:int

def riff_data_size(path):
    # Validate declared chunk boundaries before accepting a WAV, including
    # files truncated by fewer bytes than the size of their headers.
    total=path.stat().st_size
    with path.open("rb") as f:
        header=f.read(12)
        if len(header)!=12 or header[:4]!=b"RIFF" or header[8:]!=b"WAVE":raise ValueError("Se requiere RIFF/WAVE PCM.")
        end=struct.unpack_from("<I",header,4)[0]+8
        if end>total or end<12:raise ValueError("Encabezado RIFF truncado.")
        for _ in range(10000):
            pos=f.tell()
            if pos+8>end:break
            kind,n=struct.unpack("<4sI",f.read(8))
            stop=f.tell()+n
            if stop>end:raise ValueError("Bloque WAV truncado.")
            if kind==b"data":return n
            f.seek(stop+(n&1))
    raise ValueError("No se encontró un bloque de datos WAV válido.")

def inspect(path):
    p=Path(path).resolve(strict=True)
    try:
        with wave.open(str(p),"rb") as f:
            ch,width,rate,frames=f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes()
            if ch not in (1,2) or width not in (1,2,3,4) or not 8000<=rate<=192000 or frames<1 or f.getcomptype()!="NONE":
                raise ValueError("Admite WAV PCM mono/estéreo de 8, 16, 24 o 32 bits, 8–192 kHz.")
            if frames*ch*width!=riff_data_size(p):raise ValueError("WAV incompleto o encabezado inválido.")
            return Info(p,rate,ch,width,frames)
    except (wave.Error,EOFError) as exc:raise ValueError(f"WAV PCM inválido o formato no admitido: {exc}") from exc

def decode(raw,width):
    if len(raw)%width:raise ValueError("Muestra WAV incompleta")
    if width==1:return [(v-128)/128 for v in raw]
    if width in (2,4):
        a=array.array("h" if width==2 else "i");a.frombytes(raw)
        if sys.byteorder!="little":a.byteswap()
        scale=float(1<<(width*8-1));return [v/scale for v in a]
    return [int.from_bytes(raw[i:i+3],"little",signed=True)/8388608 for i in range(0,len(raw),3)]

def blocks(info):
    with wave.open(str(info.path),"rb") as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth(),f.getnframes())!=(info.rate,info.channels,info.width,info.frames):
            raise ValueError("El archivo cambió desde que se abrió.")
        left=info.frames
        while left:
            count=min(left,BLOCK);raw=f.readframes(count)
            if len(raw)!=count*info.width*info.channels:raise ValueError("WAV truncado durante lectura.")
            left-=count;yield decode(raw,info.width)

def pcm24(samples,rng=None):
    # Optional TPDF dither at one LSB, applied only on export.
    out=bytearray(len(samples)*3)
    for i,v in enumerate(samples):
        if not math.isfinite(v):v=0
        noise=(rng.random()-rng.random()) if rng else 0.
        # Preserve exact digital silence in the absence of signal.
        if v==0:noise=0.
        q=max(-8388608,min(8388607,round(v*8388608+noise)))
        out[i*3:i*3+3]=q.to_bytes(3,"little",signed=True)
    return out

def export(native,info,state,destination,stop,progress=lambda *_:None):
    path=Path(destination).resolve()
    if path==info.path or path.exists():raise FileExistsError("Elige un archivo de salida nuevo; BlackFX no sobrescribe archivos.")
    path.parent.mkdir(parents=True,exist_ok=True)
    if info.frames*info.channels*3>0xFFFFFFFF-64:raise ValueError("El WAV de salida excedería el límite RIFF de 4 GiB.")
    fd,tmp=tempfile.mkstemp(prefix=".blackfx-render-",suffix=".wav",dir=path.parent);os.close(fd)
    try:
        with Engine(native,info.rate,info.channels,state) as engine, wave.open(tmp,"wb") as f:
            f.setnchannels(info.channels);f.setsampwidth(3);f.setframerate(info.rate)
            delay=engine.latency;drop=delay;written=0;rng=random.Random()
            def consume(block):
                nonlocal drop,written
                if stop.is_set():raise Cancelled()
                buf,m=engine.process(block)
                n=len(buf)//info.channels;start=min(n,drop);drop-=start
                take=min(n-start,info.frames-written)
                if take:
                    part=buf[start*info.channels:(start+take)*info.channels]
                    f.writeframesraw(pcm24(part,rng));written+=take;progress(written/info.frames,m)
            for b in blocks(info):consume(b)
            consume([0.0]*(delay*info.channels))
            if written!=info.frames:raise RuntimeError("La exportación no conservó la duración.")
        if stop.is_set():raise Cancelled()
        # Exclusive publication, no race overwriting a user-created file.
        # Same-directory hard link on NTFS/ext4; if unsupported, fail safely.
        os.link(tmp,path)
    finally:
        try:os.unlink(tmp)
        except FileNotFoundError:pass
    return path
