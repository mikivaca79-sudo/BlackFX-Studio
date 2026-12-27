"""Safe file integration with an existing Equalizer APO installation.
Never changes endpoint defaults, Registry, device drivers, ACLs or services.
"""
from pathlib import Path
import os, re, time, platform
from engine import atomic_write, HOME, render, State

FILE="BlackFXDirect.filters.txt"
BEGIN=b"# BEGIN BLACKFX DIRECT 4.0"
END=b"# END BLACKFX DIRECT 4.0"
HEADER=b"# BlackFX Direct 4.0 | managed file; do not hand-edit"
BLOCK=b"\n".join((BEGIN,b"Device: all",b"Stage: post-mix",b"Channel: all",b"Include: "+FILE.encode(),END))
class IntegrationError(RuntimeError):pass

def installation():
    """Return (engine location, config location), validating the actual DLL."""
    if platform.system()!="Windows":return None
    import winreg
    default_dirs=[]
    for key in ("ProgramW6432","ProgramFiles","ProgramFiles(x86)"):
        if os.environ.get(key):
            default_dirs.append(Path(os.environ[key])/"EqualizerAPO")
    for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
        values={}
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"SOFTWARE\EqualizerAPO",0,winreg.KEY_READ|view) as k:
                for key in ("ConfigPath","InstallPath"):
                    try:
                        value=winreg.QueryValueEx(k,key)[0]
                        if isinstance(value,str) and value.strip():
                            p=Path(os.path.expandvars(value))
                            if p.is_absolute():values[key]=p
                    except OSError:pass
        except OSError:continue
        candidates=[values["InstallPath"]] if "InstallPath" in values else default_dirs
        for install in candidates:
            config=values.get("ConfigPath",install/"config")
            if (install/"EqualizerAPO.dll").is_file() and (config/"config.txt").is_file():
                return install,config
    for install in default_dirs:
        config=install/"config"
        if (install/"EqualizerAPO.dll").is_file() and (config/"config.txt").is_file():
            return install,config
    return None

def locate():
    found=installation()
    return found[1] if found else None

def split_block(data):
    """Return prefix/block/suffix, preserving all unrelated bytes exactly.
    Refuse duplicate, malformed or externally edited managed markers.
    """
    if data.startswith((b"\xff\xfe",b"\xfe\xff")) or b"\0" in data:
        raise IntegrationError("config.txt usa una codificación no compatible; no se modificó.")
    if BEGIN not in data and END not in data:
        if re.search(rb"(?im)^\s*Include\s*:\s*.*BlackFXDirect\.filters\.txt\s*$",data):
            raise IntegrationError("Ya existe una inclusión de BlackFX sin nuestros marcadores. Revisa config.txt.")
        return data,None,b""
    if data.count(BEGIN)!=1 or data.count(END)!=1:
        raise IntegrationError("Marcadores BlackFX duplicados o dañados; no se modificó config.txt.")
    pos=data.find(BEGIN);end=data.find(END)+len(END)
    if end<pos or (pos and data[pos-1:pos]!=b"\n"):
        raise IntegrationError("Marcadores BlackFX inválidos.")
    content=data[pos:end].replace(b"\r\n",b"\n")
    if content!=BLOCK:
        raise IntegrationError("El bloque BlackFX fue editado externamente; no se sobrescribió.")
    remainder=data[end:]
    if remainder.startswith(b"\r\n"):end+=2
    elif remainder.startswith(b"\n"):end+=1
    return data[:pos],data[pos:end],data[end:]

def is_factory_example(data):
    """Only recognize the upstream standard sample, not arbitrary user filters."""
    try:
        lines=[line.strip() for line in data.decode("utf-8-sig").splitlines() if line.strip()]
    except UnicodeError:
        return False
    if lines[:2] != ["Preamp: -6 dB","Include: example.txt"]:
        return False
    if len(lines)==2:
        return True
    if len(lines)!=3 or not lines[2].startswith("GraphicEQ:"):
        return False
    try:
        points=[tuple(map(float,part.split())) for part in lines[2].split(":",1)[1].split(";")]
        return bool(points) and all(len(pair)==2 and 20<=pair[0]<=20000 and pair[1]==0 for pair in points)
    except ValueError:
        return False

class Backend:
    def __init__(self,root,backup_dir=None):
        self.root=Path(root);self.config=self.root/"config.txt";self.target=self.root/FILE
        self.backup_dir=Path(backup_dir or (HOME/"backups"))
    def status(self):
        data=self.config.read_bytes()
        prefix,block,suffix=split_block(data)
        if block and suffix.strip():
            raise IntegrationError("El bloque BlackFX debe ser el último de config.txt. No se tocaron otros filtros.")
        if self.target.exists() and not self.target.read_bytes().startswith(HEADER):
            raise IntegrationError("El archivo BlackFXDirect.filters.txt ya existe y no pertenece a BlackFX.")
        return bool(block)
    def _backup(self,data):
        self.backup_dir.mkdir(parents=True,exist_ok=True)
        backup=self.backup_dir/f"config-{time.time_ns()}.txt"
        # Exclusive creation, exact bytes.
        with backup.open("xb") as f:f.write(data)
        return backup
    def attach(self, fresh=False):
        if self.status():return False
        data=self.config.read_bytes()
        prefix,block,suffix=split_block(data)
        if block:return False
        self._backup(data)
        base=(b"# BlackFX Studio: fresh motor; upstream example backed up.\n" if fresh and is_factory_example(data) else data)
        atomic_write(self.target,render(State.flat(),False))
        # Never modify external changes between read and write.
        if self.config.read_bytes()!=data:raise IntegrationError("config.txt cambió mientras se preparaba BlackFX. Reintenta.")
        nl=b"\r\n" if b"\r\n" in base else b"\n"
        gap=b"" if not base or base.endswith(b"\n") else nl
        atomic_write(self.config,base+gap+BLOCK.replace(b"\n",nl)+nl)
        return True
    def mode(self):
        if not self.status() or not self.target.is_file():return "disabled"
        data=self.target.read_bytes()
        if b"# State: test" in data:return "test"
        if b"# State: enabled" in data:return "enabled"
        return "disabled"
    def apply(self,state,enabled=True,test=False):
        if not self.status():raise IntegrationError("Primero integra BlackFX con Equalizer APO.")
        data=render(state,enabled,test)
        if self.target.exists() and self.target.read_bytes()==data:return False
        atomic_write(self.target,data);return True
    def disable(self):
        return self.apply(State.flat(),False)
    def detach(self):
        """Only remove our exact own block: preserve all other config lines."""
        data=self.config.read_bytes();prefix,block,suffix=split_block(data)
        if not block:return False
        if self.target.exists() and not self.target.read_bytes().startswith(HEADER):
            raise IntegrationError("El archivo BlackFX fue reemplazado externamente.")
        self._backup(data)
        if self.config.read_bytes()!=data:raise IntegrationError("config.txt cambió mientras se retiraba el bloque.")
        atomic_write(self.config,prefix+suffix)
        # Leave harmless managed file until user chooses to remove it; it is no longer included.
        return True
