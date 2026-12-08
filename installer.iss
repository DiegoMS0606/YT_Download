; ============================================================
;  Instalador oficial de Downloader_FMS
; ============================================================

#ifndef MyAppVersion
  #error "Ejecuta build_desktop.ps1 para obtener la version desde src/version.py"
#endif
#ifndef MyBuildDir
  #define MyBuildDir "dist\Downloader_FMS"
#endif

[Setup]
AppId=Downloader_FMS
AppName=Downloader_FMS
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersion}
DefaultDirName={commonpf}\Downloader_FMS
DefaultGroupName=Downloader_FMS
OutputDir=dist
OutputBaseFilename=Downloader_FMS_Installer
Compression=lzma
SolidCompression=yes
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
DisableProgramGroupPage=yes
SetupIconFile=src\core\assets\icon\icon.ico
CloseApplications=yes
#ifdef MyPublicBuild
ArchiveExtraction=full
#endif

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#MyBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#ifdef MyPublicBuild
Source: "https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip"; DestDir: "{app}\_internal\core\assets\ffmpeg_public"; DestName: "ffmpeg-9.1-essentials_build.zip"; ExternalSize: {#MyFFmpegSize}; Hash: "{#MyFFmpegHash}"; Flags: external download extractarchive ignoreversion recursesubdirs createallsubdirs
Source: "https://github.com/denoland/deno/releases/download/v2.9.8/deno-x86_64-pc-windows-msvc.zip"; DestDir: "{app}\_internal\core\assets\deno"; DestName: "deno-x86_64-pc-windows-msvc.zip"; ExternalSize: {#MyDenoSize}; Hash: "{#MyDenoHash}"; Flags: external download extractarchive ignoreversion recursesubdirs createallsubdirs
#endif

[Icons]
Name: "{group}\Downloader_FMS"; Filename: "{app}\Downloader_FMS.exe"
Name: "{commondesktop}\Downloader_FMS"; Filename: "{app}\Downloader_FMS.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Opciones adicionales:"; Flags: unchecked

[Run]
Filename: "{app}\Downloader_FMS.exe"; Description: "Abrir Downloader_FMS"; Flags: nowait postinstall skipifsilent
