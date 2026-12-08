"""Adaptación del caso de uso de descargas a la interfaz de escritorio."""

from typing import Callable
from uuid import uuid4

from core.application.use_cases.download_audio import DownloadAudioUseCase
from core.application.use_cases.download_video import DownloadVideoUseCase
from core.domain.entities.download_task import DownloadTask
from core.domain.value_objects.media_type import MediaType
from core.infrastructure.directory_manager import crear_carpeta_fiesta
from core.infrastructure.youtube.ytdlp_downloader import YtDlMediaDownloader


def download_for_desktop(
    url: str, selected_media: str, on_progress: Callable[[int], None]
) -> DownloadTask:
    url = url.strip()
    if not url:
        raise ValueError("La URL está vacía")
    media_type = MediaType(selected_media)

    path_audio, path_video = crear_carpeta_fiesta()
    output = path_audio if media_type == MediaType.AUDIO else path_video
    if not output:
        raise OSError("No se pudo obtener la carpeta de descarga")

    downloader = YtDlMediaDownloader(output)
    use_case = (
        DownloadAudioUseCase(downloader)
        if media_type == MediaType.AUDIO
        else DownloadVideoUseCase(downloader)
    )
    task = DownloadTask(task_id=uuid4().hex, source_url=url)
    use_case.execute(task, on_progress=on_progress)
    return task
