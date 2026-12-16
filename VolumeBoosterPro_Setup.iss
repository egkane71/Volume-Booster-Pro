; ============================================================================
; Volume Booster Pro — Inno Setup Installer & Upgrade Script (v1.3.1)
; ============================================================================

#define MyAppName "Volume Booster Pro"
#define MyAppVersion "1.3.4"
#define MyAppPublisher "E.G.Kane"
#define MyAppExeName "VolumeBoosterPro.exe"
#define MyAppMutex "Global\VolumeBoosterPro_SingleInstance_Mutex"

[Setup]
AppId={{8F4B2C19-6E3D-4A91-9B27-5C8D1E4F0A32}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
OutputDir=d:\Python_coding\installer_output
OutputBaseFilename=VolumeBoosterPro_Setup_v{#MyAppVersion}
SetupIconFile=d:\Python_coding\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
AppMutex={#MyAppMutex}
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startupicon"; Description: "Launch Volume Booster Pro minimized to System Tray at Windows startup"; GroupDescription: "Startup Options:"

[Files]
Source: "d:\Python_coding\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--minimized"; Tasks: startupicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
var
  IsFreshApoInstall: Boolean;

function GetUninstallString(): String;
var
  sUnInstPath: String;
  sUnInstallString: String;
begin
  sUnInstPath := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8F4B2C19-6E3D-4A91-9B27-5C8D1E4F0A32}_is1';
  sUnInstallString := '';
  if not RegQueryStringValue(HKLM, sUnInstPath, 'UninstallString', sUnInstallString) then
    RegQueryStringValue(HKCU, sUnInstPath, 'UninstallString', sUnInstallString);
  Result := sUnInstallString;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  sUnInstallString: String;
  iResultCode: Integer;
begin
  Result := '';

  // 1. Force-close any running instance (including minimized to system tray)
  Exec('taskkill.exe', '/F /IM {#MyAppExeName}', '', SW_HIDE, ewWaitUntilTerminated, iResultCode);

  // 2. Uninstall any previous version silently before applying the update
  sUnInstallString := GetUninstallString();
  if sUnInstallString <> '' then
  begin
    sUnInstallString := RemoveQuotes(sUnInstallString);
    Exec(sUnInstallString, '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', '', SW_HIDE, ewWaitUntilTerminated, iResultCode);
  end;
end;

procedure ConfigureEqualizerAPO();
var
  ApoDir, ConfigFile, LiveFile, UserName, PsCmd: String;
  ResultCode: Integer;
begin
  ApoDir := ExpandConstant('{pf}\EqualizerAPO\config');
  IsFreshApoInstall := False;

  // 1. Install Equalizer APO via winget if missing on target PC
  if not DirExists(ApoDir) then
  begin
    IsFreshApoInstall := True;
    Exec('winget.exe', 'install --id JonasThedering.EqualizerAPO -e --accept-package-agreements --accept-source-agreements', '', SW_SHOW, ewWaitUntilTerminated, ResultCode);
  end;

  // 2. Write config.txt -> Include: apo_live.txt directly in APO's native watched folder
  if DirExists(ApoDir) then
  begin
    ConfigFile := ApoDir + '\config.txt';
    LiveFile := ApoDir + '\apo_live.txt';
    UserName := GetUserNameString();

    PsCmd :=
      '[System.IO.File]::WriteAllText(''' + ConfigFile + ''', "Include: apo_live.txt`r`n"); ' +
      '[System.IO.File]::WriteAllText(''' + LiveFile + ''', "Preamp: 0.0 dB`r`n"); ' +
      'icacls "' + LiveFile + '" /grant "' + UserName + ':(F)"; ' +
      'Restart-Service audiosrv -Force';

    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "' + PsCmd + '"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  DeviceSelExe: String;
  ResultCode: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    ConfigureEqualizerAPO();

    if IsFreshApoInstall then
    begin
      DeviceSelExe := ExpandConstant('{pf}\EqualizerAPO\DeviceSelector.exe');
      if not FileExists(DeviceSelExe) then
        DeviceSelExe := ExpandConstant('{pf}\EqualizerAPO\Configurator.exe');

      if FileExists(DeviceSelExe) then
      begin
        MsgBox('Equalizer APO has been installed and linked.' + #13#10 + #13#10 +
               'In the window that opens next, check the box next to your Speakers/Headphones, click OK, and restart Windows Audio (or reboot) to activate live sound processing.',
               mbInformation, MB_OK);
        Exec(DeviceSelExe, '', '', SW_SHOW, ewNoWait, ResultCode);
      end;
    end;
  end;
end;




