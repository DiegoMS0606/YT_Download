import logging
import sys
from pathlib import Path

from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.utils import DownloadError

from core.application.ports.media_downloader_port import MediaDownloaderPort
from core.domain.value_objects.media_type import MediaType
from core.infrastructure.ffmpeg_utils import get_ffmpeg_path
from core.infrastructure.javascript_runtime import get_deno_path
from core.infrastructure.filesystem.download_workspace import DownloadWorkspace
from core.infrastructure.filesystem.file_operations import FileOperations
from core.infrastructure.youtube.postprocessors.audio import ResilientFFmpegExtractAudioPP
from core.infrastructure.youtube.postprocessors.metadata import ResilientFFmpegMetadataPP
from core.infrastructure.youtube.postprocessors.thumbnail import ResilientEmbedThumbnailPP
from core.infrastructure.youtube.resilient_ytdlp import ResilientYoutubeDL
from core.infrastructure.youtube.ytdlp_progress_mapper import map_progress

logger = logging.getLogger(__name__)


class YtDlpLogAdapter:
    """Envía los mensajes de yt-dlp al registro en una aplicación sin consola."""

    def debug(self, message):
        if message.startswith("[debug]"):
            logger.debug("%s", message)
        else:
            logger.info("%s", message)

    def warning(self, message):
        logger.warning("%s", message)

    def error(self, message):
        logger.error("%s", message)


class FinalPathPP(PostProcessor):
    """Registra la ruta real después de todos los posprocesadores."""

    def __init__(self):
        super().__init__()
        self.paths = []

    def run(self, info):
        if info.get("filepath"):
            self.paths.append(Path(info["filepath"]))
        return [], info


def _final_file(paths, workspace_path, extension):
    if len(paths) != 1:
        raise RuntimeError("No se obtuvo exactamente un archivo final de yt-dlp")

    path = paths[0]

    if path.is_symlink():
        raise RuntimeError(f"Archivo final no válido: {path}")

    path = path.resolve()
    if (
        path.parent != workspace_path.resolve()
        or path.suffix.lower() != extension
        or not path.is_file()
        or path.stat().st_size == 0
    ):
        raise RuntimeError(f"Archivo final no válido: {path}")

    return path


class YtDlMediaDownloader(MediaDownloaderPort):

    def __init__(self, output_path: str):
        self._output_path = Path(output_path).resolve()
        self.published_path = None

    def download(self, task, media_type, on_progress):
        self.published_path = None
        if media_type not in (MediaType.AUDIO, MediaType.VIDEO):
            raise ValueError(f"Tipo de medio no soportado: {media_type}")

        self._output_path.mkdir(parents=True, exist_ok=True)
        ffmpeg_location = str(Path(get_ffmpeg_path()).parent)
        file_operations = FileOperations()
        workspace = DownloadWorkspace(file_operations=file_operations)
        workspace_path = workspace.create()

        def progress_hook(progress_dict):
            percentage = map_progress(progress_dict)
            if percentage is not None:
                # El 100% pertenece al caso de uso, tras la publicación.
                on_progress(max(0, min(99, percentage)))

        ydl_opts = {
            "outtmpl": str(
                Path(str(workspace_path).replace("%", "%%"))
                / "%(title)s [%(id)s].%(ext)s"
            ),
            "progress_hooks": [progress_hook],
            "ffmpeg_location": ffmpeg_location,
            "quiet": False,
            "verbose": False,
            "noplaylist": True,
            "ignoreerrors": False,
            "nopart": False,
            "overwrites": False,
            "continuedl": True,
            "file_access_retries": 5,
        }

        if sys.stdout is None or sys.stderr is None:
            ydl_opts["logger"] = YtDlpLogAdapter()

        deno_path = get_deno_path()
        if deno_path:
            ydl_opts["js_runtimes"] = {"deno": {"path": deno_path}}

        if media_type == MediaType.AUDIO:
            ydl_opts.update({"format": "bestaudio/best", "writethumbnail": True})
            extension = ".mp3"
        else:
            ydl_opts.update({
                "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]",
                "merge_output_format": "mp4",
            })
            extension = ".mp4"

        try:
            with ResilientYoutubeDL(ydl_opts, file_operations=file_operations) as ydl:
                if media_type == MediaType.AUDIO:
                    ydl.add_post_processor(
                        ResilientFFmpegExtractAudioPP(
                            downloader=ydl,
                            preferredquality="320",
                            file_operations=file_operations,
                        ),
                        when="post_process",
                    )
                    ydl.add_post_processor(
                        ResilientEmbedThumbnailPP(
                            downloader=ydl, file_operations=file_operations
                        ),
                        when="post_process",
                    )
                    ydl.add_post_processor(
                        ResilientFFmpegMetadataPP(
                            downloader=ydl, file_operations=file_operations
                        ),
                        when="post_process",
                    )

                final_path = FinalPathPP()
                ydl.add_post_processor(final_path, when="after_move")
                result = ydl.download([task.source_url])
                if result != 0:
                    raise RuntimeError(f"yt-dlp terminó con código {result}")

            source = _final_file(final_path.paths, workspace_path, extension)
            destination = self._output_path / source.name
            file_operations.publish(source, destination)
            self.published_path = destination
            logger.info("Archivo publicado: %s", destination)

        except DownloadError as error:
            logger.warning("Workspace conservado: %s", workspace_path)
            raise RuntimeError(f"Falló la descarga con yt-dlp: {error}") from error

        except Exception:
            logger.warning("Workspace conservado: %s", workspace_path)
            raise

        # Una limpieza fallida no convierte una publicación exitosa en un error.
        try:
            workspace.cleanup()
        except (OSError, RuntimeError):
            logger.warning(
                "Archivo publicado, pero no se pudo limpiar el workspace: %s",
                workspace_path,
                exc_info=True,
            )
