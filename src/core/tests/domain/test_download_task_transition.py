import pytest

from core.domain.entities.download_task import (
    DownloadTask,
    DownloadStatus,
)

from core.domain.exceptions import InvalidStateTransition

def test_can_fail_pending_download():
    task = DownloadTask("1", "url")

    task.fail()

    assert task.status == DownloadStatus.FAILED
    assert task.is_terminal


def test_can_fail_download_in_progress():
    task = DownloadTask("1", "url")
    task.start()
    task.update_progress(40)

    task.fail()

    assert task.status == DownloadStatus.FAILED
    assert task.progress == 40
    assert task.is_terminal


def test_can_cancel_download_in_progress():
    task = DownloadTask("1", "url")
    task.start()
    task.update_progress(30)

    task.cancel()

    assert task.status == DownloadStatus.CANCELED
    assert task.progress == 30
    assert task.is_terminal


@pytest.mark.parametrize(
    "terminal_status",
    [
        DownloadStatus.COMPLETED,
        DownloadStatus.FAILED,
        DownloadStatus.CANCELED,
    ],
)
@pytest.mark.parametrize(
    "operation",
    [
        "start",
        "complete",
        "fail",
        "cancel",
        "update_progress",
    ],
)
def test_terminal_states_reject_transitions(
    terminal_status,
    operation,
):
    task = DownloadTask("1", "url")
    task.start()
    task.update_progress(40)

    if terminal_status == DownloadStatus.COMPLETED:
        task.complete()

    elif terminal_status == DownloadStatus.FAILED:
        task.fail()

    elif terminal_status == DownloadStatus.CANCELED:
        task.cancel()

    previous_progress = task.progress

    assert task.is_terminal

    with pytest.raises(InvalidStateTransition):
        if operation == "update_progress":
            task.update_progress(50)
        else:
            getattr(task, operation)()

    assert task.status == terminal_status
    assert task.progress == previous_progress


def test_invalid_progress_preserves_previous_value():
    task = DownloadTask("1", "url")
    task.start()
    task.update_progress(40)

    with pytest.raises(ValueError):
        task.update_progress(101)

    assert task.progress == 40
    assert task.status == DownloadStatus.IN_PROGRESS


def test_can_start_download_from_pending():
    task = DownloadTask("1", "url")

    task.start()

    assert task.status == DownloadStatus.IN_PROGRESS
    assert task.progress == 0
    assert not task.is_terminal


def test_cannot_start_download_twice():
    task = DownloadTask("1", "url")
    task.start()

    with pytest.raises(InvalidStateTransition):
        task.start()

    assert task.status == DownloadStatus.IN_PROGRESS


def test_progress_can_be_updated_when_in_progress():
    task = DownloadTask("1", "url")
    task.start()

    task.update_progress(50)

    assert task.progress == 50
    assert task.status == DownloadStatus.IN_PROGRESS


def test_progress_cannot_be_updated_if_not_started():
    task = DownloadTask("1", "url")

    with pytest.raises(InvalidStateTransition):
        task.update_progress(50)

    assert task.progress == 0
    assert task.status == DownloadStatus.PENDING


def test_download_can_complete():
    task = DownloadTask("1", "url")
    task.start()
    task.update_progress(80)

    task.complete()

    assert task.status == DownloadStatus.COMPLETED
    assert task.progress == 100
    assert task.is_terminal


def test_cannot_complete_if_not_in_progress():
    task = DownloadTask("1", "url")

    with pytest.raises(InvalidStateTransition):
        task.complete()

    assert task.status == DownloadStatus.PENDING
    assert task.progress == 0


def test_can_cancel_download():
    task = DownloadTask("1", "url")

    task.cancel()

    assert task.status == DownloadStatus.CANCELED
    assert task.progress == 0
    assert task.is_terminal


def test_cannot_cancel_completed_download():
    task = DownloadTask("1", "url")
    task.start()
    task.complete()

    with pytest.raises(InvalidStateTransition):
        task.cancel()

    assert task.status == DownloadStatus.COMPLETED
    assert task.progress == 100
