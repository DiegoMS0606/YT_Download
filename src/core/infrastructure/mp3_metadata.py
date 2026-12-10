"""Edición de etiquetas MP3 sin recodificación del audio."""
import json
import logging
import os
import subprocess
import tempfile
from pathlib import Path

from core.infrastructure.ffmpeg_utils import get_ffmpeg_path, get_ffprobe_path
from core.infrastructure.filesystem.file_operations import FileOperations

logger = logging.getLogger(__name__)
FIELDS = ("title", "artist", "album")


def _run(arguments):
    result = subprocess.run(
        arguments, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=180,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if result.returncode:
        logger.error("Error de FFmpeg/FFprobe: %s", result.stderr.strip())
        raise RuntimeError("No se pudo procesar el MP3. Consulta el registro.")
    return result.stdout


def _probe(path):
    return json.loads(_run([
        get_ffprobe_path(), "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path),
    ]))


def _all_tags(info):
    return {key.casefold(): str(value) for key, value in
            info.get("format", {}).get("tags", {}).items()}


def _tags(info):
    tags = _all_tags(info)
    return {key: tags.get(key, "") for key in FIELDS}


def _streams(info):
    return sorted((stream.get("codec_type", ""), stream.get("codec_name", ""),
                   stream.get("disposition", {}).get("attached_pic", 0))
                  for stream in info.get("streams", []))


def _mp3_path(path):
    path = Path(path)
    if path.is_symlink() or path.suffix.lower() != ".mp3" or not path.is_file():
        raise ValueError("Selecciona un archivo MP3 existente.")
    return path.resolve()


def _fingerprint(path):
    stats = path.stat()
    return stats.st_size, stats.st_mtime_ns, stats.st_ino


def read_metadata(path):
    path = _mp3_path(path)
    info = _probe(path)
    if not any(kind == "audio" and codec == "mp3" for kind, codec, _ in _streams(info)):
        raise ValueError("El archivo no contiene audio MP3.")
    return _tags(info)


def _id3_versions(path):
    # Conservar ID3v2.3 si el archivo ya lo usa. ID3v2.4 admite fechas
    # completas (por ejemplo 20261209), que el muxer v2.3 puede truncar.
    with path.open("rb") as source:
        header = source.read(4)
    return (3, 4) if header == b"ID3\x03" else (4,)


def save_metadata(path, values):
    path = _mp3_path(path)
    if set(values) != set(FIELDS) or any(not isinstance(v, str) for v in values.values()):
        raise ValueError("Etiquetas no válidas.")
    if any("\x00" in v or len(v) > 1000 for v in values.values()):
        raise ValueError("Las etiquetas no pueden superar 1000 caracteres.")
    original = _fingerprint(path)
    before = _probe(path)
    if not any(kind == "audio" and codec == "mp3" for kind, codec, _ in _streams(before)):
        raise ValueError("El archivo no contiene audio MP3.")
    if _tags(before) == values:
        return
    fd, name = tempfile.mkstemp(prefix=".fms-tags-", suffix=".mp3", dir=path.parent)
    os.close(fd)
    stage = Path(name)
    operations = FileOperations()
    try:
        preserved = {key: value for key, value in _all_tags(before).items()
                     if key not in FIELDS and key != "encoder"}
        for version in _id3_versions(path):
            args = [get_ffmpeg_path(), "-hide_banner", "-loglevel", "error", "-nostdin",
                    "-y", "-i", str(path), "-map", "0", "-map_metadata", "0",
                    "-c", "copy", "-id3v2_version", str(version)]
            for key in FIELDS:
                args.extend(["-metadata", f"{key}={values[key]}"])
            args.append(str(stage))
            _run(args)
            after = _probe(stage)
            if (not stage.stat().st_size or _streams(before) != _streams(after)
                    or _tags(after) != values):
                raise RuntimeError("La verificación de etiquetas o pistas falló.")
            after_tags = _all_tags(after)
            changed = sorted(key for key, value in preserved.items()
                             if after_tags.get(key) != value)
            if not changed:
                break
            # No registrar valores de etiquetas, que podrían contener datos privados.
            logger.warning("ID3v2.%s no conservó las etiquetas: %s",
                           version, ", ".join(changed))
        else:
            raise RuntimeError("No se pudieron conservar las etiquetas existentes.")
        if _fingerprint(path) != original:
            raise RuntimeError("El archivo cambió durante la edición. Vuelve a abrirlo.")
        operations.replace(stage, path)
    finally:
        try:
            operations.unlink(stage, missing_ok=True)
        except OSError:
            logger.warning("No se pudo eliminar el temporal %s", stage, exc_info=True)
