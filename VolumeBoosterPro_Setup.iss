; Volume Booster Pro - Inno Setup 6 Installer Script
; Coded by E.G.Kane (2026)

#define MyAppName "Volume Booster Pro"
#define MyAppVersion "1.3.7"
#define MyAppPublisher "E.G.Kane"
#define MyAppURL "https://github.com/egkane71/Volume-Booster-Pro"
#define MyAppExeName "VolumeBoosterPro.exe"

[Setup]
; NOTE: Keeping the exact same AppId ensures v1.3.7 cleanly upgrades prior versions in place.
AppId={{8F4B2C19-6E3D-4A91-9B27-5C8D1E4F0A32}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Uncomment the next line if you want to show a disclaimer text file before installation:
InfoBeforeFile=d:\Python_coding\DISCLAIMER.txt
OutputDir=d:\Python_coding\installer_output
OutputBaseFilename=VolumeBoosterPro_Setup_v{#MyAppVersion}
SetupIconFile=d:\Python_coding\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "d:\Python_coding\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "d:\Python_coding\app_icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "d:\Python_coding\app_icon.png"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app_icon.ico"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\app_icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent