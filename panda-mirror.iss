#define AppName "PANDA MIRROR"
#define AppVersion "0.1.0"

[Setup]
AppId={{39C994EF-5589-46D4-9C28-7C997A482A0E}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\PANDA MIRROR
DefaultGroupName={#AppName}
OutputDir=dist
OutputBaseFilename=PandaMirror-Setup-{#AppVersion}-win-x64
LicenseFile=LICENSE
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\PandaMirror.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "dist\PandaMirror\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PANDA MIRROR"; Filename: "{app}\PandaMirror.exe"
Name: "{autodesktop}\PANDA MIRROR"; Filename: "{app}\PandaMirror.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PandaMirror.exe"; Description: "Launch PANDA MIRROR"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\PandaMirror"
