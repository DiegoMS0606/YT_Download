# core/application/ports/media_downloader_port.py

from abc import ABC, abstractmethod
from typing import Callable
from core.domain.entities.download_task import DownloadTask
from core.domain.value_objects.media_type import MediaType

class MediaDownloaderPort(ABC):
    @abstractmethod
    def download(self, task: DownloadTask, media_type:MediaType ,on_progress: Callable[[int], None]) -> None:
        """
            Ejecuta la descarga del medio.
            - task: entidad del dominio
            - on_progress: callback para reportar progreso (0-100)
        """
        pass