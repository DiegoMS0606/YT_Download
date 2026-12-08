from dataclasses import FrozenInstanceError

import pytest

from core.domain.value_objects.progress import Progress


def test_progress_valid_value():
    progress = Progress(50)

    assert progress.value == 50


def test_progress_zero_is_valid():
    progress = Progress(0)

    assert progress.value == 0


def test_progress_100_is_valid():
    progress = Progress(100)

    assert progress.value == 100


def test_progress_negative_is_invalid():
    with pytest.raises(ValueError):
        Progress(-1)


def test_progress_above_100_is_invalid():
    with pytest.raises(ValueError):
        Progress(101)


@pytest.mark.parametrize(
    "value",
    [50.5, True, False, "50", None],
)
def test_progress_rejects_invalid_types(value):
    with pytest.raises(TypeError):
        Progress(value)


def test_progress_is_immutable():
    progress = Progress(50)

    with pytest.raises(FrozenInstanceError):
        progress.value = 80


def test_progress_equality_by_value():
    assert Progress(50) == Progress(50)
    assert Progress(50) != Progress(80)
