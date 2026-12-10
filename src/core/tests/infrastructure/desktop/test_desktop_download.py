from pathlib import Path
from queue import Queue
from unittest.mock import Mock, patch

import pytest

from core.domain.entities.download_task import DownloadStatus
from core.domain.value_objects.media_type import MediaType
from ui_desktop import download_service as service
from ui_desktop.ventanaMain import VentanaDownloader, format_download_error


@pytest.mark.parametrize(
    "selected, expected, folder",
    [
        ("audio", MediaType.AUDIO, "musica"),
        ("video", MediaType.VIDEO, "karaoke"),
    ],
)
def test_service_uses_resilient_downloader_and_real_use_case(
    monkeypatch, selected, expected, folder
):
    directories = Mock(return_value=("musica", "karaoke"))
    downloader = Mock()
    calls = []

    def download(task, media_type, on_progress):
        calls.append((task.source_url, media_type))
        on_progress(42)

    downloader.download.side_effect = download
    factory = Mock(return_value=downloader)
    monkeypatch.setattr(service, "crear_carpeta_fiesta", directories)
    monkeypatch.setattr(service, "YtDlMediaDownloader", factory)
    progress = Mock()

    task = service.download_for_desktop(" https://example.com/video ", selected, progress)

    factory.assert_called_once_with(folder)
    assert calls == [("https://example.com/video", expected)]
    assert task.status == DownloadStatus.COMPLETED
    assert task.progress == 100
    assert progress.call_args_list[0].args == (42,)


@pytest.mark.parametrize("url, kind", [(" ", "audio"), ("https://example.com", "other")])
def test_service_rejects_invalid_request_before_creating_directories(monkeypatch, url, kind):
    directories = Mock()
    monkeypatch.setattr(service, "crear_carpeta_fiesta", directories)
    with pytest.raises(ValueError):
        service.download_for_desktop(url, kind, Mock())
    directories.assert_not_called()


def test_service_propagates_failure(monkeypatch):
    monkeypatch.setattr(service, "crear_carpeta_fiesta", lambda: ("musica", "karaoke"))
    downloader = Mock()
    downloader.download.side_effect = RuntimeError("HTTP 403")
    monkeypatch.setattr(service, "YtDlMediaDownloader", Mock(return_value=downloader))
    with pytest.raises(RuntimeError, match="403"):
        service.download_for_desktop("https://example.com", "audio", Mock())


@pytest.fixture
def window():
    # No crea una ventana ni necesita un display.
    gui = VentanaDownloader.__new__(VentanaDownloader)
    gui._download_active = True
    gui._update_active = False
    gui._metadata_active = False
    gui._last_audio = None
    gui._pending_audio = None
    gui._metadata_editor = None
    gui._main_frame = Mock()
    gui.btn_update = Mock()
    gui._url_entry = Mock()
    gui.btn_metadata = Mock()
    gui._download_events = Queue()
    gui.root = Mock()
    gui.btn_descarga = Mock()
    gui.progress_bar = Mock()
    gui.update_message = Mock()
    return gui


@pytest.mark.parametrize("tipo, message", [
    ("audio", "Descarga de audio completa (MP3)"),
    ("video", "Descarga de video completa (MP4)"),
])
def test_worker_only_queues_progress_and_success(window, monkeypatch, tipo, message):
    def download(url, tipo, on_progress, on_published):
        on_progress(45)
        return Mock()

    monkeypatch.setattr("ui_desktop.ventanaMain.download_for_desktop", download)
    window._ejecutar_descarga("https://example.com", tipo)
    window.root.after.assert_not_called()
    window.progress_bar.set.assert_not_called()
    window.update_message.assert_not_called()
    assert window._download_events.get_nowait() == ("progress", 45)
    assert window._download_events.get_nowait() == ("success", message)


def test_worker_reports_error_without_touching_widgets(window, monkeypatch):
    monkeypatch.setattr(
        "ui_desktop.ventanaMain.download_for_desktop",
        Mock(side_effect=RuntimeError("HTTP 403")),
    )
    window._ejecutar_descarga("https://example.com", "audio")
    assert window._download_events.get_nowait() == ("error", "Error: HTTP 403")
    window.update_message.assert_not_called()


def test_worker_reports_existing_file_without_success(window, monkeypatch):
    monkeypatch.setattr(
        "ui_desktop.ventanaMain.download_for_desktop",
        Mock(side_effect=FileExistsError("existing")),
    )
    window._ejecutar_descarga("https://example.com", "audio")
    event, message = window._download_events.get_nowait()
    assert event == "error"
    assert "ya existe" in message


def test_progress_never_reaches_100_before_success(window):
    window._download_events.put(("progress", 100))
    window._procesar_eventos()
    window.progress_bar.set.assert_called_once_with(0.99)
    window.root.after.assert_called_once()
    assert window._download_active


def test_success_reenables_button_and_sets_full_progress(window):
    window._download_events.put(("success", "Descarga de video completa (MP4)"))
    window._procesar_eventos()
    window.progress_bar.set.assert_called_once_with(1)
    window.btn_descarga.configure.assert_called_once_with(state="normal")
    assert not window._download_active
    window._url_entry.delete.assert_called_once_with(0, "end")


def test_error_resets_progress_and_reenables_button(window):
    window._download_events.put(("error", "Error: fallo"))
    window._procesar_eventos()
    window.progress_bar.set.assert_called_once_with(0)
    window.update_message.assert_called_once_with("Error: fallo")
    window.btn_descarga.configure.assert_called_once_with(state="normal")
    assert not window._download_active
    window._url_entry.delete.assert_not_called()


