"""Make a compile-only render-endpoint experiment from a pinned MS-PL reference.

Never installs a driver, changes system settings, creates a certificate or signs.
Operate on a disposable checkout of the official Microsoft sample.
"""
from pathlib import Path
import argparse
import re
import subprocess

PIN = "bc620750290b6bd463a8168ade5e54255ab9cac7"
SAMPLE = Path("audio/simpleaudiosample/Source")


def replace(s, old, new="", count=1):
    if s.count(old) != count:
        raise ValueError(f"Unexpected reference content: {old[:100]!r}")
    return s.replace(old, new)


def between(s, start, end, new=""):
    if s.count(start) != 1:
        raise ValueError(f"Unexpected start marker: {start[:100]!r}")
    a = s.index(start)
    b = s.index(end, a + len(start))
    return s[:a] + new + s[b:]


def match(s, pattern, new="", count=1):
    result, n = re.subn(pattern, new, s, flags=re.MULTILINE | re.DOTALL)
    if n != count:
        raise ValueError(f"Unexpected regex count {n}: {pattern[:100]!r}")
    return result


def prepare(root):
    source = root / SAMPLE
    changes = {}
    encodings = {}

    def read(path):
        raw = (source / path).read_bytes()
        # .inx is UTF-16LE with BOM in the WDK checkout. The GitHub API
        # can expose it as UTF-8 when inspecting text; preserve disk encoding.
        encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
        encodings[path] = encoding
        return raw.decode(encoding).replace("\r\n", "\n")

    def save(path, text):
        changes[path] = text

    p = "Main/adapter.cpp"
    s = read(p)
    s = match(s, r"^DWORD g_(DoNotCreateDataFiles|DisableToneGenerator) =[^\n]*\n", count=2)
    s = match(s, r"^[^\n]*L\"(?:DoNotCreateDataFiles|DisableToneGenerator)\"[^\n]*\n", count=2)
    s = match(s, r"^ *DPF\(D_VERBOSE, \(\"(?:DoNotCreateDataFiles|DisableToneGenerator):[^\n]*\n", count=2)
    s = between(s, '#pragma code_seg("PAGE")\nNTSTATUS\nInstallEndpointCaptureFilters(',
                '//=============================================================================\n#pragma code_seg("PAGE")\nNTSTATUS\nStartDevice')
    s = between(s, "    //\n    // Install wave+topology filters for capture devices", "\nExit:")
    save(p, s)

    p = "Filters/minipairs.h"
    s = read(p)
    s = between(s, "//\n// Capture miniports.", "//=============================================================================\n//\n// Render miniport pairs.")
    s = between(s, "//=============================================================================\n//\n// Capture miniport pairs.", "//=============================================================================\n//\n// Total miniports")
    s = replace(s, "((g_cRenderEndpoints + g_cCaptureEndpoints) * 2)", "(g_cRenderEndpoints * 2)")
    s = match(s, r'^#include "micarray[^\n]*\n', count=3)
    save(p, s)

    p = "Main/common.cpp"
    s = read(p)
    s = replace(s, '#include "savedata.h"\n')
    s = match(s, r'^[^\n]*CSaveData::m_p(?:WorkItems|DeviceObject)[^\n]*\n', count=2)
    s = replace(s, "    CSaveData::DestroyWorkItems();\n")
    s = between(s, "    //\n    // Initialize SaveData class.", "Done:")
    save(p, s)

    p = "Main/minwavertstream.cpp"
    s = read(p)
    s = between(s, "NTSTATUS CMiniportWaveRTStream::ReadRegistrySettings()", "NTSTATUS\nCMiniportWaveRTStream::Init")
    s = between(s, "    if (m_bCapture)\n    {\n        ReadRegistrySettings();", "    //\n    // Register this stream.")
    s = between(s, "    if (!m_bCapture && (!g_DoNotCreateDataFiles))", "    PHYSICAL_ADDRESS highAddress;")
    s = between(s, "            // Wait until all work items are completed.", "            break;")
    s = match(s, r"^ *//if \(!m_fCapture && !g_DoNotCreateDataFiles\)[^\n]*\n.*?//[^\n]*m_SaveData.SetDataFormat\(Format\);[^\n]*\n")
    s = between(s, "    if (m_bCapture)\n    {\n        // Write sine wave to buffer.", "        if (m_bEoSReceived)")
    # Retain render position calculations in their own scope.
    s = replace(s, "        if (m_bEoSReceived)\n        {", "    {\n        if (m_bEoSReceived)\n        {")
    s = between(s, "        if (!g_DoNotCreateDataFiles)", "    }\n    \n    // Increment the DMA position")
    s = between(s, "#pragma code_seg()\nVOID CMiniportWaveRTStream::WriteBytes", '#pragma code_seg("PAGE")\nSTDMETHODIMP_(NTSTATUS) \nCMiniportWaveRTStream::SetContentId')
    s = between(s, "    //\n    // Simple Audio Sample writes each stream seperately", "    //\n    // From MSDN:")
    s = replace(s, "ULONG       ulOldContentId = contentId;", "ULONG       ulOldContentId = m_ulContentId;\n    UNREFERENCED_PARAMETER(drmRights);")
    save(p, s)

    p = "Main/minwavertstream.h"
    s = read(p)
    s = match(s, r'^#include "(?:savedata.h|ToneGenerator.h)"\n', count=2)
    s = match(s, r'^ *CSaveData +m_SaveData;\n|^ *ToneGenerator +m_ToneGenerator;\n', count=2)
    s = between(s, "    VOID WriteBytes", "    VOID UpdatePosition")
    s = replace(s, "    NTSTATUS ReadRegistrySettings();")
    save(p, s)

    p = "Main/minwavert.cpp"
    s = read(p)
    s = replace(s, "*OutStream = NULL;", "*OutStream = NULL;\n    // No kernel capture pins in BlackFX. WASAPI shared loopback is in user mode.\n    if (Capture) return STATUS_NOT_SUPPORTED;")
    save(p, s)

    p = "Inc/definitions.h"
    s = read(p)
    save(p, replace(s, "extern DWORD g_DoNotCreateDataFiles;"))

    p = "Utilities/Utilities.vcxproj"
    s = read(p)
    s = match(s, r'^ *<ClCompile Include="(?:savedata|tonegenerator)\.cpp" />\n', count=2)
    save(p, s)

    p = "Main/Main.vcxproj"
    s = read(p)
    save(p, replace(s, "<TargetName>SimpleAudioSample</TargetName>", "<TargetName>BlackFXAudio</TargetName>", count=4))

    p = "Main/SimpleAudioSample.rc"
    s = read(p)
    s = replace(s, '"Microsoft Virtual Simple Audio Sample Driver"', '"BlackFX Audio Driver - development reference"')
    s = replace(s, '"SimpleAudioSample.sys"', '"BlackFXAudio.sys"', count=2)
    save(p, s)

    p = "Main/SimpleAudioSample.inx"
    s = read(p)
    # No DRM trust claim for an unsigned engineering experiment.
    s = between(s, "[SignatureAttributes]", "[Manufacturer]")
    s = between(s, ";======================================================\n; capture interfaces:", ";======================================================\n; render interfaces:")
    s = between(s, ";\n; Interfaces for microphone array 1", "[SIMPLEAUDIOSAMPLE_SA.NT.Services]")
    s = match(s, r"^[^\n]*(?:MicArray1|KSCATEGORY_CAPTURE|MicArray1CustomName)[^\n]*\n", count=6)
    s = replace(s, "ROOT\\SimpleAudioSample", "ROOT\\BLACKFX_AUDIO")
    # All internal INF section/service/file identities must be changed together.
    s = re.sub("simpleaudiosample", "BlackFXAudio", s, flags=re.I)
    s = replace(s, "Virtual Audio Device (WDM) - Simple Audio Sample Driver", "BlackFX Audio Driver (development)")
    s = replace(s, "Virtual Audio Device (WDM) - Simple Audio Sample", "BlackFX Audio")
    s = replace(s, "Simple Audio Sample Wave Speaker", "BlackFX Audio")
    s = replace(s, "Simple Audio Sample Topology Speaker", "BlackFX Audio")
    s = replace(s, "TODO-Set-Provider", "BlackFX Development")
    s = replace(s, "TODO-Set-Manufacturer", "BlackFX Development")
    s = replace(s, "TODO-Set-Copyright", "Microsoft MS-PL reference; BlackFX modifications")
    save(p, s)

    # Fail closed before writing anything if any invariant fails.
    for path, s in changes.items():
        if path.endswith((".cpp", ".h")):
            if re.search(r"m_SaveData|CSaveData::|g_DoNotCreateDataFiles|m_ToneGenerator|InstallAllCaptureFilters|InstallEndpointCaptureFilters", s):
                raise ValueError(f"Unremoved reference in {path}")
    inf = changes["Main/SimpleAudioSample.inx"]
    for value in ("ROOT\\BLACKFX_AUDIO", "AddService=BlackFXAudio,", "BlackFXAudio.sys", "PnpLockDown = 1", "10.0...22000"):
        if value not in inf:
            raise ValueError(f"Missing contract: {value}")
    if re.search(r"AddInterface=.*(?:CAPTURE|MicArray)|SignatureAttributes|DRMLevel|PETrust", inf, re.I):
        raise ValueError("Unexpected capture interface or trust claim")
    if inf.count("AddInterface=%KSCATEGORY_RENDER%") != 1:
        raise ValueError("Expected exactly one render interface")
    if "48KHz, 16-bit, stereo" not in read("Filters/speakerwavtable.h"):
        raise ValueError("Unexpected WaveRT sample format")
    for path, s in changes.items():
        (source / path).write_text(s, encoding=encodings[path], newline="\n")
    # The target name and INF file should agree. No second INF left in the project.
    (source / "Main/SimpleAudioSample.inx").rename(source / "Main/BlackFXAudio.inx")
    print("PASS: reference adapted (render only, storage/tone sources excluded, unique PnP identity, Windows 11 floor retained).")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference", type=Path, help="Disposable checkout of Microsoft Windows-driver-samples")
    args = p.parse_args()
    root = args.reference.resolve()
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if sha != PIN:
        raise SystemExit(f"Expected pinned reference {PIN}, got {sha}")
    if subprocess.check_output(["git", "-C", str(root), "status", "--porcelain"], text=True).strip():
        raise SystemExit("Reference checkout must be clean/disposable")
    if not (root / "LICENSE").is_file():
        raise SystemExit("MS-PL license missing; abort")
    prepare(root)


if __name__ == "__main__":
    main()
