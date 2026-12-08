from typing import Callable

from core.application.ports.media_downloader_port import (
    MediaDownloaderPort,
)
from core.domain.entities.download_task import DownloadTask
from core.domain.value_objects.media_type import MediaType


class DownloadVideoUseCase:

    def __init__(self, downloader: MediaDownloaderPort):
        self._downloader = downloader

    def execute(
        self,
        task: DownloadTask,
        on_progress: Callable[[int], None] | None = None,
    ) -> None:

        def report_progress(value: int) -> None:
            task.update_progress(value)

            if on_progress is not None:
                on_progress(task.progress)

        task.start()

        try:
            self._downloader.download(
                task=task,
                media_type=MediaType.VIDEO,
                on_progress=report_progress,
            )

            task.complete()

        except Exception:
            if not task.is_terminal:
                task.fail()

            raise
