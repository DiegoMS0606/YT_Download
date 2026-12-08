from unittest.mock import Mock

import pytest

from core.infrastructure.filesystem.download_workspace import (
    DownloadWorkspace,
    get_default_workspace_root,
)


def test_default_workspace_uses_local_app_data(
    monkeypatch,
    tmp_path,
):

    monkeypatch.setenv(
        "LOCALAPPDATA",
        str(tmp_path),
    )

    assert get_default_workspace_root() == (tmp_path / "Downloader_FMS" / "workspaces")


def test_default_workspace_has_temp_fallback(
    monkeypatch,
    tmp_path,
):

    monkeypatch.delenv(
        "LOCALAPPDATA",
        raising=False,
    )

    monkeypatch.setattr(
        "core.infrastructure.filesystem.download_workspace.tempfile.gettempdir",
        lambda: str(tmp_path),
    )

    assert get_default_workspace_root() == (tmp_path / "Downloader_FMS" / "workspaces")


def test_workspace_is_not_created_automatically(
    tmp_path,
):

    root = tmp_path / "workspaces"

    workspace = DownloadWorkspace(root=root)

    assert not workspace.exists
    assert not root.exists()


def test_workspace_path_requires_creation(
    tmp_path,
):

    workspace = DownloadWorkspace(root=tmp_path)

    with pytest.raises(RuntimeError):
        _ = workspace.path


def test_create_workspace(tmp_path):

    root = tmp_path / "workspaces"

    workspace = DownloadWorkspace(root=root)

    path = workspace.create()

    assert path.is_dir()
    assert path.parent == root.resolve()
    assert path.name.startswith("download_")
    assert workspace.exists
    assert workspace.path == path


def test_create_is_idempotent(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    first = workspace.create()
    second = workspace.create()

    assert first == second


def test_workspaces_are_isolated(tmp_path):

    first = DownloadWorkspace(root=tmp_path)
    second = DownloadWorkspace(root=tmp_path)

    first_path = first.create()
    second_path = second.create()

    assert first_path != second_path

    (first_path / "audio.mp3").write_bytes(b"audio")

    assert not (second_path / "audio.mp3").exists()


def test_list_files(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    path = workspace.create()

    (path / "audio.mp3").write_bytes(b"audio")
    (path / "cover.png").write_bytes(b"cover")

    assert workspace.list_files() == [
        path / "audio.mp3",
        path / "cover.png",
    ]


def test_list_files_before_creation(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    assert workspace.list_files() == []


def test_cleanup_empty_workspace(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    path = workspace.create()

    workspace.cleanup()

    assert not path.exists()
    assert not workspace.exists
    assert tmp_path.exists()


def test_cleanup_workspace_with_files(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    path = workspace.create()

    (path / "audio.webm").write_bytes(b"audio")
    (path / "cover.webp").write_bytes(b"cover")

    workspace.cleanup()

    assert not path.exists()


def test_cleanup_preserves_other_workspaces(tmp_path):

    first = DownloadWorkspace(root=tmp_path)
    second = DownloadWorkspace(root=tmp_path)

    first.create()
    second_path = second.create()

    audio = second_path / "audio.mp3"
    audio.write_bytes(b"audio")

    first.cleanup()

    assert second_path.exists()
    assert audio.read_bytes() == b"audio"


def test_cleanup_preserves_external_files(tmp_path):

    external = tmp_path / "external.mp3"
    external.write_bytes(b"external audio")

    workspace = DownloadWorkspace(root=tmp_path)

    workspace.create()
    workspace.cleanup()

    assert external.read_bytes() == b"external audio"


def test_cleanup_is_idempotent(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    workspace.create()

    workspace.cleanup()
    workspace.cleanup()

    assert not workspace.exists


def test_cleanup_before_creation(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    workspace.cleanup()

    assert not workspace.exists


def test_cannot_recreate_cleaned_workspace(tmp_path):

    workspace = DownloadWorkspace(root=tmp_path)

    workspace.create()
    workspace.cleanup()

    with pytest.raises(RuntimeError):
        workspace.create()


def test_cleanup_rejects_unexpected_directories(
    tmp_path,
):

    workspace = DownloadWorkspace(root=tmp_path)

    path = workspace.create()

    audio = path / "audio.mp3"
    audio.write_bytes(b"audio")

    nested = path / "unexpected"
    nested.mkdir()

    with pytest.raises(RuntimeError):
        workspace.cleanup()

    assert audio.exists()
    assert nested.exists()


def test_cleanup_propagates_file_operation_error(
    tmp_path,
):

    operations = Mock()

    operations.unlink.side_effect = OSError("Archivo bloqueado")

    workspace = DownloadWorkspace(
        root=tmp_path,
        file_operations=operations,
    )

    path = workspace.create()

    audio = path / "audio.mp3"
    audio.write_bytes(b"audio")

    with pytest.raises(OSError):
        workspace.cleanup()

    assert workspace.exists
    assert audio.exists()

    operations.unlink.assert_called_once_with(
        audio,
        missing_ok=True,
    )
