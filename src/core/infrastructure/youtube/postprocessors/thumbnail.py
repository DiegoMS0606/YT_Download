from pathlib import Path

from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.postprocessor.ffmpeg import FFmpegPostProcessor
from yt_dlp.utils import PostProcessingError, prepend_extension

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
)


class ResilientEmbedThumbnailPP(FFmpegPostProcessor):
    """
    Incorporación resiliente de portadas en archivos MP3.

    Implementación específica para Downloader FMS.
    """

    SUPPORTED_IMAGE_EXTENSIONS = frozenset(
        {
            ".jpg",
            ".jpeg",
            ".png",
        }
    )

    def __init__(
        self,
        downloader=None,
        *,
        file_operations: FileOperations | None = None,
    ) -> None:

        super().__init__(downloader)

        self._file_operations = (
            file_operations if file_operations is not None else FileOperations()
        )

    @staticmethod
    def _find_thumbnail(info):

        thumbnails = info.get("thumbnails") or []

        for thumbnail in reversed(thumbnails):

            filepath = thumbnail.get("filepath")

            if filepath and Path(filepath).is_file():

                return Path(filepath)

        return None

    @PostProcessor._restrict_to(images=False)
    def run(self, info):

        if info["ext"] != "mp3":

            raise PostProcessingError(
                "La incorporación de portadas solo " "está soportada para archivos MP3"
            )

        source = Path(info["filepath"])

        if not source.is_file():

            raise FileNotFoundError(source)

        thumbnail = self._find_thumbnail(info)

        if thumbnail is None:

            self.report_warning("No se encontró una portada disponible")

            return [], info

        temporary = Path(prepend_extension(str(source), "temp"))

        if temporary.exists():

            raise FileExistsError(temporary)

        original_mtime = source.stat().st_mtime

        files_to_delete = [str(thumbnail)]

        cover = thumbnail

        self.check_version()

        if thumbnail.suffix.lower() not in self.SUPPORTED_IMAGE_EXTENSIONS:

            cover = thumbnail.with_name(f"{thumbnail.stem}.cover.png")

            if cover.exists():

                raise FileExistsError(cover)

            self.to_screen(f'Convirtiendo portada a PNG: "{thumbnail}"')

            self.run_ffmpeg(
                str(thumbnail),
                str(cover),
                [
                    "-frames:v",
                    "1",
                    "-c:v",
                    "png",
                ],
            )

            files_to_delete.append(str(cover))

        options = [
            "-c",
            "copy",
            "-map",
            "0:a:0",
            "-map",
            "1:v:0",
            "-write_id3v1",
            "1",
            "-id3v2_version",
            "3",
            "-metadata:s:v",
            "title=Album cover",
            "-metadata:s:v",
            "comment=Cover (front)",
            "-disposition:v:0",
            "attached_pic",
        ]

        self.to_screen(f'Incorporando portada en "{source}"')

        self.run_ffmpeg_multiple_files(
            [
                str(source),
                str(cover),
            ],
            str(temporary),
            options,
        )

        self._file_operations.replace(
            temporary,
            source,
        )

        self.try_utime(
            str(source),
            original_mtime,
            original_mtime,
        )

        return files_to_delete, info
