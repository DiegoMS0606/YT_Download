from pathlib import Path
from queue import Queue
import unittest
from unittest.mock import Mock, patch

from ui_desktop.metadata_editor import MetadataEditor


class InlineMetadataTests(unittest.TestCase):
    def setUp(self):
        self.editor = MetadataEditor.__new__(MetadataEditor)
        self.editor.path = Path("song.mp3")
        self.editor.entries = {key: Mock() for key in ("title", "artist", "album")}
        self.editor.original = None
        self.editor.enabled = True
        self.editor.busy = True
        self.editor.events = Queue()
        self.editor.button = Mock()
        self.editor.close_button = Mock()
        self.editor.status = Mock()
        self.editor.on_busy = Mock()
        self.editor.frame = Mock()
        self.values = {"title": "Mi canción", "artist": "Artista", "album": ""}
        for key, entry in self.editor.entries.items():
            entry.get.return_value = self.values[key]

    def test_read_populates_fields_and_enables_editing(self):
        self.editor.events.put(("read", self.values))
        self.editor.poll()
        self.assertEqual(self.editor.original, self.values)
        self.assertFalse(self.editor.is_dirty())
        for key, entry in self.editor.entries.items():
            entry.insert.assert_called_once_with(0, self.values[key])
            entry.configure.assert_called_with(state="normal")
        self.editor.button.configure.assert_called_with(state="normal")
        self.editor.on_busy.assert_called_once_with(False)

    def test_save_uses_exact_file_and_current_fields(self):
        self.editor.busy = False
        self.editor.original = self.values.copy()
        self.editor.entries["artist"].get.return_value = "Nuevo artista"
        self.assertTrue(self.editor.is_dirty())
        self.editor.start = Mock()
        with patch("ui_desktop.metadata_editor.save_metadata") as save:
            self.editor.save()
            event, operation = self.editor.start.call_args.args
            self.assertEqual(event, "saved")
            result = operation()
            expected = dict(self.values, artist="Nuevo artista")
            save.assert_called_once_with(self.editor.path, expected)
            self.assertEqual(result, expected)
        self.editor.events.put(("saved", result))
        self.editor.poll()
        self.assertFalse(self.editor.is_dirty())

    def test_read_failure_leaves_save_disabled_but_can_close(self):
        self.editor.events.put(("error", "No se pudo leer"))
        self.editor.poll()
        self.editor.button.configure.assert_called_with(state="disabled")
        self.editor.close_button.configure.assert_called_with(state="normal")
        self.editor.on_busy.assert_called_once_with(False)

    def test_save_failure_preserves_unsaved_values(self):
        self.editor.original = self.values.copy()
        self.editor.entries["artist"].get.return_value = "Nuevo artista"
        self.editor.events.put(("error", "No se pudo guardar"))
        self.editor.poll()
        self.assertTrue(self.editor.is_dirty())
        self.editor.button.configure.assert_called_with(state="normal")
        self.editor.status.configure.assert_called_with(text="Error: No se pudo guardar")
