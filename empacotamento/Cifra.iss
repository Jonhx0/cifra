[Setup]
AppId={{0EF3F2AA-88A3-4BAA-8C4D-4E74DE09B569}
AppName=Cifra
AppVersion={#CifraVersion}
VersionInfoVersion={#CifraVersion}
VersionInfoDescription=Instalador do Cifra
DefaultDirName={localappdata}\Programs\Cifra
DefaultGroupName=Cifra
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile={#CifraPayload}\_internal\assets\cifra.ico
UninstallDisplayIcon={app}\Cifra.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "startmenuicon"; Description: "Criar um atalho no menu Iniciar"

[Files]
; Os dados do usuario sao criados pelo aplicativo fora de {app}.
Source: "{#CifraPayload}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Cifra"; Filename: "{app}\Cifra.exe"; WorkingDir: "{app}"; Tasks: startmenuicon
