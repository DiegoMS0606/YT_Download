from unittest.mock import Mock, call

import pytest

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
    FileRetryPolicy,
)


def windows_error(code: int) -> OSError:

    error = OSError(f"Windows error {code}")
    error.winerror = code

    return error


def test_replace_existing_file(tmp_path):

    source = tmp_path / "audio.temp.mp3"
    destination = tmp_path / "audio.mp3"

    source.write_bytes(b"processed audio")
    destination.write_bytes(b"original audio")

    operations = FileOperations()

    operations.replace(source, destination)

    assert destination.read_bytes() == b"processed audio"
    assert not source.exists()


def test_replace_retries_transient_error(
    monkeypatch,
    tmp_path,
):

    replace = Mock(
        side_effect=[
            windows_error(32),
            windows_error(32),
            None,
        ]
    )

    sleeper = Mock()

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    operations = FileOperations(sleeper=sleeper)

    operations.replace(
        tmp_path / "source.mp3",
        tmp_path / "destination.mp3",
    )

    assert replace.call_count == 3

    assert sleeper.call_args_list == [
        call(0.25),
        call(0.5),
    ]


def test_replace_raises_after_retries(
    monkeypatch,
    tmp_path,
):

    error = windows_error(32)
    replace = Mock(side_effect=error)
    sleeper = Mock()

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    operations = FileOperations(
        policy=FileRetryPolicy(max_retries=2),
        sleeper=sleeper,
    )

    with pytest.raises(OSError) as captured:

        operations.replace(
            tmp_path / "source.mp3",
            tmp_path / "destination.mp3",
        )

    assert captured.value is error
    assert replace.call_count == 3
    assert sleeper.call_count == 2


@pytest.mark.parametrize("code", [2, 3, 5, 112])
def test_replace_does_not_retry_permanent_errors(
    monkeypatch,
    tmp_path,
    code,
):

    replace = Mock(side_effect=windows_error(code))

    sleeper = Mock()

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    operations = FileOperations(sleeper=sleeper)

    with pytest.raises(OSError):

        operations.replace(
            tmp_path / "source.mp3",
            tmp_path / "destination.mp3",
        )

    replace.assert_called_once()
    sleeper.assert_not_called()


def test_retry_delay_is_limited(
    monkeypatch,
    tmp_path,
):

    replace = Mock(side_effect=[windows_error(32) for _ in range(5)] + [None])

    sleeper = Mock()

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    operations = FileOperations(sleeper=sleeper)

    operations.replace(
        tmp_path / "source.mp3",
        tmp_path / "destination.mp3",
    )

    assert sleeper.call_args_list == [
        call(0.25),
        call(0.5),
        call(1.0),
        call(2.0),
        call(2.0),
    ]


def test_unlink_existing_file(tmp_path):

    path = tmp_path / "temporary.webm"
    path.write_bytes(b"temporary content")

    FileOperations().unlink(path)

    assert not path.exists()


def test_unlink_missing_file_is_allowed(tmp_path):

    path = tmp_path / "missing.webm"

    FileOperations().unlink(
        path,
        missing_ok=True,
    )


def test_unlink_missing_file_raises_error(tmp_path):

    path = tmp_path / "missing.webm"

    with pytest.raises(FileNotFoundError):
        FileOperations().unlink(path)


def test_unlink_retries_transient_error(
    monkeypatch,
    tmp_path,
):

    unlink = Mock(
        side_effect=[
            windows_error(33),
            None,
        ]
    )

    sleeper = Mock()

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.Path.unlink",
        unlink,
    )

    operations = FileOperations(sleeper=sleeper)

    operations.unlink(tmp_path / "temporary.webm")

    assert unlink.call_count == 2
    sleeper.assert_called_once_with(0.25)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_retries": -1},
        {"initial_delay": 0},
        {"max_delay": 0.1},
        {"multiplier": 0.5},
    ],
)
def test_invalid_retry_policy(kwargs):

    with pytest.raises(ValueError):
        FileRetryPolicy(**kwargs)


def test_replace_preserves_files_on_failure(
    monkeypatch,
    tmp_path,
):

    source = tmp_path / "audio.temp.mp3"
    destination = tmp_path / "audio.mp3"

    source.write_bytes(b"processed audio")
    destination.write_bytes(b"original audio")

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        Mock(side_effect=windows_error(32)),
    )

    operations = FileOperations(
        policy=FileRetryPolicy(max_retries=1),
        sleeper=Mock(),
    )

    with pytest.raises(OSError):
        operations.replace(source, destination)

    assert source.read_bytes() == b"processed audio"
    assert destination.read_bytes() == b"original audio"


def test_zero_retries(
    monkeypatch,
    tmp_path,
):

    replace = Mock(side_effect=windows_error(32))

    sleeper = Mock()

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    operations = FileOperations(
        policy=FileRetryPolicy(max_retries=0),
        sleeper=sleeper,
    )

    with pytest.raises(OSError):

        operations.replace(
            tmp_path / "source.mp3",
            tmp_path / "destination.mp3",
        )

    replace.assert_called_once()
    sleeper.assert_not_called()
