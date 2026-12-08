import pytest

from core.domain.entities.download_task import (
    DownloadTask,
    DownloadStatus,
)


def test_new_task_starts_as_pending():
    task = DownloadTask(
        "1",
        "https://youtube.com/video",
    )

    assert task.status == DownloadStatus.PENDING
    assert task.progress == 0
    assert not task.is_terminal


def test_task_preserves_identifier_and_url():
    task = DownloadTask(
        "task-001",
        "https://youtube.com/video",
    )

    assert task.id == "task-001"
    assert task.source_url == "https://youtube.com/video"


@pytest.mark.parametrize("task_id", ["", " ", "   "])
def test_task_rejects_empty_identifier(task_id):
    with pytest.raises(ValueError):
        DownloadTask(task_id, "url")


@pytest.mark.parametrize("source_url", ["", " ", "   "])
def test_task_rejects_empty_url(source_url):
    with pytest.raises(ValueError):
        DownloadTask("1", source_url)


@pytest.mark.parametrize("task_id", [None, 123, True])
def test_task_rejects_invalid_identifier_type(task_id):
    with pytest.raises(TypeError):
        DownloadTask(task_id, "url")


@pytest.mark.parametrize("source_url", [None, 123, True])
def test_task_rejects_invalid_url_type(source_url):
    with pytest.raises(TypeError):
        DownloadTask("1", source_url)


def test_task_strips_surrounding_whitespace():
    task = DownloadTask(
        "  task-001  ",
        "  https://youtube.com/video  ",
    )

    assert task.id == "task-001"
    assert task.source_url == "https://youtube.com/video"
