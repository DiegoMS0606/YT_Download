# core/infrastructure/audio_downloader.py

from core.domain.ports.downloader_port import DownloaderPort
from .ffmpeg_utils import get_binary_path
import yt_dlp as yt
from yt_dlp.utils import DownloadError
import os, sys

class AudioDownloader(DownloaderPort):
    def download(self, url, output, on_event=None):
        ffmpeg = get_binary_path("ffmpeg.exe")
        ydl_opts= {
            'outtmpl': output,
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
        'progress_hooks': [on_event] if on_event else [],
        'ffmpeg_location': os.path.dirname(ffmpeg), 
        }

        try:
            with yt.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except DownloadError as e:
            raise RuntimeError(f"Error al descargar el audio: {e}")
