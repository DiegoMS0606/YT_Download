from enum import Enum

from core.domain.value_objects.progress import Progress
from core.domain.exceptions import InvalidStateTransition


class DownloadStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELED = "canceled"


class DownloadTask:

    def __init__(self, task_id: str, source_url: str):
        if not isinstance(task_id, str):
            raise TypeError("El identificador debe ser una cadena")

        if not isinstance(source_url, str):
            raise TypeError("La URL debe ser una cadena")

        if not task_id.strip():
            raise ValueError("El identificador no puede estar vacío")

        if not source_url.strip():
            raise ValueError("La URL no puede estar vacía")

        self._id = task_id.strip()
        self._source_url = source_url.strip()
        self._status = DownloadStatus.PENDING
        self._progress = Progress(0)

    @property
    def id(self) -> str:
        return self._id

    @property
    def source_url(self) -> str:
        return self._source_url

    @property
    def status(self) -> DownloadStatus:
        return self._status

    @property
    def progress(self) -> int:
        return self._progress.value

    @property
    def is_terminal(self) -> bool:
        return self._status in (
            DownloadStatus.COMPLETED,
            DownloadStatus.FAILED,
            DownloadStatus.CANCELED,
        )

    def start(self) -> None:
        if self._status != DownloadStatus.PENDING:
            raise InvalidStateTransition(
                f"No se puede iniciar una descarga " f"en estado {self._status.value}"
            )

        self._status = DownloadStatus.IN_PROGRESS

    def update_progress(self, value: int) -> None:
        if self._status != DownloadStatus.IN_PROGRESS:
            raise InvalidStateTransition(
                "Solo se puede actualizar el progreso " "de una descarga en curso"
            )

        self._progress = Progress(value)

    def complete(self) -> None:
        if self._status != DownloadStatus.IN_PROGRESS:
            raise InvalidStateTransition(
                "Solo se puede completar una descarga " "en curso"
            )

        self._progress = Progress(100)
        self._status = DownloadStatus.COMPLETED

    def fail(self) -> None:
        if self.is_terminal:
            raise InvalidStateTransition(
                f"No se puede marcar como fallida una "
                f"descarga en estado {self._status.value}"
            )

        self._status = DownloadStatus.FAILED

    def cancel(self) -> None:
        if self.is_terminal:
            raise InvalidStateTransition(
                f"No se puede cancelar una descarga " f"en estado {self._status.value}"
            )

        self._status = DownloadStatus.CANCELED