def test_duplicate_click_is_ignored(window):
    with patch("ui_desktop.ventanaMain.threading.Thread") as thread:
        window._iniciar_descarga()
    thread.assert_not_called()


def test_window_cannot_close_during_active_download(window):
    window._cerrar()
    window.root.destroy.assert_not_called()
    window._download_active = False
    window._cerrar()
    window.root.destroy.assert_called_once()


def test_start_reads_widgets_on_main_thread(window):
    window._download_active = False
    window._url_entry = Mock()
    window._url_entry.get.return_value = " https://example.com "
    window.obtener_seleccion = Mock(return_value="video")

    with patch("ui_desktop.ventanaMain.threading.Thread") as thread:
        window._iniciar_descarga()

    assert thread.call_args.kwargs["args"] == ("https://example.com", "video")
    thread.return_value.start.assert_called_once()
    window.btn_descarga.configure.assert_called_once_with(state="disabled")
    window.root.after.assert_called_once()
    assert window._download_active


@pytest.mark.parametrize(
    "message, expected",
    [
        ("Falló la descarga con yt-dlp: \x1b[0;31mERROR:\x1b[0m Unsupported URL: https://example.com",
         "Error: El enlace no corresponde a un medio compatible."),
        ("\x1b[31mHTTP 403\x1b[0m", "Error: HTTP 403"),
        ("", "Error: No se pudo completar la descarga."),
    ],
)
def test_format_download_error(message, expected):
    assert format_download_error(RuntimeError(message)) == expected


def test_worker_reports_clean_unsupported_url(window, monkeypatch):
    monkeypatch.setattr(
        "ui_desktop.ventanaMain.download_for_desktop",
        Mock(side_effect=RuntimeError("\x1b[31mERROR:\x1b[0m Unsupported URL: https://example.com")),
    )
    window._ejecutar_descarga("https://example.com", "video")
    assert window._download_events.get_nowait() == (
        "error", "Error: El enlace no corresponde a un medio compatible."
    )


def test_last_audio_opens_inline_only_after_success(window):
    path = Path("song.mp3")
    window._show_metadata = Mock()
    window._download_events.put(("published", ("audio", path)))
    window._procesar_eventos()
    window._show_metadata.assert_not_called()
    assert window._last_audio is None
    window._download_events.put(("success", "Descarga de audio completa (MP3)"))
    window._procesar_eventos()
    assert window._last_audio == path
    window._show_metadata.assert_called_once_with(path)
    window.update_message.assert_called_once_with("Descarga de audio completa (MP3)")


def test_failed_download_does_not_open_editor(window):
    window._show_metadata = Mock()
    window._download_events.put(("published", ("audio", Path("song.mp3"))))
    window._download_events.put(("error", "Error: fallo"))
    window._procesar_eventos()
    assert window._last_audio is None
    assert window._pending_audio is None
    window._show_metadata.assert_not_called()
    window._url_entry.delete.assert_not_called()


def test_video_does_not_reopen_previous_audio(window):
    window._last_audio = Path("old.mp3")
    window._show_metadata = Mock()
    window._download_events.put(("published", ("video", Path("new.mp4"))))
    window._download_events.put(("success", "Descarga de video completa (MP4)"))
    window._procesar_eventos()
    window._show_metadata.assert_not_called()
    window.update_message.assert_called_once_with("Descarga de video completa (MP4)")


def test_editor_is_constructed_inside_main_frame(window, monkeypatch):
    editor = Mock()
    factory = Mock(return_value=editor)
    monkeypatch.setattr("ui_desktop.ventanaMain.MetadataEditor", factory)
    window._download_active = False
    path = Path("song.mp3")
    window._show_metadata(path)
    factory.assert_called_once_with(window._main_frame, path,
                                    window._metadata_busy, window._close_metadata)
    window.root.geometry.assert_called_once_with("480x720")
    editor.set_enabled.assert_called_once_with(True)


def test_manual_editor_uses_same_panel(window, monkeypatch):
    window._download_active = False
    window._show_metadata = Mock()
    monkeypatch.setattr("ui_desktop.ventanaMain.filedialog.askopenfilename",
                        Mock(return_value="other.mp3"))
    window._editar_metadata()
    window._show_metadata.assert_called_once_with(Path("other.mp3"))
    assert not window.is_busy()


def test_unsaved_changes_can_cancel_new_download(window, monkeypatch):
    window._download_active = False
    window._metadata_editor = Mock()
    window._metadata_editor.is_dirty.return_value = True
    window._url_entry.get.return_value = "https://example.com"
    window.obtener_seleccion = Mock(return_value="video")
    monkeypatch.setattr("ui_desktop.ventanaMain.messagebox.askyesno", Mock(return_value=False))
    with patch("ui_desktop.ventanaMain.threading.Thread") as thread:
        window._iniciar_descarga()
    thread.assert_not_called()
    window._metadata_editor.destroy.assert_not_called()
    assert not window.is_busy()


def test_metadata_panel_locks_controls_during_read_and_save(window):
    window._download_active = False
    window._metadata_editor = Mock()
    window._metadata_busy(True)
    assert window.is_busy()
    window.btn_descarga.configure.assert_called_with(state="disabled")
    window._metadata_editor.set_enabled.assert_called_with(False)
    window._metadata_busy(False)
    assert not window.is_busy()
    window.btn_descarga.configure.assert_called_with(state="normal")
    window._metadata_editor.set_enabled.assert_called_with(True)


def test_closing_inline_editor_restores_window(window):
    window._download_active = False
    editor = Mock()
    editor.is_dirty.return_value = False
    window._metadata_editor = editor
    window._close_metadata()
    editor.destroy.assert_called_once()
    assert window._metadata_editor is None
    window.root.geometry.assert_called_once_with("480x480")
