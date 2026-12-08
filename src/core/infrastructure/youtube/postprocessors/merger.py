from pathlib import Path

from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.postprocessor.ffmpeg import FFmpegMergerPP
from yt_dlp.utils import PostProcessingError, prepend_extension

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
)


class ResilientFFmpegMergerPP(FFmpegMergerPP):
    """
    Combinación resiliente de pistas de audio y video.

    Conserva el comportamiento de FFmpegMergerPP,
    incorporando protección ante bloqueos transitorios
    durante el reemplazo del archivo resultante.
    """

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

    @PostProcessor._restrict_to(images=False)
    def run(self, info):

        destination = Path(info["filepath"])

        if destination.suffix.lower() != ".mp4":

            raise PostProcessingError("El combinador solo admite archivos MP4")

        requested_formats = info.get("requested_formats") or []

        files_to_merge = info.get("__files_to_merge") or []

        if len(files_to_merge) < 2:

            raise PostProcessingError(
                "Se necesitan al menos dos archivos " "para realizar la combinación"
            )

        if len(requested_formats) != len(files_to_merge):

            raise PostProcessingError(
                "Los formatos solicitados no coinciden " "con los archivos disponibles"
            )

        temporary = Path(prepend_extension(str(destination), "temp"))

        if destination.exists():

            raise FileExistsError(destination)

        if temporary.exists():

            raise FileExistsError(temporary)

        input_paths = [Path(filename).resolve() for filename in files_to_merge]

        if len(set(input_paths)) != len(input_paths):

            raise PostProcessingError("Se detectaron archivos de entrada duplicados")

        for path in input_paths:

            if not path.is_file():

                raise FileNotFoundError(path)

            if path in (
                destination.resolve(),
                temporary.resolve(),
            ):

                raise PostProcessingError(
                    "Un archivo de entrada coincide " "con un archivo de salida"
                )

        args = ["-c", "copy"]

        audio_streams = 0
        video_streams = 0

        for index, fmt in enumerate(requested_formats):

            if fmt.get("acodec") not in (None, "none"):

                args.extend(
                    [
                        "-map",
                        f"{index}:a:0",
                    ]
                )

                protocol = fmt.get("protocol") or ""

                aac_fixup = (
                    protocol.startswith("m3u8")
                    and self.get_audio_codec(str(input_paths[index])) == "aac"
                )

                if aac_fixup:

                    args.extend(
                        [
                            f"-bsf:a:{audio_streams}",
                            "aac_adtstoasc",
                        ]
                    )

                audio_streams += 1

            if fmt.get("vcodec") not in (None, "none"):

                args.extend(
                    [
                        "-map",
                        f"{index}:v:0",
                    ]
                )

                video_streams += 1

        if not audio_streams or not video_streams:

            raise PostProcessingError(
                "La combinación requiere al menos " "una pista de audio y una de video"
            )

        self.to_screen(f'Combinando formatos en "{destination}"')

        self.run_ffmpeg_multiple_files(
            files_to_merge,
            str(temporary),
            args,
        )

        if not temporary.is_file():

            raise PostProcessingError("FFmpeg no generó el archivo combinado")

        if temporary.stat().st_size == 0:

            raise PostProcessingError("FFmpeg generó un archivo vacío")

        if destination.exists():

            raise FileExistsError(destination)

        self._file_operations.replace(
            temporary,
            destination,
        )

        return files_to_merge, info
