import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import updater


class VerifiedUpdateTests(unittest.TestCase):
    def setUp(self):
        self.content = b"test installer"
        self.digest = hashlib.sha256(self.content).hexdigest()
        self.checksum = (self.digest + "  " + updater.INSTALLER_NAME + "\n").encode()
        self.release = updater.UpdateRelease("1.3.0", "v1.3.0", len(self.content),
                                             len(self.checksum), "sha256:" + self.digest)

    def response(self, name):
        content = self.content if name == updater.INSTALLER_NAME else self.checksum
        response = Mock(status_code=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.iter_content.return_value = [content]
        return response

    def test_valid_release_and_fixed_urls(self):
        def asset(name, size):
            return {"name": name, "size": size, "state": "uploaded",
                    "browser_download_url": updater.DOWNLOAD_BASE + "v1.3.0/" + name}
        response = Mock(status_code=200)
        response.json.return_value = {"tag_name": "v1.3.0", "assets": [
            asset(updater.INSTALLER_NAME, len(self.content)),
            asset(updater.CHECKSUM_NAME, len(self.checksum))]}
        with patch.object(updater.requests, "get", return_value=response):
            self.assertTrue(updater.fetch_installable_update().installable)
            response.json.return_value["assets"][0]["browser_download_url"] = "https://example.org/file.exe"
            self.assertFalse(updater.fetch_installable_update().installable)

    def test_download_verified(self):
        with patch.object(updater.requests, "get", side_effect=[
                self.response(updater.CHECKSUM_NAME), self.response(updater.INSTALLER_NAME)]):
            path = updater.download_verified_update(self.release)
        try:
            self.assertEqual(path.read_bytes(), self.content)
        finally:
            updater.shutil.rmtree(path.parent)

    def test_hash_mismatch_refused(self):
        bad = self.response(updater.INSTALLER_NAME)
        bad.iter_content.return_value = [b"x" * len(self.content)]
        with patch.object(updater.requests, "get", side_effect=[
                self.response(updater.CHECKSUM_NAME), bad]):
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                updater.download_verified_update(self.release)

    def test_redirect_to_untrusted_host_refused(self):
        redirect = self.response(updater.CHECKSUM_NAME)
        redirect.status_code = 302
        redirect.headers = {"Location": "https://example.org/file"}
        with patch.object(updater.requests, "get", return_value=redirect) as request:
            with self.assertRaisesRegex(ValueError, "no autorizada"):
                updater.download_verified_update(self.release)
            self.assertEqual(request.call_count, 1)

    def test_declining_install_does_not_launch(self):
        app = Mock()
        controller = updater.UpdateController(app)
        controller.running = True
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / updater.INSTALLER_NAME
            path.write_bytes(self.content)
            controller.events.put(("installer", path))
            with patch.object(updater.messagebox, "askyesno", return_value=False), \
                 patch.object(updater.os, "startfile", create=True) as launch:
                controller._poll()
                launch.assert_not_called()
                self.assertFalse(path.exists())

    def test_unsaved_metadata_can_cancel_install(self):
        app = Mock()
        app._confirm_discard_metadata.return_value = False
        controller = updater.UpdateController(app)
        controller.running = True
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / updater.INSTALLER_NAME
            path.write_bytes(self.content)
            controller.events.put(("installer", path))
            with patch.object(updater.messagebox, "askyesno", return_value=True), \
                 patch.object(updater.os, "startfile", create=True) as launch:
                controller._poll()
                app._confirm_discard_metadata.assert_called_once_with()
                launch.assert_not_called()
                self.assertFalse(path.exists())
