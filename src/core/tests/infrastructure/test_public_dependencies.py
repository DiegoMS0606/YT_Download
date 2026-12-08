import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

helper = Path(__file__).resolve().parents[4] / "scripts" / "public_dependencies.py"
spec = importlib.util.spec_from_file_location("public_dependencies", helper)
dependencies = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dependencies)


class TestPublicDependencies(unittest.TestCase):
    def inspect(self, names, reported_hash=None):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name in names:
                archive.writestr(name, b"fake binary")
        data = buffer.getvalue()
        digest = hashlib.sha256(data).hexdigest()
        config = ("example/provider", "v1", "binary.zip", None, {"binary.exe"})
        url = "https://github.com/example/provider/releases/download/v1/binary.zip"
        response = {"assets": [{
            "name": "binary.zip", "browser_download_url": url,
            "digest": "sha256:" + (reported_hash or digest), "size": len(data),
        }]}
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(dependencies, "urlopen", side_effect=[
                io.BytesIO(json.dumps(response).encode()), io.BytesIO(data),
            ]):
                return dependencies.inspect_dependency(config, Path(temp))

    def test_verified_archive(self):
        metadata = self.inspect(["binary.exe"])
        self.assertEqual(metadata["uncompressed_size"], len(b"fake binary"))
        self.assertEqual(len(metadata["sha256"]), 64)

    def test_incorrect_hash_rejected(self):
        with self.assertRaisesRegex(ValueError, "SHA-256 incorrecto"):
            self.inspect(["binary.exe"], reported_hash="0" * 64)

    def test_missing_binary_rejected(self):
        with self.assertRaisesRegex(ValueError, "Faltan ejecutables"):
            self.inspect(["README.txt"])
