import unittest
from unittest.mock import Mock, patch

import updater


class TestSafeUpdater(unittest.TestCase):
    def setUp(self):
        version = patch.object(updater, "VERSION", "1.0.1")
        version.start()
        self.addCleanup(version.stop)
        request = patch.object(updater.requests, "get")
        self.request = request.start()
        self.addCleanup(request.stop)
        self.response = self.request.return_value

    def release(self, tag, **kwargs):
        self.response.json.return_value = {"tag_name": tag, **kwargs}

    def test_detects_newer_version_numerically(self):
        self.release("v1.0.10")
        self.assertEqual(updater.check_for_updates(), "1.0.10")
        self.response.raise_for_status.assert_called_once()

    def test_does_not_downgrade(self):
        self.release("v1.0.0")
        self.assertIsNone(updater.check_for_updates())

    def test_equal_version_is_not_an_update(self):
        self.release("v1.0.1")
        self.assertIsNone(updater.check_for_updates())

    def test_invalid_release_is_nonfatal(self):
        self.response.json.return_value = {"message": "Not Found"}
        self.assertIsNone(updater.check_for_updates())

    def test_network_failure_is_nonfatal(self):
        self.request.side_effect = OSError("offline")
        self.assertIsNone(updater.check_for_updates())

    def test_prerelease_is_ignored(self):
        self.release("v2.0.0rc1")
        self.assertIsNone(updater.check_for_updates())

    def test_draft_is_ignored(self):
        self.release("v2.0.0", draft=True)
        self.assertIsNone(updater.check_for_updates())

    def test_browser_opens_only_with_confirmation(self):
        self.release("v1.1.0")
        parent = Mock()
        with patch.object(updater.messagebox, "askyesno", return_value=False), \
             patch.object(updater.webbrowser, "open") as browser:
            updater.offer_update(parent)
            browser.assert_not_called()

    def test_browser_uses_fixed_release_page_not_asset(self):
        self.release("v1.1.0", assets=[{"browser_download_url": "https://example.com/file.exe"}])
        parent = Mock()
        with patch.object(updater.messagebox, "askyesno", return_value=True) as ask, \
             patch.object(updater.webbrowser, "open", return_value=True) as browser:
            updater.offer_update(parent)
            self.assertEqual(ask.call_args.kwargs["parent"], parent)
            browser.assert_called_once_with(updater.RELEASES_PAGE)
            self.request.assert_called_once_with(updater.RELEASES_API, timeout=5)
