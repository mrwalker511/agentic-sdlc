import pytest

from textkit.truncate import truncate


def test_short_text_is_unchanged():
    assert truncate("short", 10) == "short"


def test_cuts_at_word_boundary_with_ellipsis():
    assert truncate("The quick brown fox jumps", 15) == "The quick..."


def test_result_never_exceeds_limit():
    assert len(truncate("abcdefghijklmnop", 8)) <= 8


def test_rejects_tiny_limits():
    with pytest.raises(ValueError):
        truncate("anything", 3)
