import yt_dlp as yt
import os, sys, logging

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def get_binary_path(binary_name):
    if getattr(sys, 'frozen', False):
        install_dir = os.path.dirname(sys.executable)

        # 1. Caso ideal: ffmpeg fuera de _internal
        ruta = os.path.join(install_dir, 'ffmpeg', 'bin', binary_name)
        if os.path.exists(ruta):
            return ruta

        # 2. Caso real: PyInstaller lo mete dentro de _internal
        ruta_internal = os.path.join(install_dir, '_internal', 'ffmpeg', 'bin', binary_name)
        if os.path.exists(ruta_internal):
            return ruta_internal

        logging.error(f"No se encontró el binario {binary_name}")
        return ruta_internal

    else:
        # Carpeta raíz del proyecto (una carpeta arriba de src)
        bundle_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(bundle_dir, 'assets', 'ffmpeg', 'bin', binary_name)

    
    if not os.path.exists(ruta):
        logging.error(f"No se encontró el binario {binary_name} en la ruta {ruta}")
    return ruta


def descargaAudio(url, output_path,progress_hook):
    if progress_hook and not callable(progress_hook):
        raise ValueError("El progress_hook debe ser una función callable.")
    ffmpeg = get_binary_path('ffmpeg.exe')
    ffprobe = get_binary_path('ffprobe.exe')
    
    ydl_opts = {
        'outtmpl': output_path,
        'format': 'bestaudio/best',
        'writethumbnail': True,
        
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'mp3',
            'preferredquality': '320',
        },
        {
            'key': 'EmbedThumbnail',
        },
        {
            'key': 'FFmpegMetadata',
        },
        ],
        'progress_hooks': [progress_hook] if progress_hook else [],
        'ffmpeg_location': os.path.dirname(ffmpeg), 
    }
    
    try:
        with yt.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        logging.info("Descarga de audio completada.")
    except Exception as e:
        logging.error(f"Error al descargar el audio: {e}")