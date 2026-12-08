from pathlib import Path
from unittest.mock import Mock

import pytest
from yt_dlp import YoutubeDL
from yt_dlp.postprocessor.common import PostProcessor
from yt_dlp.postprocessor.ffmpeg import FFmpegMergerPP

from core.infrastructure.filesystem.file_operations import FileOperations
from core.infrastructure.youtube.resilient_ytdlp import ResilientYoutubeDL
from core.infrastructure.youtube.postprocessors.merger import ResilientFFmpegMergerPP


@pytest.fixture
def operations():
    return Mock(spec=FileOperations)


@pytest.fixture
def downloader(operations):
    with ResilientYoutubeDL(
        {"quiet": True, "no_warnings": True}, file_operations=operations
    ) as ydl:
        yield ydl


def test_dispatch_replaces_original_merger(downloader, monkeypatch):
    original = FFmpegMergerPP(downloader)
    info = {"id": "test_video"}
    parent_run = Mock(return_value=info)
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    result = downloader.run_pp(original, info)
    processor = parent_run.call_args.args[0]
    assert isinstance(processor, ResilientFFmpegMergerPP)
    assert processor is not original
    assert result is info
    parent_run.assert_called_once()


def test_dispatch_shares_file_operations(downloader, operations, monkeypatch):
    parent_run = Mock(return_value={})
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    downloader.run_pp(FFmpegMergerPP(downloader), {})
    processor = parent_run.call_args.args[0]
    assert processor._file_operations is operations
    assert processor._downloader is downloader


def test_dispatch_preserves_resilient_merger(downloader, operations, monkeypatch):
    processor = ResilientFFmpegMergerPP(downloader, file_operations=operations)
    info = {"id": "test_video"}
    parent_run = Mock(return_value=info)
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    downloader.run_pp(processor, info)
    parent_run.assert_called_once_with(processor, info)


def test_dispatch_preserves_other_postprocessors(downloader, monkeypatch):
    processor = PostProcessor(downloader)
    info = {"id": "test_video"}
    parent_run = Mock(return_value=info)
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    downloader.run_pp(processor, info)
    parent_run.assert_called_once_with(processor, info)


def test_dispatch_preserves_custom_merger_subclasses(downloader, monkeypatch):
    class CustomMerger(FFmpegMergerPP):
        pass

    processor = CustomMerger(downloader)
    info = {"id": "test_video"}
    parent_run = Mock(return_value=info)
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    downloader.run_pp(processor, info)
    parent_run.assert_called_once_with(processor, info)


def test_dispatch_returns_parent_result(downloader, monkeypatch):
    expected = {"id": "processed"}
    parent_run = Mock(return_value=expected)
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    assert downloader.run_pp(FFmpegMergerPP(downloader), {"id": "original"}) is expected


def test_dispatch_propagates_processing_errors(downloader, monkeypatch):
    error = RuntimeError("Postprocessing failed")
    parent_run = Mock(side_effect=error)
    monkeypatch.setattr(YoutubeDL, "run_pp", parent_run)
    with pytest.raises(RuntimeError) as captured:
        downloader.run_pp(FFmpegMergerPP(downloader), {})
    assert captured.value is error
    parent_run.assert_called_once()


def test_dispatch_executes_merger_and_cleans_inputs(tmp_path, monkeypatch):
    video = tmp_path / "video.f137.mp4"
    audio = tmp_path / "video.f140.m4a"
    destination = tmp_path / "video.mp4"
    video.write_bytes(b"original video")
    audio.write_bytes(b"original audio")
    info = {
        "id": "test_video", "filepath": str(destination), "ext": "mp4",
        "vcodec": "avc1", "acodec": "aac",
        "__files_to_merge": [str(video), str(audio)],
        "__files_to_move": {str(video): "", str(audio): ""},
        "requested_formats": [
            {"filepath": str(video), "vcodec": "avc1", "acodec": "none", "protocol": "https"},
            {"filepath": str(audio), "vcodec": "none", "acodec": "aac", "protocol": "https"},
        ],
    }

    def fake_merge(sources, output, options):
        Path(output).write_bytes(b"merged video")

    merge = Mock(side_effect=fake_merge)
    monkeypatch.setattr(ResilientFFmpegMergerPP, "run_ffmpeg_multiple_files", merge)
    with ResilientYoutubeDL({"quiet": True, "no_warnings": True}) as ydl:
        result = ydl.run_pp(FFmpegMergerPP(ydl), info)
    assert result is info
    assert destination.read_bytes() == b"merged video"
    assert not video.exists()
    assert not audio.exists()
    assert info["__files_to_move"] == {}
    merge.assert_called_once()


def test_dispatch_does_not_clean_inputs_on_failure(tmp_path, monkeypatch):
    video = tmp_path / "video.f137.mp4"
    audio = tmp_path / "video.f140.m4a"
    video.write_bytes(b"original video")
    audio.write_bytes(b"original audio")
    info = {
        "id": "test_video", "filepath": str(tmp_path / "video.mp4"), "ext": "mp4",
        "vcodec": "avc1", "acodec": "aac",
        "__files_to_merge": [str(video), str(audio)],
    }
    error = OSError("Sharing violation")
    error.winerror = 32
    monkeypatch.setattr(ResilientFFmpegMergerPP, "run", Mock(side_effect=error))
    operations = Mock(spec=FileOperations)
    with ResilientYoutubeDL({"quiet": True}, file_operations=operations) as ydl:
        with pytest.raises(OSError) as captured:
            ydl.run_pp(FFmpegMergerPP(ydl), info)
    assert captured.value is error
    assert video.exists()
    assert audio.exists()
    operations.unlink.assert_not_called()
