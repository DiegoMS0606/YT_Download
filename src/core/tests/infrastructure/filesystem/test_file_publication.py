import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.infrastructure.filesystem.file_operations import FileOperations


class TestFilePublication(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.source = root / "source.mp3"
        self.source.write_bytes(b"new media")
        self.output = root / "output"
        self.output.mkdir()
        self.destination = self.output / "song.mp3"
        self.delays = []
        self.operations = FileOperations(sleeper=self.delays.append)

    def assert_source_preserved(self):
        self.assertEqual(self.source.read_bytes(), b"new media")
        self.assertEqual(list(self.output.glob(".download_*.part")), [])

    def test_publishes_complete_copy(self):
        self.operations.publish(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"new media")
        self.assert_source_preserved()

    def test_rejects_existing_destination(self):
        self.destination.write_bytes(b"previous media")
        with self.assertRaises(FileExistsError):
            self.operations.publish(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"previous media")
        self.assert_source_preserved()

    def test_never_overwrites_concurrent_destination(self):
        from shutil import copy2
        def concurrent_copy(source, stage):
            copy2(source, stage)
            self.destination.write_bytes(b"concurrent media")

        with patch(
            "core.infrastructure.filesystem.file_operations.shutil.copy2",
            side_effect=concurrent_copy,
        ):
            with self.assertRaises(FileExistsError):
                self.operations.publish(self.source, self.destination)
        self.assertEqual(self.destination.read_bytes(), b"concurrent media")
        self.assert_source_preserved()

    def test_retries_transient_copy_error(self):
        from shutil import copy2
        calls = []
        def locked_copy(source, stage):
            calls.append(stage)
            if len(calls) == 1:
                error = OSError("locked")
                error.winerror = 32
                raise error
            return copy2(source, stage)

        with patch(
            "core.infrastructure.filesystem.file_operations.shutil.copy2",
            side_effect=locked_copy,
        ):
            self.operations.publish(self.source, self.destination)
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(self.delays), 1)
        self.assertEqual(self.destination.read_bytes(), b"new media")
        self.assert_source_preserved()

    def test_failed_copy_does_not_publish_partial_file(self):
        def incomplete_copy(source, stage):
            stage.write_bytes(b"partial")
            raise OSError("disk full")

        with patch(
            "core.infrastructure.filesystem.file_operations.shutil.copy2",
            side_effect=incomplete_copy,
        ):
            with self.assertRaises(OSError):
                self.operations.publish(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assert_source_preserved()

    def test_detects_truncated_copy(self):
        with patch(
            "core.infrastructure.filesystem.file_operations.shutil.copy2",
            side_effect=lambda source, stage: stage.write_bytes(b"x"),
        ):
            with self.assertRaises(OSError):
                self.operations.publish(self.source, self.destination)
        self.assertFalse(self.destination.exists())
        self.assert_source_preserved()
