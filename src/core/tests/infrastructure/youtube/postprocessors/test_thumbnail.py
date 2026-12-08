import os

from pathlib import Path
from unittest.mock import Mock, call

import pytest

from yt_dlp.utils import PostProcessingError

from core.infrastructure.filesystem.file_operations import (
    FileOperations,
    FileRetryPolicy,
)

from core.infrastructure.youtube.resilient_ytdlp import (
    ResilientYoutubeDL,
)

from core.infrastructure.youtube.postprocessors.thumbnail import (
    ResilientEmbedThumbnailPP,
)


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

    source = tmp_path / "audio.mp3"
    thumbnail = tmp_path / "thumbnail.png"

    source.write_bytes(b"original mp3")
    thumbnail.write_bytes(b"original thumbnail")

    return {
        "id": "test_video",
        "title": "Test audio",
        "filepath": str(source),
        "ext": "mp3",
        "vcodec": "none",
        "acodec": "mp3",
        "thumbnails": [
            {
                "filepath": str(thumbnail),
            }
        ],
    }


def create_processor(
    downloader,
    monkeypatch,
    operations=None,
):

    processor = ResilientEmbedThumbnailPP(
        downloader,
        file_operations=operations,
    )

    monkeypatch.setattr(
        processor,
        "check_version",
        Mock(),
    )

    def fake_conversion(
        source,
        destination,
        options,
    ):

        Path(destination).write_bytes(b"converted png")

    def fake_embedding(
        sources,
        destination,
        options,
    ):

        Path(destination).write_bytes(b"mp3 with cover")

    monkeypatch.setattr(
        processor,
        "run_ffmpeg",
        Mock(side_effect=fake_conversion),
    )

    monkeypatch.setattr(
        processor,
        "run_ffmpeg_multiple_files",
        Mock(side_effect=fake_embedding),
    )

    monkeypatch.setattr(
        processor,
        "try_utime",
        Mock(),
    )

    return processor


@pytest.mark.parametrize(
    "extension",
    [".png", ".jpg", ".jpeg"],
)
def test_thumbnail_embeds_supported_images(
    downloader,
    info,
    monkeypatch,
    extension,
):

    thumbnail = Path(info["thumbnails"][0]["filepath"])

    destination = thumbnail.with_suffix(extension)

    if thumbnail != destination:

        thumbnail.rename(destination)

    info["thumbnails"][0]["filepath"] = str(destination)

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    assert Path(result["filepath"]).read_bytes() == (b"mp3 with cover")

    assert files == [str(destination)]

    assert destination.exists()

    processor.run_ffmpeg.assert_not_called()

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_thumbnail_converts_webp_to_png(
    downloader,
    info,
    monkeypatch,
):

    thumbnail = Path(info["thumbnails"][0]["filepath"])

    webp = thumbnail.with_suffix(".webp")

    thumbnail.rename(webp)

    info["thumbnails"][0]["filepath"] = str(webp)

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    converted = webp.with_name("thumbnail.cover.png")

    assert converted.read_bytes() == b"converted png"

    assert files == [
        str(webp),
        str(converted),
    ]

    assert Path(result["filepath"]).read_bytes() == (b"mp3 with cover")

    processor.run_ffmpeg.assert_called_once()

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_thumbnail_skips_missing_thumbnails(
    downloader,
    info,
    monkeypatch,
):

    info["thumbnails"] = []

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    assert files == []

    assert result is info

    assert Path(info["filepath"]).read_bytes() == (b"original mp3")

    processor.run_ffmpeg.assert_not_called()

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_thumbnail_skips_nonexistent_file(
    downloader,
    info,
    monkeypatch,
):

    thumbnail = Path(info["thumbnails"][0]["filepath"])

    thumbnail.unlink()

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    assert files == []
    assert result is info

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_thumbnail_selects_last_available_image(
    downloader,
    info,
    monkeypatch,
    tmp_path,
):

    second = tmp_path / "second.png"

    second.write_bytes(b"second thumbnail")

    info["thumbnails"].extend(
        [
            {"filepath": str(second)},
            {"filepath": str(tmp_path / "missing.png")},
        ]
    )

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, _ = processor.run(info)

    assert files == [str(second)]

    inputs = processor.run_ffmpeg_multiple_files.call_args.args[0]

    assert inputs[1] == str(second)


def test_thumbnail_rejects_unsupported_media(
    downloader,
    info,
    monkeypatch,
):

    info["ext"] = "mp4"

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_thumbnail_retries_without_reembedding(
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

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_thumbnail_preserves_files_on_persistent_lock(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"])

    thumbnail = Path(info["thumbnails"][0]["filepath"])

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

    temporary = source.with_name("audio.temp.mp3")

    assert source.read_bytes() == b"original mp3"

    assert temporary.read_bytes() == b"mp3 with cover"

    assert thumbnail.exists()

    assert replace.call_count == 3

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_thumbnail_does_not_retry_permanent_error(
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


def test_thumbnail_preserves_audio_if_embedding_fails(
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

    with pytest.raises(RuntimeError):

        processor.run(info)

    assert Path(info["filepath"]).read_bytes() == (b"original mp3")

    operations.replace.assert_not_called()


def test_thumbnail_preserves_audio_if_conversion_fails(
    downloader,
    info,
    monkeypatch,
):

    thumbnail = Path(info["thumbnails"][0]["filepath"])

    webp = thumbnail.with_suffix(".webp")

    thumbnail.rename(webp)

    info["thumbnails"][0]["filepath"] = str(webp)

    operations = Mock(spec=FileOperations)

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    processor.run_ffmpeg.side_effect = RuntimeError("Image conversion failed")

    with pytest.raises(RuntimeError):

        processor.run(info)

    assert Path(info["filepath"]).read_bytes() == (b"original mp3")

    assert webp.exists()

    operations.replace.assert_not_called()

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_thumbnail_rejects_existing_temporary_audio(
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

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_thumbnail_rejects_existing_converted_image(
    downloader,
    info,
    monkeypatch,
):

    thumbnail = Path(info["thumbnails"][0]["filepath"])

    webp = thumbnail.with_suffix(".webp")

    thumbnail.rename(webp)

    info["thumbnails"][0]["filepath"] = str(webp)

    converted = webp.with_name("thumbnail.cover.png")

    converted.write_bytes(b"recoverable image")

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileExistsError):

        processor.run(info)

    assert converted.read_bytes() == (b"recoverable image")

    processor.run_ffmpeg.assert_not_called()

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_thumbnail_preserves_original_mtime(
    downloader,
    info,
    monkeypatch,
):

    source = Path(info["filepath"])

    original_mtime = source.stat().st_mtime

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.run(info)

    processor.try_utime.assert_called_once_with(
        str(source),
        original_mtime,
        original_mtime,
    )


def test_thumbnail_rejects_missing_audio(
    downloader,
    info,
    monkeypatch,
):

    Path(info["filepath"]).unlink()

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileNotFoundError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()
