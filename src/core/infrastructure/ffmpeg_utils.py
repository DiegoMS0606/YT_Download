from pathlib import Path


def get_binary_path(binary_name: str) -> str:
    base_dir = Path(__file__).resolve().parents[1]

    binary_path = base_dir / "assets" / "ffmpeg" / "bin" / binary_name

    if not binary_path.is_file():
        raise FileNotFoundError(f"Binario no encontrado: {binary_path}")

    return str(binary_path)


def get_ffmpeg_path() -> str:
    return get_binary_path("ffmpeg.exe")


def get_ffprobe_path() -> str:
    return get_binary_path("ffprobe.exe")
