#define MyVersion "4.1.0"
[Setup]
AppId={{CCEDA653-DEA0-4516-8F50-EB92176AA7E7}
AppName=BlackFX Studio
AppVersion={#MyVersion}
AppPublisher=BlackFX
AppPublisherURL=https://github.com/mikivaca79-sudo/BlackFX-Studio
DefaultDirName={autopf}\BlackFX Studio
DefaultGroupName=BlackFX Studio
PrivilegesRequired=admin
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0.18362
OutputDir=dist
OutputBaseFilename=BlackFXStudio_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
AppMutex=Local\BlackFXDirect4
CloseApplications=no
RestartApplications=no
UninstallDisplayIcon={app}\BlackFXStudio.exe
SetupLogging=yes
[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
[Files]
Source: "dist\BlackFXStudio.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "DISPOSITIVO_VIRTUAL.md"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\BlackFX Studio"; Filename: "{app}\BlackFXStudio.exe"
Name: "{group}\Desactivar efecto BlackFX"; Filename: "{app}\BlackFXStudio.exe"; Parameters: "--off"
Name: "{autodesktop}\BlackFX Studio"; Filename: "{app}\BlackFXStudio.exe"; Tasks: desktopicon
[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; Flags: unchecked
[Run]
Filename: "{app}\BlackFXStudio.exe"; Description: "Abrir BlackFX Studio"; Flags: nowait postinstall skipifsilent runasoriginaluser; Check: IntegrationSucceeded

[Code]
const
  APOKey = 'SOFTWARE\EqualizerAPO';
  APOName = 'EqualizerAPO-x64-1.4.2.exe';
  APOUrl = 'https://downloads.sourceforge.net/project/equalizerapo/1.4.2/EqualizerAPO-x64-1.4.2.exe';
  APOSha = '7403be7427bbe1936a40dded082829b6e217fc4f5990fee5cba501f0ae055afa';
var
  DownloadPage: TDownloadWizardPage;
  FreshMotor, InstalledMotor, Integrated: Boolean;

function MotorInstallPath: String;
begin
  if not RegQueryStringValue(HKLM64, APOKey, 'InstallPath', Result) then
    Result := ExpandConstant('{commonpf64}\EqualizerAPO');
  if Result = '' then Result := ExpandConstant('{commonpf64}\EqualizerAPO');
end;

function MotorConfigPath: String;
begin
  if not RegQueryStringValue(HKLM64, APOKey, 'ConfigPath', Result) then
    Result := AddBackslash(MotorInstallPath) + 'config';
  if Result = '' then Result := AddBackslash(MotorInstallPath) + 'config';
end;

function MotorReady: Boolean;
begin
  Result := FileExists(AddBackslash(MotorInstallPath) + 'EqualizerAPO.dll') and
            FileExists(AddBackslash(MotorConfigPath) + 'config.txt');
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Motor de audio', 'Descargando y verificando Equalizer APO desde su proyecto oficial.', nil);
  DownloadPage.ShowBaseNameInsteadOfUrl := True;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if MotorReady then begin
    Log('Reutilizando el motor instalado; no se reinstala ni se toca su configuración ajena.');
    exit;
  end;
  if WizardSilent then begin
    Result := 'El motor no está instalado. Ejecuta el instalador de BlackFX en modo normal para confirmar la configuración de audio.';
    exit;
  end;
  FreshMotor := not FileExists(AddBackslash(MotorConfigPath) + 'config.txt') and
                  not FileExists(AddBackslash(MotorInstallPath) + 'EqualizerAPO.dll');
  if MsgBox('BlackFX instalará Equalizer APO 1.4.2, un motor de audio independiente y gratuito, desde su sitio oficial.' + #13#10 +
      'Requiere Internet y permisos de administrador. Su instalador registra efectos de audio de Windows y cambia la configuración de audio protegida para permitir su APO.' + #13#10#13#10 +
      'En el selector que aparecerá, confirma únicamente tus altavoces o auriculares físicos (Playback), no los micrófonos ni los cables virtuales. Si es necesario, BlackFX pedirá reiniciar al terminar.' + #13#10 +
      '¿Continuar?', mbConfirmation, MB_YESNO) <> IDYES then begin
    Result := 'Instalación del motor cancelada. No se instaló BlackFX.';
    exit;
  end;
  DownloadPage.Clear;
  DownloadPage.Add(APOUrl, APOName, APOSha);
  DownloadPage.Show;
  try
    try
      DownloadPage.Download;
    except
      Result := 'No se pudo descargar o verificar el motor. Comprueba Internet y vuelve a intentar. ' + GetExceptionMessage;
    end;
  finally
    DownloadPage.Hide;
  end;
  if Result <> '' then exit;
  { The pinned official installer may show its Device Selector even in NSIS silent mode. }
  if not Exec(ExpandConstant('{tmp}\') + APOName, '/S', ExpandConstant('{tmp}'), SW_SHOWNORMAL, ewWaitUntilTerminated, Code) then begin
    Result := 'No se pudo iniciar el instalador oficial del motor. Código: ' + IntToStr(Code);
    exit;
  end;
  if (Code <> 0) and (Code <> 3010) then begin
    Result := 'El instalador del motor devolvió el código ' + IntToStr(Code) + '. No se instalará BlackFX hasta que esté listo.';
    exit;
  end;
  if not MotorReady then begin
    Result := 'No se encontró una instalación completa del motor después de instalarlo. Reinicia si el motor lo solicita y vuelve a ejecutar BlackFX Setup.';
    exit;
  end;
  InstalledMotor := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
  Args: String;
begin
  if CurStep <> ssPostInstall then exit;
  Args := '--integrate';
  if FreshMotor and InstalledMotor then Args := '--integrate-fresh';
  { Run the file-only integration as the original user, not as a privileged service. }
  Code := -1;
  Integrated := ExecAsOriginalUser(ExpandConstant('{app}\BlackFXStudio.exe'), Args,
    ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
  if not Integrated then begin
    Log('Integración pendiente, código ' + IntToStr(Code));
    if not WizardSilent then
      MsgBox('BlackFX está instalado, pero la conexión automática no se pudo completar. Abre BlackFX > Conexión y diagnóstico > Conectar BlackFX. No se eliminaron filtros existentes. Código: ' + IntToStr(Code),
        mbInformation, MB_OK);
  end;
end;

function IntegrationSucceeded: Boolean;
begin
  Result := Integrated and not InstalledMotor;
end;

function NeedRestart: Boolean;
begin
  { Conservative restart only after a new/repair motor installation. }
  Result := InstalledMotor;
end;

function GetCustomSetupExitCode: Integer;
begin
  if Integrated then Result := 0 else Result := 20;
end;

function InitializeUninstall: Boolean;
var
  Code: Integer;
begin
  Result := False;
  if CheckForMutexes('Local\BlackFXDirect4') then begin
    SuppressibleMsgBox('Cierra BlackFX antes de desinstalar para evitar que vuelva a activar filtros.', mbError, MB_OK, IDOK);
    exit;
  end;
  Code := -1;
  if not Exec(ExpandConstant('{app}\BlackFXStudio.exe'), '--detach', ExpandConstant('{app}'),
    SW_HIDE, ewWaitUntilTerminated, Code) or (Code <> 0) then begin
    SuppressibleMsgBox('No se pudo retirar la integración con seguridad. Abre BlackFX y pulsa Retirar integración antes de desinstalar. Código: ' + IntToStr(Code),
      mbError, MB_OK, IDOK);
    exit;
  end;
  { Keep shared Equalizer APO installed; other programs may use it. }
  Result := True;
end;
