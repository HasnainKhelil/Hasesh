[Setup]
AppId=HaseshDesktop
AppName=Hasesh
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\Hasesh
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=release
OutputBaseFilename=Hasesh-Setup-0.1.0
UninstallDisplayIcon={app}\Hasesh.exe
Compression=lzma/fast
WizardStyle=modern
[Files]
Source: "dist\Hasesh\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{userprograms}\Hasesh"; Filename: "{app}\Hasesh.exe"
Name: "{userdesktop}\Hasesh"; Filename: "{app}\Hasesh.exe"
[Run]
Filename: "{app}\Hasesh.exe"; Description: "Open Hasesh"; Flags: nowait postinstall skipifsilent
