"""Verify provider archives; retain only metadata for the online installer."""
import hashlib
import json
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from urllib.request import Request, urlopen

DEPENDENCIES = {
    "ffmpeg": (
        "GyanD/codexffmpeg", "9.1", "ffmpeg-9.1-essentials_build.zip",
        "b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd",
        {"ffmpeg-9.1-essentials_build/bin/ffmpeg.exe",
         "ffmpeg-9.1-essentials_build/bin/ffprobe.exe"},
    ),
    "deno": (
        "denoland/deno", "v2.9.8", "deno-x86_64-pc-windows-msvc.zip",
        None, {"deno.exe"},
    ),
}


def inspect_dependency(config, directory):
    repo, tag, name, pinned_hash, required = config
    url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
    request = Request(
        f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
        headers={"Accept": "application/vnd.github+json",
                 "User-Agent": "Downloader-FMS-build"},
    )
    with urlopen(request, timeout=30) as response:
        assets = [item for item in json.load(response)["assets"] if item["name"] == name]
    if len(assets) != 1 or assets[0]["browser_download_url"] != url:
        raise ValueError(f"Asset no encontrado o URL inesperada: {name}")
    asset = assets[0]
    digest = asset.get("digest") or ""
    match = re.fullmatch(r"sha256:([a-fA-F0-9]{64})", digest)
    if not match:
        raise ValueError(f"GitHub no publica SHA-256 para {name}")
    sha256 = match.group(1).lower()
    if pinned_hash and pinned_hash != sha256:
        raise ValueError(f"El SHA-256 fijado ha cambiado: {name}")
    print(f"Verificando {name}...", flush=True)
    target = directory / name
    actual = hashlib.sha256()
    with urlopen(url, timeout=120) as response, target.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            output.write(chunk)
            actual.update(chunk)
    if target.stat().st_size != asset["size"] or actual.hexdigest() != sha256:
        raise ValueError(f"Tamaño o SHA-256 incorrecto: {name}")
    with zipfile.ZipFile(target) as archive:
        infos = archive.infolist()
        paths = {entry.filename for entry in infos}
        if not required <= paths:
            raise ValueError(f"Faltan ejecutables esperados en {name}: {required - paths}")
        uncompressed_size = sum(entry.file_size for entry in infos)
    return {"url": url, "sha256": sha256, "size": asset["size"],
            "uncompressed_size": uncompressed_size}


def main():
    destination = Path(sys.argv[1])
    with tempfile.TemporaryDirectory() as temp:
        metadata = {
            name: inspect_dependency(config, Path(temp))
            for name, config in DEPENDENCIES.items()
        }
    destination.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
