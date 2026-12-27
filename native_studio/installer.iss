[Setup]
AppId={{230A9D48-1BC4-4D41-8310-F1BAD6D21E67}
AppName=BlackFX Studio Native
AppVersion=5.0.0-preview
AppPublisher=BlackFX
AppPublisherURL=https://github.com/mikivaca79-sudo/BlackFX-Studio
DefaultDirName={localappdata}\Programs\BlackFX Studio Native
DefaultGroupName=BlackFX Studio Native
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
MinVersion=10.0.18362
OutputDir=dist
OutputBaseFilename=BlackFXNative_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\BlackFXNative.exe
[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
[Files]
Source: "dist\BlackFXNative.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "INVESTIGACION.md"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\BlackFX Studio Native"; Filename: "{app}\BlackFXNative.exe"
Name: "{autodesktop}\BlackFX Studio Native"; Filename: "{app}\BlackFXNative.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; Flags: unchecked
[Run]
Filename: "{app}\BlackFXNative.exe"; Description: "Abrir BlackFX Native"; Flags: nowait postinstall skipifsilent
