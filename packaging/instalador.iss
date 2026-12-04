; Inno Setup. Lo compila scripts\construir.ps1 después de PyInstaller.
#define Version "0.1.0"

[Setup]
AppId={{7B0F6C2E-9A51-4E3B-8C0D-2F4A6D1B5E93}
AppName=DJ voz
AppVersion={#Version}
AppPublisher=dj-voz
DefaultDirName={localappdata}\Programs\DJ voz
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist\instalador
OutputBaseFilename=DJ-voz-Setup
SetupIconFile=dj-voz.ico
UninstallDisplayIcon={app}\DJ voz.exe
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\DJ voz\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\DJ voz"; Filename: "{app}\DJ voz.exe"
Name: "{userdesktop}\DJ voz"; Filename: "{app}\DJ voz.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DJ voz.exe"; Description: "{cm:LaunchProgram,DJ voz}"; Flags: nowait postinstall skipifsilent
