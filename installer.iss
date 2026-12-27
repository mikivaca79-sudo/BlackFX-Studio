[Setup]
AppId={{65A294E4-B30B-445A-B569-422B1F0B8A44}
AppName=BlackFX Studio Direct
AppVersion=4.0.0
AppPublisher=BlackFX
DefaultDirName={localappdata}\Programs\BlackFX Direct
DefaultGroupName=BlackFX Direct
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
OutputDir=dist
OutputBaseFilename=BlackFXDirect_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
[Files]
Source: "dist\BlackFXDirect.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\BlackFX Direct"; Filename: "{app}\BlackFXDirect.exe"
Name: "{group}\Desactivar efecto BlackFX"; Filename: "{app}\BlackFXDirect.exe"; Parameters: "--off"
[Run]
Filename: "{app}\BlackFXDirect.exe"; Description: "Abrir BlackFX Direct"; Flags: nowait postinstall skipifsilent
; The installer only installs the GUI; no driver or APO package is installed.
; Before uninstalling, use Retirar integración in the application.
