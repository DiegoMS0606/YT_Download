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
    gui._download_events = Queue()
    gui.root = Mock()
    gui.btn_descarga = Mock()
    gui.progress_bar = Mock()
    gui.update_message = Mock()
    return gui


def test_worker_only_queues_progress_and_success(window, monkeypatch):
    def download(url, tipo, on_progress):
        on_progress(45)
        return Mock()

    monkeypatch.setattr("ui_desktop.ventanaMain.download_for_desktop", download)
    window._ejecutar_descarga("https://example.com", "audio")
    window.root.after.assert_not_called()
    window.progress_bar.set.assert_not_called()
    window.update_message.assert_not_called()
    assert window._download_events.get_nowait() == ("progress", 45)
    assert window._download_events.get_nowait() == ("success", "Descarga completa")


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
    window._download_events.put(("success", "Descarga completa"))
    window._procesar_eventos()
    window.progress_bar.set.assert_called_once_with(1)
    window.btn_descarga.configure.assert_called_once_with(state="normal")
    assert not window._download_active


def test_error_resets_progress_and_reenables_button(window):
    window._download_events.put(("error", "Error: fallo"))
    window._procesar_eventos()
    window.progress_bar.set.assert_called_once_with(0)
    window.update_message.assert_called_once_with("Error: fallo")
    window.btn_descarga.configure.assert_called_once_with(state="normal")
    assert not window._download_active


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
