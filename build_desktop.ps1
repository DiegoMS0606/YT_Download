param(
    [string]$IsccPath,
    [string]$DenoPath,
    [switch]$Public
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Error ejecutando $Program (codigo $LASTEXITCODE)"
    }
}

Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot 'env\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        throw "No se encuentra el entorno virtual: $python"
    }

    $version = & $python -c "import runpy; print(runpy.run_path('src/version.py')['VERSION'])"
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') {
        throw 'Version de src/version.py no valida.'
    }

    if (-not $Public) {
        if (-not $DenoPath) {
            $DenoPath = $env:DOWNLOADER_FMS_DENO
        }
        if (-not $DenoPath) {
            $DenoPath = (Get-Command deno.exe -CommandType Application -ErrorAction Stop).Source
        }
        $DenoPath = (Resolve-Path -LiteralPath $DenoPath).Path
        Invoke-Checked -Program $DenoPath -Arguments @('--version')
    }

    if (-not $IsccPath) {
        $isccCommand = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($isccCommand) {
            $IsccPath = $isccCommand.Source
        } else {
            $candidates = @(
                "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
                "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
                "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
            )
            $IsccPath = $candidates | Where-Object {
                Test-Path -LiteralPath $_ -PathType Leaf
            } | Select-Object -First 1
        }
    }
    if (-not $IsccPath -or -not (Test-Path -LiteralPath $IsccPath -PathType Leaf)) {
        throw 'No se encontro ISCC.exe. Usa -IsccPath con la ruta del compilador de Inno Setup.'
    }
    $IsccPath = (Resolve-Path -LiteralPath $IsccPath).Path

    # No modificar automaticamente el entorno que ya paso las pruebas.
    Invoke-Checked -Program $python -Arguments @('-m', 'pip', 'check')
    Invoke-Checked -Program $python -Arguments @('-c', "import struct, sys; from importlib.metadata import version; from packaging.version import Version; assert sys.platform == 'win32' and struct.calcsize('P') == 8, 'Python Windows x64 requerido'; expected={'pyinstaller':'6.16.0','yt-dlp':'2026.12.6','yt-dlp-ejs':'0.9.0','customtkinter':'5.2.2'}; assert all(Version(version(k)) == Version(v) for k,v in expected.items()), ('Versiones diferentes de las validadas:', {k:version(k) for k in expected}); import appdirs, packaging")

    Write-Host "Probando version $version..."
    Invoke-Checked -Program $python -Arguments @('-m', 'pytest', '-q')

    $edition = if ($Public) { 'public' } else { 'release' }
    $release = "$edition-$version-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    $distPath = Join-Path $PSScriptRoot "dist\$release"
    $workPath = Join-Path $PSScriptRoot "build\$release"
    if ((Test-Path -LiteralPath $distPath) -or (Test-Path -LiteralPath $workPath)) {
        throw 'La carpeta de compilacion ya existe. Vuelve a ejecutar el script.'
    }
    New-Item -ItemType Directory -Path $distPath | Out-Null

    # Guardar las versiones reales usadas en este build.
    $freeze = & $python -m pip freeze
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron registrar las dependencias.' }
    $freeze | Set-Content -LiteralPath (Join-Path $distPath 'requirements-build.txt') -Encoding UTF8

    $oldDeno = $env:DOWNLOADER_FMS_DENO
    $oldPublic = $env:DOWNLOADER_FMS_PUBLIC
    try {
        $env:DOWNLOADER_FMS_DENO = $DenoPath
        $env:DOWNLOADER_FMS_PUBLIC = if ($Public) { '1' } else { '0' }
        Invoke-Checked -Program $python -Arguments @(
            '-m', 'PyInstaller', '--clean', '--noconfirm',
            '--distpath', $distPath, '--workpath', $workPath,
            'Downloader_FMS.spec'
        )
    } finally {
        $env:DOWNLOADER_FMS_DENO = $oldDeno
        $env:DOWNLOADER_FMS_PUBLIC = $oldPublic
    }

    $bundle = Join-Path $distPath 'Downloader_FMS'
    $internal = Join-Path $bundle '_internal'
    $ffmpegBin = Join-Path $internal 'core\assets\ffmpeg\bin'
    $frozenDeno = Join-Path $internal 'core\assets\deno\deno.exe'
    $required = @((Join-Path $bundle 'Downloader_FMS.exe'))
    if (-not $Public) {
        $required += @(
            (Join-Path $ffmpegBin 'ffmpeg.exe'),
            (Join-Path $ffmpegBin 'ffprobe.exe'),
            (Join-Path $internal 'core\assets\ffmpeg\LICENSE.txt'),
            $frozenDeno
        )
    }
    foreach ($file in $required) {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) {
            throw "Falta un archivo del paquete: $file"
        }
    }
    if ($Public) {
        # No permitir una distribucion accidental de los ejecutables antiguos.
        $forbidden = Get-ChildItem -LiteralPath $bundle -Recurse -File | Where-Object {
            $_.Name -match '^(ffmpeg|ffprobe|deno|avcodec-.*|avformat-.*|avutil-.*|avdevice-.*|avfilter-.*|swresample-.*|swscale-.*)\.(exe|dll)$'
        }
        if ($forbidden) { throw "Binarios externos incluidos en el build publico: $forbidden" }
    }
    $ejs = Join-Path $internal 'yt_dlp_ejs'
    if (-not (Test-Path -LiteralPath $ejs -PathType Container)) {
        throw 'Falta el paquete de recursos EJS.'
    }
    if (-not (Get-ChildItem -LiteralPath $ejs -File -Recurse -Filter '*.js' | Select-Object -First 1)) {
        throw 'No se encontraron los scripts JavaScript de EJS.'
    }

    $defines = @("/DMyAppVersion=$version", "/DMyBuildDir=$bundle")
    if ($Public) {
        Write-Host 'Verificando archivos de proveedores para el instalador en linea...'
        $metadataPath = Join-Path $workPath 'public-dependencies.json'
        Invoke-Checked -Program $python -Arguments @(
            'scripts/public_dependencies.py', $metadataPath
        )
        $metadata = Get-Content -LiteralPath $metadataPath -Raw | ConvertFrom-Json
        $defines += @(
            '/DMyPublicBuild=1',
            "/DMyFFmpegHash=$($metadata.ffmpeg.sha256)",
            "/DMyFFmpegSize=$($metadata.ffmpeg.uncompressed_size)",
            "/DMyDenoHash=$($metadata.deno.sha256)",
            "/DMyDenoSize=$($metadata.deno.uncompressed_size)"
        )
        Copy-Item -LiteralPath $metadataPath -Destination $distPath
    } else {
        Write-Host 'Comprobando ejecutables incluidos en el paquete...'
        Invoke-Checked -Program (Join-Path $ffmpegBin 'ffmpeg.exe') -Arguments @('-version')
        Invoke-Checked -Program (Join-Path $ffmpegBin 'ffprobe.exe') -Arguments @('-version')
        Invoke-Checked -Program $frozenDeno -Arguments @('--version')
    }

    Write-Host 'Generando instalador...'
    Invoke-Checked -Program $IsccPath -Arguments (
        $defines + @("/O$distPath", (Join-Path $PSScriptRoot 'installer.iss'))
    )

    $installer = Join-Path $distPath 'Downloader_FMS_Installer.exe'
    if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) {
        throw 'No se genero el instalador.'
    }
    $hash = Get-FileHash -Algorithm SHA256 -LiteralPath $installer
    "$($hash.Hash)  Downloader_FMS_Installer.exe" |
        Set-Content -LiteralPath (Join-Path $distPath 'SHA256.txt') -Encoding ASCII
    Write-Host "Instalador: $installer" -ForegroundColor Green
    if ($Public) {
        Write-Host 'Para probar la edicion publica, ejecutar el instalador: requiere Internet.'
    } else {
        Write-Host "Ejecutable para pruebas: $(Join-Path $bundle 'Downloader_FMS.exe')"
    }
    Write-Host 'Pendiente: probar GUI, descarga MP3/MP4 e instalacion antes de publicar.'
} finally {
    Pop-Location
}
