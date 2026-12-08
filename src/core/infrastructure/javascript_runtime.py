"""Localización de Deno en desarrollo y en la distribución de escritorio."""

from pathlib import Path
import shutil


def get_deno_path() -> str | None:
    bundled = Path(__file__).resolve().parents[1] / "assets" / "deno" / "deno.exe"
    if bundled.is_file():
        return str(bundled)
    return shutil.which("deno")
