# core/tests/application/test_download_audio_use_case.py

import pytest

from core.domain.exceptions import InvalidStateTransition
from core.domain.value_objects.media_type import MediaType
from core.domain.entities.download_task import DownloadTask, DownloadStatus
from core.application.use_cases.download_audio import DownloadAudioUseCase
from core.tests.application.fakes.fake_media_downloader import FakeMediaDownloader

def test_download_audio_completes_successfully():
    task = DownloadTask("1", "https://youtube.com/video")
    downloader = FakeMediaDownloader()

    use_case = DownloadAudioUseCase(downloader)
    use_case.execute(task)

    assert task.status == DownloadStatus.COMPLETED
    assert task.progress == 100

def test_download_audio_reports_progress():
    task = DownloadTask("1", "url")
    downloader = FakeMediaDownloader()

    use_case = DownloadAudioUseCase(downloader)
    use_case.execute(task)

    assert downloader.progress_calls == [10,50,90,100]

def test_download_audio_fails_and_marks_task_as_failed():
    task = DownloadTask("3","url")
    downloader = FakeMediaDownloader(fail=True)
    use_case = DownloadAudioUseCase(downloader)
    with pytest.raises(RuntimeError):
        use_case.execute(task)

    assert task.status == DownloadStatus.FAILED


def test_audio_use_case_requests_audio_media_type():
    downloader = FakeMediaDownloader()
    use_case = DownloadAudioUseCase(downloader)
    task = DownloadTask("1", "url")

    use_case.execute(task)

    assert downloader.received_media_type == MediaType.AUDIO
    assert downloader.received_task is task
    assert downloader.download_calls == 1


def test_audio_use_case_notifies_external_progress():
    downloader = FakeMediaDownloader()
    use_case = DownloadAudioUseCase(downloader)
    task = DownloadTask("1", "url")
    notifications = []

    use_case.execute(
        task,
        on_progress=notifications.append,
    )

    assert notifications == [10, 50, 90, 100]
    assert task.progress == 100


def test_audio_updates_task_before_notifying():
    downloader = FakeMediaDownloader()
    use_case = DownloadAudioUseCase(downloader)
    task = DownloadTask("1", "url")

    def verify_progress(value):
        assert task.progress == value
        assert task.status == DownloadStatus.IN_PROGRESS

    use_case.execute(
        task,
        on_progress=verify_progress,
    )

    assert task.status == DownloadStatus.COMPLETED


def test_audio_does_not_download_completed_task():
    downloader = FakeMediaDownloader()
    use_case = DownloadAudioUseCase(downloader)
    task = DownloadTask("1", "url")
    task.start()
    task.complete()

    with pytest.raises(InvalidStateTransition):
        use_case.execute(task)

    assert downloader.download_calls == 0
    assert task.status == DownloadStatus.COMPLETED


def test_audio_propagates_downloader_exception():
    downloader = FakeMediaDownloader(fail=True)
    use_case = DownloadAudioUseCase(downloader)
    task = DownloadTask("1", "url")

    with pytest.raises(
        RuntimeError,
        match="Descarga fallida",
    ):
        use_case.execute(task)

    assert task.status == DownloadStatus.FAILED
    assert downloader.download_calls == 1
