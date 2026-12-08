from typing import Callable

from core.application.ports.media_downloader_port import (
    MediaDownloaderPort,
)
from core.domain.entities.download_task import DownloadTask
from core.domain.value_objects.media_type import MediaType


class FakeMediaDownloader(MediaDownloaderPort):

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.progress_calls: list[int] = []
        self.received_task: DownloadTask | None = None
        self.received_media_type: MediaType | None = None
        self.download_calls = 0

    def download(
        self,
        task: DownloadTask,
        media_type: MediaType,
        on_progress: Callable[[int], None],
    ) -> None:

        self.download_calls += 1
        self.received_task = task
        self.received_media_type = media_type

        if self.fail:
            raise RuntimeError("Descarga fallida")

        for value in (10, 50, 90, 100):
            self.progress_calls.append(value)
            on_progress(value)
