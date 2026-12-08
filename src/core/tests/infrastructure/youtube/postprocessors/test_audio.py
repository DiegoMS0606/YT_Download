import os

from pathlib import Path
from unittest.mock import Mock, call

import pytest

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
    FileRetryPolicy,
)

from core.infrastructure.youtube.resilient_ytdlp import (
    ResilientYoutubeDL,
)

from core.infrastructure.youtube.postprocessors.audio import (
    ResilientFFmpegExtractAudioPP,
)

from yt_dlp.utils import PostProcessingError


def windows_error(code):

    error = OSError(f"Windows error {code}")
    error.winerror = code

    return error


@pytest.fixture
def downloader():

    with ResilientYoutubeDL(
        {
            "quiet": True,
            "no_warnings": True,
        }
    ) as ydl:

        yield ydl


@pytest.fixture
def info(tmp_path):

    source = tmp_path / "audio.webm"

    source.write_bytes(b"original audio")

    return {
        "id": "test_video",
        "title": "Test audio",
        "filepath": str(source),
        "ext": "webm",
        "vcodec": "none",
        "acodec": "opus",
    }


def create_processor(
    downloader,
    monkeypatch,
    operations=None,
):

    processor = ResilientFFmpegExtractAudioPP(
        downloader,
        file_operations=operations,
    )

    monkeypatch.setattr(
        processor,
        "check_version",
        Mock(),
    )

    monkeypatch.setattr(
        processor,
        "get_audio_codec",
        Mock(return_value="opus"),
    )

    monkeypatch.setattr(
        processor,
        "_quality_args",
        Mock(return_value=["-b:a", "320k"]),
    )

    def fake_ffmpeg(
        source,
        destination,
        codec,
        options,
    ):

        Path(destination).write_bytes(b"converted mp3 audio")

    monkeypatch.setattr(
        processor,
        "run_ffmpeg",
        Mock(side_effect=fake_ffmpeg),
    )

    return processor


def test_audio_converts_to_mp3(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"])

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    destination = source.with_suffix(".mp3")

    assert destination.read_bytes() == (b"converted mp3 audio")

    assert source.exists()

    assert files == [str(source)]
    assert result["filepath"] == str(destination)
    assert result["ext"] == "mp3"

    processor.run_ffmpeg.assert_called_once()


def test_audio_uses_configured_quality(
    downloader,
    info,
    monkeypatch,
):

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.run(info)

    processor._quality_args.assert_called_once_with("libmp3lame")

    args = processor.run_ffmpeg.call_args.args

    assert args[2] == "libmp3lame"
    assert args[3] == ["-b:a", "320k"]


def test_audio_retries_without_reconversion(
    downloader,
    info,
    monkeypatch,
):

    original_replace = os.replace

    attempts = Mock(
        side_effect=[
            windows_error(32),
            windows_error(33),
            None,
        ]
    )

    def controlled_replace(source, destination):

        attempts()

        return original_replace(
            source,
            destination,
        )

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        controlled_replace,
    )

    sleeper = Mock()

    operations = FileOperations(
        sleeper=sleeper,
    )

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    processor.run(info)

    assert attempts.call_count == 3

    assert sleeper.call_args_list == [
        call(0.25),
        call(0.5),
    ]

    processor.run_ffmpeg.assert_called_once()


def test_audio_preserves_files_on_persistent_lock(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"])

    replace = Mock(side_effect=windows_error(32))

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    operations = FileOperations(
        policy=FileRetryPolicy(max_retries=2),
        sleeper=Mock(),
    )

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    with pytest.raises(OSError):

        processor.run(info)

    assert source.read_bytes() == b"original audio"

    temporary = source.with_name("audio.temp.mp3")

    assert temporary.read_bytes() == (b"converted mp3 audio")

    assert not source.with_suffix(".mp3").exists()

    assert info["filepath"] == str(source)
    assert info["ext"] == "webm"

    assert replace.call_count == 3

    processor.run_ffmpeg.assert_called_once()


def test_audio_preserves_original_if_ffmpeg_fails(
    downloader,
    info,
    monkeypatch,
):

    operations = Mock(spec=FileOperations)

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    processor.run_ffmpeg.side_effect = RuntimeError("FFmpeg failed")

    with pytest.raises(RuntimeError):

        processor.run(info)

    assert Path(info["filepath"]).read_bytes() == (b"original audio")

    operations.replace.assert_not_called()


def test_audio_skips_existing_mp3(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"]).with_suffix(".mp3")

    source.write_bytes(b"existing mp3")

    info["filepath"] = str(source)
    info["ext"] = "mp3"

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.get_audio_codec.return_value = "mp3"

    files, result = processor.run(info)

    assert files == []
    assert result["filepath"] == str(source)

    assert source.read_bytes() == b"existing mp3"

    processor.run_ffmpeg.assert_not_called()


def test_audio_rejects_existing_destination(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"])

    destination = source.with_suffix(".mp3")

    destination.write_bytes(b"previous download")

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileExistsError):

        processor.run(info)

    assert destination.read_bytes() == (b"previous download")

    processor.run_ffmpeg.assert_not_called()


def test_audio_preserves_existing_temporary_file(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"])

    temporary = source.with_name("audio.temp.mp3")

    temporary.write_bytes(b"recoverable audio")

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileExistsError):

        processor.run(info)

    assert temporary.read_bytes() == (b"recoverable audio")

    processor.run_ffmpeg.assert_not_called()


def test_audio_rejects_unknown_codec(
    downloader,
    info,
    monkeypatch,
):

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.get_audio_codec.return_value = None

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg.assert_not_called()


def test_audio_copies_mp3_codec_without_reencoding(
    downloader,
    info,
    monkeypatch,
):

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.get_audio_codec.return_value = "mp3"

    processor.run(info)

    args = processor.run_ffmpeg.call_args.args

    assert args[2] == "copy"
    assert args[3] == []

    processor._quality_args.assert_not_called()


def test_audio_does_not_retry_permanent_error(
    downloader,
    info,
    monkeypatch,
):

    replace = Mock(side_effect=windows_error(5))

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    sleeper = Mock()

    operations = FileOperations(
        sleeper=sleeper,
    )

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    with pytest.raises(OSError):

        processor.run(info)

    replace.assert_called_once()

    sleeper.assert_not_called()

    processor.run_ffmpeg.assert_called_once()


def test_audio_preserves_filetime(
    downloader,
    info,
    monkeypatch,
):

    info["filetime"] = 1700000000

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    monkeypatch.setattr(
        processor,
        "try_utime",
        Mock(),
    )

    processor.run(info)

    processor.try_utime.assert_called_once()

    args = processor.try_utime.call_args.args

    assert args[0] == info["filepath"]
    assert args[2] == 1700000000
