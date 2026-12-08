import time
from pathlib import Path

from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.postprocessor.ffmpeg import FFmpegExtractAudioPP
from yt_dlp.utils import (
    PostProcessingError,
    prepend_extension,
    replace_extension,
)

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
)


class ResilientFFmpegExtractAudioPP(FFmpegExtractAudioPP):
    """
    Conversión resiliente de audio a MP3.

    Implementación específica para Downloader FMS.
    """

    def __init__(
        self,
        downloader=None,
        *,
        preferredquality="320",
        file_operations: FileOperations | None = None,
    ) -> None:

        super().__init__(
            downloader=downloader,
            preferredcodec="mp3",
            preferredquality=preferredquality,
            nopostoverwrites=True,
        )

        self._file_operations = (
            file_operations if file_operations is not None else FileOperations()
        )

    @PostProcessor._restrict_to(images=False)
    def run(self, info):

        source = info["filepath"]

        self.check_version()

        codec = self.get_audio_codec(source)

        if codec is None:
            raise PostProcessingError("No se pudo identificar el codec de audio")

        if codec == "mp3" and info["ext"] == "mp3":

            self.to_screen(f"El archivo ya está en formato MP3: {source}")

            return [], info

        destination = replace_extension(
            source,
            "mp3",
            info["ext"],
        )

        temporary = prepend_extension(
            destination,
            "temp",
        )

        if destination != source and Path(destination).exists():
            raise FileExistsError(destination)

        if Path(temporary).exists():
            raise FileExistsError(temporary)

        if codec == "mp3":

            target_codec = "copy"
            options = []

        else:

            target_codec = "libmp3lame"

            options = self._quality_args(target_codec)

        self.to_screen(f'Destination: "{destination}"')

        self.run_ffmpeg(
            source,
            temporary,
            target_codec,
            options,
        )

        self._file_operations.replace(
            temporary,
            destination,
        )

        info["filepath"] = destination
        info["ext"] = "mp3"

        if info.get("filetime") is not None:

            self.try_utime(
                destination,
                time.time(),
                info["filetime"],
                errnote="Cannot update utime of audio file",
            )

        files_to_delete = [source] if source != destination else []

        return files_to_delete, info
