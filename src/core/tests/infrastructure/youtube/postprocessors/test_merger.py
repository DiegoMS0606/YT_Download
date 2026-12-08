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

from core.infrastructure.youtube.postprocessors.merger import (
    ResilientFFmpegMergerPP,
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

    video = tmp_path / "video.f137.mp4"
    audio = tmp_path / "video.f140.m4a"
    destination = tmp_path / "video.mp4"

    video.write_bytes(b"original video")
    audio.write_bytes(b"original audio")

    return {
        "id": "test_video",
        "title": "Test video",
        "filepath": str(destination),
        "ext": "mp4",
        "vcodec": "avc1",
        "acodec": "aac",
        "requested_formats": [
            {
                "filepath": str(video),
                "vcodec": "avc1",
                "acodec": "none",
                "protocol": "https",
            },
            {
                "filepath": str(audio),
                "vcodec": "none",
                "acodec": "aac",
                "protocol": "https",
            },
        ],
        "__files_to_merge": [
            str(video),
            str(audio),
        ],
    }


def create_processor(
    downloader,
    monkeypatch,
    operations=None,
):

    processor = ResilientFFmpegMergerPP(
        downloader,
        file_operations=operations,
    )

    def fake_merge(
        sources,
        destination,
        options,
    ):

        Path(destination).write_bytes(b"merged video")

    monkeypatch.setattr(
        processor,
        "run_ffmpeg_multiple_files",
        Mock(side_effect=fake_merge),
    )

    monkeypatch.setattr(
        processor,
        "get_audio_codec",
        Mock(return_value="aac"),
    )

    return processor


def test_merger_combines_audio_and_video(
    downloader,
    info,
    monkeypatch,
):

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    files, result = processor.run(info)

    assert result is info

    assert files == info["__files_to_merge"]

    assert Path(info["filepath"]).read_bytes() == (b"merged video")

    assert not Path(info["filepath"]).with_name("video.temp.mp4").exists()

    for filename in files:

        assert Path(filename).exists()

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_merger_uses_stream_copy(
    downloader,
    info,
    monkeypatch,
):

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.run(info)

    args = processor.run_ffmpeg_multiple_files.call_args.args[2]

    assert args == [
        "-c",
        "copy",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
    ]


def test_merger_applies_hls_aac_fixup(
    downloader,
    info,
    monkeypatch,
):

    info["requested_formats"][1]["protocol"] = "m3u8_native"

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.run(info)

    args = processor.run_ffmpeg_multiple_files.call_args.args[2]

    assert "-bsf:a:0" in args
    assert "aac_adtstoasc" in args

    processor.get_audio_codec.assert_called_once_with(
        str(Path(info["__files_to_merge"][1]).resolve())
    )


def test_merger_skips_fixup_for_non_aac_audio(
    downloader,
    info,
    monkeypatch,
):

    info["requested_formats"][1]["protocol"] = "m3u8_native"

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    processor.get_audio_codec.return_value = "opus"

    processor.run(info)

    args = processor.run_ffmpeg_multiple_files.call_args.args[2]

    assert "aac_adtstoasc" not in args


def test_merger_retries_without_remerging(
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

    assert Path(info["filepath"]).exists()


def test_merger_preserves_files_on_persistent_lock(
    downloader,
    info,
    monkeypatch,
):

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

    destination = Path(info["filepath"])

    temporary = destination.with_name("video.temp.mp4")

    assert not destination.exists()

    assert temporary.read_bytes() == b"merged video"

    assert Path(info["__files_to_merge"][0]).read_bytes() == b"original video"

    assert Path(info["__files_to_merge"][1]).read_bytes() == b"original audio"

    assert replace.call_count == 3

    processor.run_ffmpeg_multiple_files.assert_called_once()


def test_merger_does_not_retry_permanent_error(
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


def test_merger_preserves_inputs_if_ffmpeg_fails(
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

    for filename in info["__files_to_merge"]:

        assert Path(filename).exists()

    assert not Path(info["filepath"]).exists()

    operations.replace.assert_not_called()


def test_merger_rejects_existing_destination(
    downloader,
    info,
    monkeypatch,
):

    destination = Path(info["filepath"])

    destination.write_bytes(b"existing video")

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileExistsError):

        processor.run(info)

    assert destination.read_bytes() == b"existing video"

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_existing_temporary_file(
    downloader,
    info,
    monkeypatch,
):

    temporary = Path(info["filepath"]).with_name("video.temp.mp4")

    temporary.write_bytes(b"recoverable video")

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileExistsError):

        processor.run(info)

    assert temporary.read_bytes() == b"recoverable video"

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_missing_input(
    downloader,
    info,
    monkeypatch,
):

    Path(info["__files_to_merge"][0]).unlink()

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(FileNotFoundError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_insufficient_inputs(
    downloader,
    info,
    monkeypatch,
):

    info["__files_to_merge"] = info["__files_to_merge"][:1]

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_format_count_mismatch(
    downloader,
    info,
    monkeypatch,
):

    info["requested_formats"] = info["requested_formats"][:1]

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_duplicate_inputs(
    downloader,
    info,
    monkeypatch,
):

    info["__files_to_merge"][1] = info["__files_to_merge"][0]

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


@pytest.mark.parametrize(
    "missing_stream",
    ["audio", "video"],
)
def test_merger_requires_audio_and_video(
    downloader,
    info,
    monkeypatch,
    missing_stream,
):

    if missing_stream == "audio":

        for fmt in info["requested_formats"]:

            fmt["acodec"] = "none"

    else:

        for fmt in info["requested_formats"]:

            fmt["vcodec"] = "none"

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_unsupported_output_format(
    downloader,
    info,
    monkeypatch,
):

    info["filepath"] = str(Path(info["filepath"]).with_suffix(".mkv"))

    info["ext"] = "mkv"

    processor = create_processor(
        downloader,
        monkeypatch,
    )

    with pytest.raises(PostProcessingError):

        processor.run(info)

    processor.run_ffmpeg_multiple_files.assert_not_called()


def test_merger_rejects_missing_ffmpeg_output(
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

    processor.run_ffmpeg_multiple_files.side_effect = None

    with pytest.raises(PostProcessingError):

        processor.run(info)

    operations.replace.assert_not_called()


def test_merger_rejects_empty_ffmpeg_output(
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

    def empty_merge(sources, destination, options):

        Path(destination).touch()

    processor.run_ffmpeg_multiple_files.side_effect = empty_merge

    with pytest.raises(PostProcessingError):

        processor.run(info)

    operations.replace.assert_not_called()


def test_merger_preserves_destination_created_during_merge(
    downloader,
    info,
    monkeypatch,
):

    destination = Path(info["filepath"])

    operations = Mock(spec=FileOperations)

    processor = create_processor(
        downloader,
        monkeypatch,
        operations,
    )

    def merge_with_collision(
        sources,
        temporary,
        options,
    ):

        Path(temporary).write_bytes(b"merged video")

        destination.write_bytes(b"external video")

    processor.run_ffmpeg_multiple_files.side_effect = merge_with_collision

    with pytest.raises(FileExistsError):

        processor.run(info)

    assert destination.read_bytes() == b"external video"

    assert destination.with_name("video.temp.mp4").read_bytes() == b"merged video"

    operations.replace.assert_not_called()
