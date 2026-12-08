from unittest.mock import Mock, call

import pytest

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
    FileRetryPolicy,
)

from core.infrastructure.youtube.resilient_ytdlp import (
    ResilientYoutubeDL,
)


@pytest.fixture
def operations():
    return Mock(spec=FileOperations)


@pytest.fixture
def downloader(operations):

    with ResilientYoutubeDL(
        {
            "quiet": True,
            "no_warnings": True,
        },
        file_operations=operations,
    ) as ydl:

        yield ydl


def test_delete_downloaded_file(
    downloader,
    operations,
):

    downloader._delete_downloaded_files("audio.webm")

    operations.unlink.assert_called_once_with(
        "audio.webm",
        missing_ok=True,
    )


def test_delete_multiple_files(
    downloader,
    operations,
):

    downloader._delete_downloaded_files(
        "audio.webm",
        "cover.webp",
    )

    assert operations.unlink.call_args_list == [
        call("audio.webm", missing_ok=True),
        call("cover.webp", missing_ok=True),
    ]


def test_delete_ignores_empty_filenames(
    downloader,
    operations,
):

    downloader._delete_downloaded_files(
        None,
        "",
        "audio.webm",
    )

    operations.unlink.assert_called_once_with(
        "audio.webm",
        missing_ok=True,
    )


def test_delete_ignores_duplicate_filenames(
    downloader,
    operations,
):

    downloader._delete_downloaded_files(
        "audio.webm",
        "audio.webm",
        "audio.webm",
    )

    operations.unlink.assert_called_once_with(
        "audio.webm",
        missing_ok=True,
    )


def test_delete_updates_files_to_move(
    downloader,
):

    info = {
        "__files_to_move": {
            "audio.webm": "",
            "audio.mp3": "",
        }
    }

    downloader._delete_downloaded_files(
        "audio.webm",
        info=info,
    )

    assert info["__files_to_move"] == {
        "audio.mp3": "",
    }


def test_delete_without_files_to_move(
    downloader,
    operations,
):

    info = {}

    downloader._delete_downloaded_files(
        "audio.webm",
        info=info,
    )

    assert info == {}

    operations.unlink.assert_called_once()


def test_delete_reports_message(
    downloader,
    monkeypatch,
):

    screen = Mock()

    monkeypatch.setattr(
        downloader,
        "to_screen",
        screen,
    )

    downloader._delete_downloaded_files(
        "audio.webm",
        msg="Deleting original file %s",
    )

    screen.assert_called_once_with("Deleting original file audio.webm")


def test_delete_reports_warning_on_failure(
    downloader,
    operations,
    monkeypatch,
):

    operations.unlink.side_effect = OSError("Archivo bloqueado")

    warning = Mock()

    monkeypatch.setattr(
        downloader,
        "report_warning",
        warning,
    )

    downloader._delete_downloaded_files("audio.webm")

    warning.assert_called_once()

    assert "audio.webm" in warning.call_args.args[0]


def test_delete_continues_after_failure(
    downloader,
    operations,
):

    operations.unlink.side_effect = [
        OSError("Archivo bloqueado"),
        None,
    ]

    downloader._delete_downloaded_files(
        "audio.webm",
        "cover.webp",
    )

    assert operations.unlink.call_count == 2


def test_failed_delete_updates_files_to_move(
    downloader,
    operations,
):

    operations.unlink.side_effect = OSError("Archivo bloqueado")

    info = {
        "__files_to_move": {
            "audio.webm": "",
            "audio.mp3": "",
        }
    }

    downloader._delete_downloaded_files(
        "audio.webm",
        info=info,
    )

    assert info["__files_to_move"] == {
        "audio.mp3": "",
    }


def test_delete_real_file(tmp_path):

    path = tmp_path / "audio.webm"

    path.write_bytes(b"temporary audio")

    with ResilientYoutubeDL({"quiet": True}) as downloader:

        downloader._delete_downloaded_files(str(path))

    assert not path.exists()


def test_delete_missing_real_file(tmp_path):

    path = tmp_path / "missing.webm"

    with ResilientYoutubeDL({"quiet": True}) as downloader:

        downloader._delete_downloaded_files(str(path))

    assert not path.exists()


def test_delete_retries_transient_windows_error(
    tmp_path,
    monkeypatch,
):

    path = tmp_path / "audio.webm"

    path.write_bytes(b"temporary audio")

    error = OSError("Sharing violation")
    error.winerror = 32

    original_unlink = type(path).unlink

    attempts = Mock(
        side_effect=[
            error,
            error,
            None,
        ]
    )

    def controlled_unlink(
        self,
        *,
        missing_ok=False,
    ):

        attempts()

        return original_unlink(
            self,
            missing_ok=missing_ok,
        )

    monkeypatch.setattr(
        type(path),
        "unlink",
        controlled_unlink,
    )

    sleeper = Mock()

    operations = FileOperations(
        policy=FileRetryPolicy(max_retries=5),
        sleeper=sleeper,
    )

    with ResilientYoutubeDL(
        {"quiet": True},
        file_operations=operations,
    ) as downloader:

        downloader._delete_downloaded_files(str(path))

    assert attempts.call_count == 3

    assert sleeper.call_args_list == [
        call(0.25),
        call(0.5),
    ]

    assert not path.exists()
