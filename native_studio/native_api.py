"""C ABI binding. DSP executes in BlackFX's own C++ binary, not Python."""
import ctypes as C
import os, sys
from dataclasses import asdict
from pathlib import Path
from model import State

class Params(C.Structure):
    _fields_=[("size",C.c_uint32),("flags",C.c_uint32),
              ("gain",C.c_float*10),("freq",C.c_float*10),("q",C.c_float*10)] + [
              (k,C.c_float) for k in ("bass","clarity","preamp","master","width","balance","threshold","ratio","attack_ms","release_ms","ceiling")]

class Meters(C.Structure):
    _fields_=[(k,C.c_float) for k in ("peak_l","peak_r","rms_l","rms_r","limiter_db","compressor_db")]+[
              ("invalid_samples",C.c_uint32),("frames",C.c_uint32)]

def params(state):
    state=State.validated(asdict(state));p=Params()
    p.size=C.sizeof(Params);p.flags=int(state.headroom)|2*int(state.bypass)|4*int(state.compressor)
    p.gain[:]=state.gains;p.freq[:]=state.freqs;p.q[:]=state.qs
    for k,_ in Params._fields_[5:]:setattr(p,k,getattr(state,k))
    return p

class NativeError(RuntimeError):pass

def dll_path():
    name="blackfx_engine.dll" if os.name=="nt" else "libblackfx_engine.so"
    base=Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))
    # Never search arbitrary current working directory or PATH for a DSP DLL.
    for p in (base/name,base/"build"/name,base/"build"/"Release"/name,base/"build"/"native"/"Release"/name):
        if p.is_file():return p
    raise NativeError("Motor nativo no encontrado. Usa el instalador oficial de BlackFX Native o compila el proyecto.")

class Native:
    def __init__(self,path=None):
        try:self.dll=C.CDLL(str(Path(path).resolve() if path else dll_path()))
        except OSError as exc:raise NativeError(f"No se pudo cargar el motor: {exc}") from exc
        d=self.dll;P=C.c_void_p;U=C.c_uint32;I=C.c_int;F=C.POINTER(C.c_float)
        def bind(k,args,res):
            fn=getattr(d,k);fn.argtypes=args;fn.restype=res
        bind("bfx_abi",[],U);bind("bfx_create",[U,U],P);bind("bfx_destroy",[P],None)
        bind("bfx_configure",[P,C.POINTER(Params),I],I);bind("bfx_process",[P,F,U,C.POINTER(Meters)],I)
        bind("bfx_latency",[P],U);bind("bfx_response",[C.POINTER(Params),U,F,F,U,F],I)
        bind("bfx_audio_open",[U,U,C.POINTER(C.c_int32)],P)
        bind("bfx_audio_write",[P,F,U,U],I);bind("bfx_audio_padding",[P],I)
        bind("bfx_audio_error",[P],C.c_int32);bind("bfx_audio_close",[P],None)
        if d.bfx_abi()!=1:raise NativeError("Versión incompatible del motor nativo.")
    def response(self,state,fs,points):
        p=params(state);n=len(points);src=(C.c_float*n)(*points);dst=(C.c_float*n)();trim=C.c_float()
        if self.dll.bfx_response(C.byref(p),fs,src,dst,n,C.byref(trim)):raise NativeError("Respuesta inválida")
        return list(dst),trim.value

class Engine:
    def __init__(self,native,rate,ch,state):
        self.dll=native.dll;self.ch=ch;self.handle=self.dll.bfx_create(rate,ch)
        if not self.handle:raise NativeError("Formato de audio no admitido por el motor")
        try:self.configure(state,True)
        except Exception:self.close();raise
    def configure(self,state,immediate=False):
        p=params(state)
        if self.dll.bfx_configure(self.handle,C.byref(p),int(immediate)):raise NativeError("Parámetros nativos inválidos")
    @property
    def latency(self):return self.dll.bfx_latency(self.handle)
    def process(self,samples):
        if len(samples)%self.ch:raise NativeError("Bloque de audio incompleto")
        n=len(samples)//self.ch;buf=(C.c_float*len(samples))(*samples);m=Meters()
        if self.dll.bfx_process(self.handle,buf,n,C.byref(m)):raise NativeError("Error DSP")
        return buf,m
    def close(self):
        if self.handle:self.dll.bfx_destroy(self.handle);self.handle=None
    def __enter__(self):return self
    def __exit__(self,*_):self.close()

class Audio:
    def __init__(self,native,rate,ch):
        self.dll=native.dll;self.ch=ch;e=C.c_int32()
        self.handle=self.dll.bfx_audio_open(rate,ch,C.byref(e))
        if not self.handle:raise NativeError(f"WASAPI no pudo abrir la salida predeterminada (0x{e.value&0xffffffff:08X}).")
    def error(self):return NativeError(f"WASAPI: 0x{self.dll.bfx_audio_error(self.handle)&0xffffffff:08X}. Revisa la salida de Windows.")
    def write(self,buf,offset,n):
        ptr=C.cast(C.byref(buf,offset*self.ch*C.sizeof(C.c_float)),C.POINTER(C.c_float))
        result=self.dll.bfx_audio_write(self.handle,ptr,n,100)
        if result<0:raise self.error()
        return result
    def padding(self):
        n=self.dll.bfx_audio_padding(self.handle)
        if n<0:raise self.error()
        return n
    def close(self):
        if self.handle:self.dll.bfx_audio_close(self.handle);self.handle=None
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
