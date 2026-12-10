import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.infrastructure import mp3_metadata as tags


class TestMP3Metadata(unittest.TestCase):
    def test_rejects_non_mp3(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.txt"
            path.write_text("sample")
            with self.assertRaises(ValueError):
                tags.read_metadata(path)

    def test_failed_processing_preserves_original(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.mp3"
            path.write_bytes(b"original")
            probe = {"streams": [{"codec_type": "audio", "codec_name": "mp3"}],
                     "format": {"tags": {"title": "old"}}}
            with patch.object(tags, "_probe", return_value=probe), \
                 patch.object(tags, "_run", side_effect=RuntimeError("failed")), \
                 patch.object(tags, "get_ffmpeg_path", return_value="ffmpeg"):
                with self.assertRaises(RuntimeError):
                    tags.save_metadata(path, {"title": "new", "artist": "", "album": ""})
            self.assertEqual(path.read_bytes(), b"original")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_real_audio_with_cover(self):
        try:
            ffmpeg, ffprobe = tags.get_ffmpeg_path(), tags.get_ffprobe_path()
        except FileNotFoundError:
            ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg no disponible")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            picture = folder / "cover.ppm"
            picture.write_bytes(b"P6\n16 16\n255\n" + bytes([150, 50, 30]) * 256)
            path = folder / "test.mp3"
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                "sine=frequency=440:duration=1", "-i", str(picture),
                "-map", "0:a", "-map", "1:v", "-c:a", "libmp3lame",
                "-c:v", "mjpeg", "-threads", "1", "-disposition:v", "attached_pic",
                "-metadata", "title=Old", "-metadata", "comment=Preserve",
                "-metadata", "date=20101215",
                "-metadata", "purl=https://example.com/media",
                "-metadata", "description=Descripción original",
                "-id3v2_version", "4", str(path)], check=True, capture_output=True, timeout=30)
            with patch.object(tags, "get_ffmpeg_path", return_value=ffmpeg), \
                 patch.object(tags, "get_ffprobe_path", return_value=ffprobe):
                def audio_hash():
                    return subprocess.check_output([ffmpeg, "-v", "error",
                        "-i", str(path), "-map", "0:a", "-c", "copy",
                        "-f", "hash", "-hash", "sha256", "-"], timeout=30)
                before_audio = audio_hash()
                before = tags._probe(path)
                values = {"title": "Canción", "artist": "Ártista", "album": "Álbum"}
                tags.save_metadata(path, values)
                self.assertEqual(tags.read_metadata(path), values)
                after = tags._probe(path)
                self.assertEqual(tags._streams(before), tags._streams(after))
                self.assertEqual(tags._all_tags(after)["comment"], "Preserve")
                self.assertEqual(tags._all_tags(after)["date"], "20101215")
                self.assertEqual(tags._all_tags(after)["purl"], "https://example.com/media")
                self.assertEqual(tags._all_tags(after)["description"], "Descripción original")
                self.assertEqual(path.read_bytes()[:4], b"ID3\x04")
                self.assertEqual(audio_hash(), before_audio)

    def test_preserves_existing_id3v23_when_compatible(self):
        try:
            ffmpeg, ffprobe = tags.get_ffmpeg_path(), tags.get_ffprobe_path()
        except FileNotFoundError:
            ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
        if not ffmpeg or not ffprobe:
            self.skipTest("FFmpeg no disponible")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "v23.mp3"
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                "sine=frequency=440:duration=1", "-c:a", "libmp3lame",
                "-metadata", "title=Old", "-metadata", "date=2010",
                "-id3v2_version", "3", str(path)],
                check=True, capture_output=True, timeout=30)
            with patch.object(tags, "get_ffmpeg_path", return_value=ffmpeg), \
                 patch.object(tags, "get_ffprobe_path", return_value=ffprobe):
                values = {"title": "New", "artist": "Artist", "album": ""}
                tags.save_metadata(path, values)
                self.assertEqual(tags.read_metadata(path), values)
                self.assertEqual(tags._all_tags(tags._probe(path))["date"], "2010")
                self.assertEqual(path.read_bytes()[:4], b"ID3\x03")

    def test_refuses_missing_extra_tags_and_preserves_original(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "v24.mp3"
            original = b"ID3\x04original"
            path.write_bytes(original)
            streams = [{"codec_type": "audio", "codec_name": "mp3"}]
            before = {"streams": streams, "format": {"tags": {
                "title": "Old", "date": "20101215", "purl": "https://example.com"}}}
            after = {"streams": streams, "format": {"tags": {
                "title": "New", "date": "2010"}}}
            def run(args):
                Path(args[-1]).write_bytes(b"modified")
            with patch.object(tags, "_probe", side_effect=[before, after]), \
                 patch.object(tags, "_run", side_effect=run), \
                 patch.object(tags, "get_ffmpeg_path", return_value="ffmpeg"), \
                 self.assertLogs(tags.logger, "WARNING") as logs:
                with self.assertRaisesRegex(RuntimeError, "conservar las etiquetas"):
                    tags.save_metadata(path, {"title": "New", "artist": "", "album": ""})
            self.assertIn("date, purl", logs.output[0])
            self.assertNotIn("https://example.com", logs.output[0])
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_id3v23_falls_back_to_v24_if_tags_would_be_lost(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "v23.mp3"
            path.write_bytes(b"ID3\x03original")
            streams = [{"codec_type": "audio", "codec_name": "mp3"}]
            before = {"streams": streams, "format": {"tags": {
                "title": "Old", "date": "20101215"}}}
            truncated = {"streams": streams, "format": {"tags": {
                "title": "New", "date": "2010"}}}
            preserved = {"streams": streams, "format": {"tags": {
                "title": "New", "date": "20101215"}}}
            attempts = []
            def run(args):
                version = int(args[args.index("-id3v2_version") + 1])
                attempts.append(version)
                Path(args[-1]).write_bytes(b"ID3" + bytes([version]) + b"verified")
            with patch.object(tags, "_probe", side_effect=[before, truncated, preserved]), \
                 patch.object(tags, "_run", side_effect=run), \
                 patch.object(tags, "get_ffmpeg_path", return_value="ffmpeg"):
                tags.save_metadata(path, {"title": "New", "artist": "", "album": ""})
            self.assertEqual(attempts, [3, 4])
            self.assertEqual(path.read_bytes(), b"ID3\x04verified")
