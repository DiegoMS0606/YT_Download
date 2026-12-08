import itertools

from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.postprocessor.ffmpeg import FFmpegMetadataPP
from yt_dlp.utils import (
    prepend_extension,
    replace_extension,
)

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
)


class ResilientFFmpegMetadataPP(FFmpegMetadataPP):
    """
    Posprocesador de metadatos con tolerancia a bloqueos
    transitorios del sistema de archivos.

    Adaptado de FFmpegMetadataPP.run de yt-dlp 2026.12.06.
    """

    def __init__(
        self,
        downloader=None,
        *,
        add_metadata=True,
        add_chapters=True,
        add_infojson="if_exists",
        file_operations: FileOperations | None = None,
    ) -> None:

        super().__init__(
            downloader=downloader,
            add_metadata=add_metadata,
            add_chapters=add_chapters,
            add_infojson=add_infojson,
        )

        self._file_operations = (
            file_operations if file_operations is not None else FileOperations()
        )

    @PostProcessor._restrict_to(images=False)
    def run(self, info):

        self._fixup_chapters(info)

        filename = info["filepath"]
        metadata_filename = None

        files_to_delete = []
        options = []

        if self._add_chapters and info.get("chapters"):

            metadata_filename = replace_extension(
                filename,
                "meta",
            )

            options.extend(
                self._get_chapter_opts(
                    info["chapters"],
                    metadata_filename,
                )
            )

            files_to_delete.append(metadata_filename)

        if self._add_metadata:

            options.extend(self._get_metadata_opts(info))

        if self._add_infojson:

            if info["ext"] in ("mkv", "mka"):

                infojson_filename = info.get("infojson_filename")

                options.extend(
                    self._get_infojson_opts(
                        info,
                        infojson_filename,
                    )
                )

                if not infojson_filename:

                    files_to_delete.append(info.get("infojson_filename"))

            elif self._add_infojson is True:

                self.to_screen("The info-json can only be " "attached to mkv/mka files")

        if not options:

            self.to_screen("There isn't any metadata to add")

            return [], info

        temp_filename = prepend_extension(
            filename,
            "temp",
        )

        self.to_screen(f'Adding metadata to "{filename}"')

        self.run_ffmpeg_multiple_files(
            (filename, metadata_filename),
            temp_filename,
            itertools.chain(
                self._options(info["ext"]),
                *options,
            ),
        )

        # Reintentar únicamente el reemplazo.
        self._file_operations.replace(
            temp_filename,
            filename,
        )

        # Limpiar los auxiliares después de confirmar
        # que el reemplazo fue exitoso.
        self._delete_downloaded_files(*files_to_delete)

        return [], info
