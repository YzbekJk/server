; Установщик лаунчера МЕШАПЕРЫ (Inno Setup)
#define MyAppName "Мешаперы Лаунчер"
#define MyAppVersion "1.0.0"

[Setup]
AppId={{6F3C1B7E-4A52-4D2B-9C8E-5A0E4D7B1C11}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\Meshapers Launcher
DefaultGroupName={#MyAppName}
OutputDir=installer
OutputBaseFilename=MeshapersLauncher-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern
UninstallDisplayIcon={app}\MeshapersLauncher.exe

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; Flags: unchecked

[Files]
Source: "dist\MeshapersLauncher.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\MeshapersLauncher.exe"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\MeshapersLauncher.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MeshapersLauncher.exe"; Description: "Запустить лаунчер"; Flags: nowait postinstall skipifsilent
