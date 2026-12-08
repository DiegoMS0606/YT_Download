import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.infrastructure import javascript_runtime as runtime


class TestDenoRuntime(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.core = Path(self.temp.name) / "core"
        self.module_file = self.core / "infrastructure" / "javascript_runtime.py"
        self.module_file.parent.mkdir(parents=True)
        self.bundled = self.core / "assets" / "deno" / "deno.exe"
        self.bundled.parent.mkdir(parents=True)
        p = patch.object(runtime, "__file__", str(self.module_file))
        p.start()
        self.addCleanup(p.stop)

    def test_bundled_runtime_precedes_path(self):
        self.bundled.write_bytes(b"test executable")
        with patch.object(runtime.shutil, "which") as which:
            self.assertEqual(runtime.get_deno_path(), str(self.bundled))
            which.assert_not_called()

    def test_development_runtime_falls_back_to_path(self):
        with patch.object(runtime.shutil, "which", return_value="deno-on-path") as which:
            self.assertEqual(runtime.get_deno_path(), "deno-on-path")
            which.assert_called_once_with("deno")

    def test_runtime_absent(self):
        with patch.object(runtime.shutil, "which", return_value=None):
            self.assertIsNone(runtime.get_deno_path())
