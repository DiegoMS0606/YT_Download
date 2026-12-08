import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.infrastructure import ffmpeg_utils


class TestPublicFFmpeg(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        core = Path(self.temp.name) / "core"
        p = patch.object(ffmpeg_utils, "__file__", str(core / "infrastructure" / "ffmpeg_utils.py"))
        p.start()
        self.addCleanup(p.stop)
        self.local = core / "assets" / "ffmpeg" / "bin"
        self.public = core / "assets" / "ffmpeg_public" / "ffmpeg-9.1-essentials_build" / "bin"
        for folder in (self.local, self.public):
            folder.mkdir(parents=True)

    def test_public_pair_precedes_old_files(self):
        for folder in (self.local, self.public):
            for name in ("ffmpeg.exe", "ffprobe.exe"):
                (folder / name).touch()
        self.assertEqual(Path(ffmpeg_utils.get_ffmpeg_path()), self.public / "ffmpeg.exe")
        self.assertEqual(Path(ffmpeg_utils.get_ffprobe_path()), self.public / "ffprobe.exe")

    def test_partial_public_pair_uses_local(self):
        (self.public / "ffmpeg.exe").touch()
        for name in ("ffmpeg.exe", "ffprobe.exe"):
            (self.local / name).touch()
        self.assertEqual(Path(ffmpeg_utils.get_ffmpeg_path()), self.local / "ffmpeg.exe")
        self.assertEqual(Path(ffmpeg_utils.get_ffprobe_path()), self.local / "ffprobe.exe")

    def test_missing_binary_raises(self):
        with self.assertRaises(FileNotFoundError):
            ffmpeg_utils.get_ffmpeg_path()
