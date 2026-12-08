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

from core.infrastructure.youtube.postprocessors.metadata import (
    ResilientFFmpegMetadataPP,
)


def windows_error(code: int) -> OSError:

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

    audio = tmp_path / "audio.mp3"
    audio.write_bytes(b"original audio")

    return {
        "id": "test_video",
        "title": "Test audio",
        "filepath": str(audio),
        "ext": "mp3",
        "vcodec": "none",
        "acodec": "mp3",
    }


def create_processor(
    downloader,
    monkeypatch,
    operations=None,
):

    processor = ResilientFFmpegMetadataPP(
        downloader,
        file_operations=operations,
    )

    monkeypatch.setattr(
        processor,
        "_fixup_chapters",
        Mock(),
    )

    monkeypatch.setattr(
        processor,
        "_get_metadata_opts",
        Mock(return_value=[["-metadata", "title=Test audio"]]),
    )

    monkeypatch.setattr(
        processor,
        "_options",
        Mock(return_value=["-c", "copy"]),
    )

    def fake_ffmpeg(
        input_paths,
        output_path,
        options,
    ):

        Path(output_path).write_bytes(b"processed audio with metadata")

    monkeypatch.setattr(
        processor,
        "run_ffmpeg_multiple_files",
        Mock(side_effect=fake_ffmpeg),
    )

    monkeypatch.setattr(
        processor,
        "_delete_downloaded_files",
        Mock(),
    )

    return processor


def test_metadata_replaces_original_file(
    downloader,
    info,
    monkeypatch,
):

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    original = Path(info["filepath"])
    temporary = original.with_name("audio.temp.mp3")

    assert original.read_bytes() == (b"processed audio with metadata")

    assert not temporary.exists()
    assert files == []
    assert result["filepath"] == str(original)

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_metadata_retries_without_rerunning_ffmpeg(
    downloader,
    info,
    monkeypatch,
):

    import os

    original_replace = os.replace

    attempts = Mock(
        side_effect=[
            windows_error(32),
            windows_error(32),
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

    processor.run_ffmpeg_multiple_files.assert_called_once()

    assert Path(info["filepath"]).read_bytes() == (b"processed audio with metadata")


def test_metadata_preserves_files_on_persistent_lock(
    downloader,
    info,
    monkeypatch,
):

    error = windows_error(32)

    replace = Mock(side_effect=error)

    monkeypatch.setattr(
        "core.infrastructure.filesystem.file_operations.os.replace",
        replace,
    )

    sleeper = Mock()

    operations = FileOperations(
        policy=FileRetryPolicy(max_retries=2),
        sleeper=sleeper,
    )

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    with pytest.raises(OSError) as captured:

        processor.run(info)

    original = Path(info["filepath"])
    temporary = original.with_name("audio.temp.mp3")

    assert captured.value is error

    assert original.read_bytes() == b"original audio"

    assert temporary.read_bytes() == (b"processed audio with metadata")

    assert replace.call_count == 3
    assert sleeper.call_count == 2

    processor.run_ffmpeg_multiple_files.assert_called_once()
    processor._delete_downloaded_files.assert_not_called()


def test_metadata_does_not_retry_permanent_error(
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

    processor.run_ffmpeg_multiple_files.assert_called_once()
    processor._delete_downloaded_files.assert_not_called()


def test_metadata_skips_when_no_options(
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

    processor._get_metadata_opts.return_value = []

    files, result = processor.run(info)

    assert files == []
    assert result["filepath"] == info["filepath"]

    processor.run_ffmpeg_multiple_files.assert_not_called()
    operations.replace.assert_not_called()

    assert Path(info["filepath"]).read_bytes() == (b"original audio")


def test_metadata_does_not_replace_if_ffmpeg_fails(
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

    processor.run_ffmpeg_multiple_files.side_effect = RuntimeError("FFmpeg failed")

    with pytest.raises(
        RuntimeError,
        match="FFmpeg failed",
    ):

        processor.run(info)

    operations.replace.assert_not_called()
    processor._delete_downloaded_files.assert_not_called()

    assert Path(info["filepath"]).read_bytes() == (b"original audio")


def test_metadata_cleans_auxiliary_files_after_replace(
    downloader,
    info,
    monkeypatch,
):

    events = []

    operations = Mock(spec=FileOperations)

    operations.replace.side_effect = lambda *args: events.append("replace")

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    info["chapters"] = [
        {
            "start_time": 0,
            "end_time": 10,
            "title": "Chapter 1",
        }
    ]

    monkeypatch.setattr(
        processor,
        "_get_chapter_opts",
        Mock(return_value=[["-map_metadata", "1"]]),
    )

    processor._delete_downloaded_files.side_effect = lambda *args: events.append(
        "cleanup"
    )

    processor.run(info)

    assert events == [
        "replace",
        "cleanup",
    ]

    metadata_file = Path(info["filepath"]).with_suffix(".meta")

    processor._delete_downloaded_files.assert_called_once_with(str(metadata_file))
