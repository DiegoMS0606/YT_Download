import logging
import os
import tempfile

from pathlib import Path

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
)

logger = logging.getLogger(__name__)


def get_default_workspace_root() -> Path:

    local_app_data = os.environ.get("LOCALAPPDATA")

    if local_app_data:
        return Path(local_app_data) / "Downloader_FMS" / "workspaces"

    return Path(tempfile.gettempdir()) / "Downloader_FMS" / "workspaces"


class DownloadWorkspace:

    def __init__(
        self,
        root: str | Path | None = None,
        file_operations: FileOperations | None = None,
    ) -> None:

        self._root = (
            Path(root).resolve()
            if root is not None
            else get_default_workspace_root().resolve()
        )

        self._file_operations = file_operations or FileOperations()

        self._path: Path | None = None
        self._cleaned = False

    @property
    def root(self) -> Path:
        return self._root

    @property
    def path(self) -> Path:

        if self._path is None:
            raise RuntimeError("El workspace todavía no ha sido creado")

        return self._path

    @property
    def exists(self) -> bool:

        return self._path is not None and self._path.is_dir()

    def create(self) -> Path:

        if self._cleaned:
            raise RuntimeError("El workspace ya fue eliminado")

        if self._path is not None:

            if not self._path.is_dir():
                raise RuntimeError("El workspace ya no existe")

            return self._path

        self._root.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._path = Path(
            tempfile.mkdtemp(
                prefix="download_",
                dir=self._root,
            )
        )

        logger.info(
            "Workspace creado: %s",
            self._path,
        )

        return self._path

    def list_files(self) -> list[Path]:

        if not self.exists:
            return []

        return sorted(
            path
            for path in self.path.iterdir()
            if path.is_file() and not path.is_symlink()
        )

    def cleanup(self) -> None:

        if self._path is None or self._cleaned:
            return

        if not self._path.exists():
            self._cleaned = True
            return

        if self._path.is_symlink():
            raise RuntimeError("El workspace no puede ser un enlace simbólico")

        if self._path.parent != self._root:
            raise RuntimeError("El workspace está fuera del directorio permitido")

        entries = list(self._path.iterdir())

        for entry in entries:

            if entry.is_symlink() or not entry.is_file():
                raise RuntimeError(f"Elemento inesperado en workspace: {entry}")

        for entry in entries:

            self._file_operations.unlink(
                entry,
                missing_ok=True,
            )

        self._path.rmdir()
        self._cleaned = True

        logger.info(
            "Workspace eliminado: %s",
            self._path,
        )
