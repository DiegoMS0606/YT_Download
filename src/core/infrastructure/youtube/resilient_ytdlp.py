import logging

from yt_dlp import YoutubeDL
from yt_dlp.postprocessor.ffmpeg import FFmpegMergerPP

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
)

from core.infrastructure.youtube.postprocessors.merger import (
    ResilientFFmpegMergerPP,
)

logger = logging.getLogger(__name__)


class ResilientYoutubeDL(YoutubeDL):
    """
    Especialización de YoutubeDL con tolerancia a bloqueos
    transitorios durante la eliminación de archivos.
    """

    def __init__(
        self,
        params=None,
        auto_init=True,
        *,
        file_operations: FileOperations | None = None,
    ) -> None:

        self._file_operations = (
            file_operations if file_operations is not None else FileOperations()
        )

        super().__init__(
            params=params,
            auto_init=auto_init,
        )

    def run_pp(self, pp, infodict):
        """Sustituye el combinador original por su versión resiliente."""
        if type(pp) is FFmpegMergerPP:
            logger.debug(
                "Sustituyendo FFmpegMergerPP por ResilientFFmpegMergerPP"
            )
            pp = ResilientFFmpegMergerPP(
                downloader=self,
                file_operations=self._file_operations,
            )

        return super().run_pp(pp, infodict)

    def _delete_downloaded_files(
        self,
        *files_to_delete,
        info=None,
        msg=None,
    ) -> None:

        if info is None:
            info = {}

        files_to_move = info.get("__files_to_move", {})

        for filename in dict.fromkeys(filter(None, files_to_delete)):

            if msg:
                self.to_screen(msg % filename)

            try:

                self._file_operations.unlink(
                    filename,
                    missing_ok=True,
                )

            except OSError as error:

                logger.warning(
                    "No se pudo eliminar el archivo %s: %s",
                    filename,
                    error,
                )

                self.report_warning(f"Unable to delete file {filename}: {error}")

            finally:

                files_to_move.pop(filename, None)
