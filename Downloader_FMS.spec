# -*- mode: python ; coding: utf-8 -*-

import os
import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, copy_metadata

root = Path(SPECPATH).resolve()
src = root / "src"
assets = src / "core" / "assets"
ffmpeg = assets / "ffmpeg"
icon = assets / "icon" / "icon.ico"

deno_path = (
    os.environ.get("DOWNLOADER_FMS_DENO")
    or shutil.which("deno")
)
if not deno_path:
    raise RuntimeError("Deno no encontrado. Instala Deno o indica DOWNLOADER_FMS_DENO.")
deno = Path(deno_path).resolve()

for required in (ffmpeg / "bin" / "ffmpeg.exe",
                 ffmpeg / "bin" / "ffprobe.exe",
                 ffmpeg / "LICENSE.txt", icon, deno):
    if not required.is_file():
        raise FileNotFoundError(required)

if deno.name.lower() != "deno.exe":
    raise RuntimeError("DOWNLOADER_FMS_DENO debe apuntar a deno.exe")

# Conservar DLL, licencias y recursos de las herramientas externas.
datas = [
    (str(ffmpeg), "core/assets/ffmpeg"),
    (str(icon), "core/assets/icon"),
    (str(deno), "core/assets/deno"),
]
binaries = []
hiddenimports = []

for package in ("customtkinter", "yt_dlp", "yt_dlp_ejs"):
    package_data, package_binaries, package_imports = collect_all(package)
    datas.extend(package_data)
    binaries.extend(package_binaries)
    hiddenimports.extend(package_imports)

# EJS debe estar disponible incluso sin Python instalado en el equipo destino.
datas.extend(copy_metadata("yt-dlp"))
datas.extend(copy_metadata("yt-dlp-ejs"))

a = Analysis(
    [str(src / "main.py")],
    pathex=[str(src)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Downloader_FMS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(icon),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Downloader_FMS",
)
