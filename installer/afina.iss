; Instalador do Afina (por usuário, sem pedir administrador).
#define Version "1.1.0"
[Setup]
AppId={{7B0C2E7A-6B0E-4C8E-9C57-AF1A00000001}
AppName=Afina
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\Afina
DefaultGroupName=Afina
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
AppMutex=AfinaEqualizador
OutputBaseFilename=AfinaSetup-{#Version}
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Afina.exe
WizardStyle=modern

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "autostart"; Description: "Iniciar o Afina com o Windows"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\Afina"; Filename: "{app}\Afina.exe"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Afina"; ValueData: """{app}\Afina.exe"" --oculto"; Tasks: autostart
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Afina"; Flags: uninsdeletevalue

[Run]
; Não é redistribuído: o winget baixa do fabricante (VB-Audio, donationware). Vem desmarcado.
Filename: "{cmd}"; Parameters: "/c winget install --id VB-Audio.Voicemeeter -e & pause"; Description: "Instalar o Voicemeeter (7.1 em jogos, experimental: pede administrador, reinício e troca a saída padrão)"; Flags: postinstall skipifsilent unchecked
Filename: "{app}\Afina.exe"; Description: "Abrir o Afina"; Flags: nowait postinstall skipifsilent
