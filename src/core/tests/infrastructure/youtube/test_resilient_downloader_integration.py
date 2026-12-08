import inspect
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from core.domain.value_objects.media_type import MediaType
from core.infrastructure.youtube import ytdlp_downloader as adapter


class FakeYoutubeDL:
    def __init__(self, params, *, file_operations):
        self.params = params
        self.file_operations = file_operations
        self.processors = []
        self.url = None
        self.workspace = Path(params["outtmpl"]).parent

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def add_post_processor(self, pp, when):
        self.processors.append((pp, when))


class TestResilientDownloaderIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.workspaces = self.root / "workspaces"
        self.output = self.root / "output"
        self.task = SimpleNamespace(source_url="https://example.com/media")
        self.progress = Mock()
        self.media_type = MediaType.AUDIO
        self.download_result = 0
        self.extension = ".mp3"
        self.contents = b"media"
        self.record_path = True
        self.raise_error = None
        self.instances = []
        self.audio = Mock(name="audio")
        self.thumbnail = Mock(name="thumbnail")
        self.metadata = Mock(name="metadata")

        def create_ydl(params, *, file_operations):
            instance = FakeYoutubeDL(params, file_operations=file_operations)
            instance.download = lambda urls: self.fake_download(instance, urls)
            self.instances.append(instance)
            return instance

        for name, replacement in (
            ("ResilientYoutubeDL", create_ydl),
            ("ResilientFFmpegExtractAudioPP", self.audio),
            ("ResilientEmbedThumbnailPP", self.thumbnail),
            ("ResilientFFmpegMetadataPP", self.metadata),
            ("get_ffmpeg_path", lambda: str(self.root / "ffmpeg.exe")),
        ):
            patcher = patch.object(adapter, name, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)

        patcher = patch(
            "core.infrastructure.filesystem.download_workspace.get_default_workspace_root",
            return_value=self.workspaces,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def fake_download(self, ydl, urls):
        ydl.url = urls
        ydl.params["progress_hooks"][0]({
            "status": "downloading", "downloaded_bytes": 10, "total_bytes": 10
        })
        (ydl.workspace / "cover.webp").write_bytes(b"thumbnail")
        if self.raise_error is not None:
            raise self.raise_error

        path = ydl.workspace / ("song [id]" + self.extension)
        path.write_bytes(self.contents)
        if self.record_path:
            for pp, when in ydl.processors:
                if when == "after_move":
                    pp.paths.append(path)  # Simula la notificación after_move.
        return self.download_result

    def download(self):
        return adapter.YtDlMediaDownloader(str(self.output)).download(
            self.task, self.media_type, self.progress
        )

    def test_audio_registers_processors_and_publishes_only_mp3(self):
        self.download()
        ydl = self.instances[0]
        self.assertEqual(ydl.url, [self.task.source_url])
        self.assertEqual(ydl.params["format"], "bestaudio/best")
        self.assertTrue(ydl.params["writethumbnail"])
        self.assertFalse(ydl.params["ignoreerrors"])
        self.assertFalse(ydl.params["overwrites"])
        self.assertEqual(
            ydl.processors[:3],
            [(mock.return_value, "post_process")
             for mock in (self.audio, self.thumbnail, self.metadata)],
        )
        self.audio.assert_called_once_with(
            downloader=ydl, preferredquality="320",
            file_operations=ydl.file_operations,
        )
        for mock in (self.thumbnail, self.metadata):
            mock.assert_called_once_with(
                downloader=ydl, file_operations=ydl.file_operations
            )
        self.assertEqual(ydl.processors[-1][1], "after_move")
        self.assertEqual((self.output / "song [id].mp3").read_bytes(), b"media")
        self.assertEqual(len(list(self.output.iterdir())), 1)
        self.assertEqual(list(self.workspaces.iterdir()), [])
        self.progress.assert_called_once_with(99)

    def test_video_uses_automatic_merger_and_publishes_mp4(self):
        self.media_type = MediaType.VIDEO
        self.extension = ".mp4"
        self.download()
        ydl = self.instances[0]
        self.assertEqual(ydl.params["merge_output_format"], "mp4")
        self.assertEqual(len(ydl.processors), 1)
        self.audio.assert_not_called()
        self.assertEqual((self.output / "song [id].mp4").read_bytes(), b"media")

    def assert_failed_workspace_preserved(self):
        self.assertEqual(list(self.output.iterdir()), [])
        self.assertTrue((self.instances[0].workspace / "cover.webp").is_file())

    def test_download_exception_preserves_workspace(self):
        self.raise_error = DownloadError("HTTP Error 403")
        with self.assertRaisesRegex(RuntimeError, "403"):
            self.download()
        self.assert_failed_workspace_preserved()

    def test_nonzero_exit_does_not_publish(self):
        self.download_result = 1
        with self.assertRaisesRegex(RuntimeError, "código 1"):
            self.download()
        self.assert_failed_workspace_preserved()

    def test_missing_final_path_does_not_publish(self):
        self.record_path = False
        with self.assertRaisesRegex(RuntimeError, "exactamente un archivo"):
            self.download()
        self.assert_failed_workspace_preserved()

    def test_empty_final_file_does_not_publish(self):
        self.contents = b""
        with self.assertRaisesRegex(RuntimeError, "Archivo final no válido"):
            self.download()
        self.assert_failed_workspace_preserved()

    def test_wrong_extension_does_not_publish(self):
        self.extension = ".webp"
        with self.assertRaisesRegex(RuntimeError, "Archivo final no válido"):
            self.download()
        self.assert_failed_workspace_preserved()

    def test_collision_preserves_both_downloads(self):
        self.output.mkdir()
        target = self.output / "song [id].mp3"
        target.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            self.download()
        self.assertEqual(target.read_bytes(), b"existing")
        self.assertEqual(
            (self.instances[0].workspace / target.name).read_bytes(), b"media"
        )

    def test_cleanup_failure_does_not_report_download_failure(self):
        with patch.object(adapter.DownloadWorkspace, "cleanup", side_effect=OSError("locked")):
            self.download()
        self.assertTrue((self.output / "song [id].mp3").is_file())
        self.assertTrue(self.instances[0].workspace.is_dir())

    def test_rejects_unsupported_media_before_workspace(self):
        self.media_type = "invalid"
        with self.assertRaises(ValueError):
            self.download()
        self.assertFalse(self.workspaces.exists())


class TestFinalFile(unittest.TestCase):
    def test_rejects_outside_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            workspace = root / "workspace"
            workspace.mkdir()
            outsider = root / "outside.mp3"
            outsider.write_bytes(b"media")
            with self.assertRaises(RuntimeError):
                adapter._final_file([outsider], workspace, ".mp3")

    def test_rejects_multiple_results(self):
        with self.assertRaises(RuntimeError):
            adapter._final_file([Path("a.mp3"), Path("b.mp3")], Path("."), ".mp3")


def test_real_postprocessor_signatures_are_compatible():
    # Comprueba los constructores reales sin ejecutar FFmpeg ni acceder a la red.
    common = {"downloader": None, "file_operations": adapter.FileOperations()}
    inspect.signature(adapter.ResilientFFmpegExtractAudioPP).bind(
        preferredquality="320", **common
    )
    inspect.signature(adapter.ResilientEmbedThumbnailPP).bind(**common)
    inspect.signature(adapter.ResilientFFmpegMetadataPP).bind(**common)


def test_final_path_recorder_with_real_ytdlp(tmp_path):
    path = tmp_path / "song.mp3"
    with YoutubeDL({"quiet": True}) as ydl:
        recorder = adapter.FinalPathPP()
        ydl.add_post_processor(recorder, when="after_move")
        info = {"filepath": str(path), "id": "test", "title": "test", "ext": "mp3"}
        files, returned_info = recorder.run(info)
        assert files == []
        assert returned_info is info
        assert recorder.paths == [path]
