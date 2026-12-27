"""Read-only Windows Core Audio default multimedia output (no routing changes)."""
from dataclasses import dataclass
import os, ctypes as C, uuid

@dataclass(frozen=True)
class Output:
    name: str
    endpoint_id: str = ""
    error: str = ""

    @property
    def likely_virtual(self):
        n = self.name.casefold()
        return any(k in n for k in ("vb-audio", "cable input", "voicemeeter", "fxsound", "virtual audio", "virtual cable"))

class GUID(C.Structure):
    _fields_ = [("data", C.c_ubyte * 16)]
    @classmethod
    def parse(cls, value):
        return cls.from_buffer_copy(uuid.UUID(value).bytes_le)

class PROPERTYKEY(C.Structure):
    _fields_ = [("fmtid", GUID), ("pid", C.c_uint32)]

class PROPVARIANT(C.Structure):
    # VT and three reserved words, then aligned 16-byte union on Windows x64.
    _fields_ = [("vt", C.c_uint16), ("reserved", C.c_uint16 * 3),
                ("pointer", C.c_void_p), ("extra", C.c_void_p)]

def output():
    if os.name != "nt":
        return Output("No disponible en este sistema", error="Core Audio solo está disponible en Windows.")
    ole = C.OleDLL("ole32")
    raw = C.WinDLL("ole32")
    HRESULT = C.c_int32
    p = C.c_void_p
    raw.CoInitializeEx.argtypes = [p, C.c_uint32]
    raw.CoInitializeEx.restype = HRESULT
    raw.CoUninitialize.argtypes = []
    raw.CoUninitialize.restype = None
    raw.CoTaskMemFree.argtypes = [p]
    raw.CoTaskMemFree.restype = None
    raw.PropVariantClear.argtypes = [C.POINTER(PROPVARIANT)]
    raw.PropVariantClear.restype = HRESULT
    ole.CoCreateInstance.argtypes = [C.POINTER(GUID), p, C.c_uint32, C.POINTER(GUID), C.POINTER(p)]
    ole.CoCreateInstance.restype = HRESULT
    enum, device, store, identifier = p(), p(), p(), p()
    pv = PROPVARIANT()
    initialized = False

    def method(obj, index, result_type, *argtypes):
        table = C.cast(obj, C.POINTER(C.POINTER(p))).contents
        return C.WINFUNCTYPE(result_type, p, *argtypes)(table[index])
    def check(hr):
        if hr < 0:
            raise OSError(f"Core Audio: 0x{hr & 0xffffffff:08X}")
    try:
        hr = raw.CoInitializeEx(None, 2)
        initialized = hr in (0, 1)
        # RPC_E_CHANGED_MODE: another component already initialized COM on this thread.
        if not initialized and (hr & 0xffffffff) != 0x80010106:
            check(hr)
        clsid = GUID.parse("BCDE0395-E52F-467C-8E3D-C4579291692E")
        iid = GUID.parse("A95664D2-9614-4F35-A746-DE8DB63617E6")
        check(ole.CoCreateInstance(C.byref(clsid), None, 1, C.byref(iid), C.byref(enum)))
        # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender, eMultimedia).
        check(method(enum, 4, HRESULT, C.c_int, C.c_int, C.POINTER(p))(enum, 0, 1, C.byref(device)))
        check(method(device, 5, HRESULT, C.POINTER(p))(device, C.byref(identifier)))
        endpoint_id = C.wstring_at(identifier) if identifier else ""
        check(method(device, 4, HRESULT, C.c_uint32, C.POINTER(p))(device, 0, C.byref(store)))
        key = PROPERTYKEY(GUID.parse("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14)
        check(method(store, 5, HRESULT, C.POINTER(PROPERTYKEY), C.POINTER(PROPVARIANT))(store, C.byref(key), C.byref(pv)))
        name = C.wstring_at(pv.pointer) if pv.vt == 31 and pv.pointer else "Salida predeterminada"
        return Output(name, endpoint_id)
    except Exception as exc:
        return Output("No se pudo consultar la salida", error=str(exc))
    finally:
        raw.PropVariantClear(C.byref(pv))
        if identifier:
            raw.CoTaskMemFree(identifier)
        for obj in (store, device, enum):
            if obj:
                method(obj, 2, C.c_uint32)(obj)
        if initialized:
            raw.CoUninitialize()
