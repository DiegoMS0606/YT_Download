# ui_desktop/system_utils.py
import os
import platform
import subprocess


from core.infrastructure.directory_manager import crear_carpeta_fiesta

TIPO_VIDEO = "video"
TIPO_AUDIO = "audio"


def abrir_dir(tipo):
    audio, video = crear_carpeta_fiesta()
    ruta = audio if tipo == TIPO_AUDIO else video

    if not ruta or not os.path.exists(ruta):
        return

    system = platform.system()

    if system == "Windows":
        subprocess.Popen(["explorer", ruta])
    elif system == "Darwin":
        subprocess.Popen(["open", ruta])
    else:
        subprocess.Popen(["xdg-open", ruta])
