#define MyAppName "Volume Booster Pro"
#define MyAppVersion "1.3.8"
#define MyAppPublisher "E.G.Kane"
#define MyAppURL "https://github.com/egkane71/Volume-Booster-Pro"
#define MyAppExeName "VolumeBoosterPro.exe"
#define SourceDir "D:\Python_coding\Build_Package"
#define ApoInstaller "EqualizerAPO-x64-1.4.2.exe"

[Setup]
AppId={{8F4A9C21-5B7E-4D3A-9E12-6C0B8A7F1380}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=D:\Python_coding\dist
OutputBaseFilename=VolumeBoosterPro_Setup_v{#MyAppVersion}
SetupIconFile={#SourceDir}\app_icon.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\VolumeBoosterPro.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\app_icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
; Drop LoudMax64.dll directly into Equalizer APO's VSTPlugins folder
Source: "{#SourceDir}\LoudMax64.dll"; DestDir: "{commonpf}\EqualizerAPO\VSTPlugins"; Flags: ignoreversion
; Bundle Equalizer APO installer in temp and remove after setup finishes
Source: "{#SourceDir}\{#ApoInstaller}"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: not IsEqualizerAPOInstalled

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app_icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app_icon.ico"; Tasks: desktopicon

[Run]
; Only run Equalizer APO setup if not already installed on the user's PC
Filename: "{tmp}\{#ApoInstaller}"; StatusMsg: "Installing Equalizer APO..."; Flags: waituntilterminated; Check: not IsEqualizerAPOInstalled
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
function IsEqualizerAPOInstalled(): Boolean;
begin
  Result := DirExists(ExpandConstant('{commonpf}\EqualizerAPO'));
end;