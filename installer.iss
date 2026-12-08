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

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Files]
Source: "{#MyBuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Downloader_FMS"; Filename: "{app}\Downloader_FMS.exe"
Name: "{commondesktop}\Downloader_FMS"; Filename: "{app}\Downloader_FMS.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Opciones adicionales:"; Flags: unchecked

[Run]
Filename: "{app}\Downloader_FMS.exe"; Description: "Abrir Downloader_FMS"; Flags: nowait postinstall skipifsilent
