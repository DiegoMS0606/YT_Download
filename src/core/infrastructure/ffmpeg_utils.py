from pathlib import Path


def get_binary_path(binary_name: str) -> str:
    base_dir = Path(__file__).resolve().parents[1]

    assets = base_dir / "assets"
    # El instalador publico obtiene ambos ejecutables del mismo ZIP verificado.
    public_bin = assets / "ffmpeg_public" / "ffmpeg-9.1-essentials_build" / "bin"
    if all((public_bin / name).is_file() for name in ("ffmpeg.exe", "ffprobe.exe")):
        return str(public_bin / binary_name)

    binary_path = assets / "ffmpeg" / "bin" / binary_name

    if not binary_path.is_file():
        raise FileNotFoundError(f"Binario no encontrado: {binary_path}")

    return str(binary_path)


def get_ffmpeg_path() -> str:
    return get_binary_path("ffmpeg.exe")


def get_ffprobe_path() -> str:
    return get_binary_path("ffprobe.exe")
