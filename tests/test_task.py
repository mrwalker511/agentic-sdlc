import pytest

from sdlc.task import TaskFormatError, parse_task

GOOD = """---
title: Add a slugify helper
files: [src/textutils.py]
test: pytest -q
---
Add slugify.
"""


def test_parses_front_matter_and_goal():
    task = parse_task(GOOD)
    assert task.title == "Add a slugify helper"
    assert task.files == ["src/textutils.py"]
    assert task.test == "pytest -q"
    assert task.goal == "Add slugify."
    assert task.private is False
    assert task.slug == "add-a-slugify-helper"


@pytest.mark.parametrize(
    "text, message",
    [
        ("no front matter", "front matter"),
        ("---\ntitle: x\ntest: y\n---\n", "goal"),
        ("---\ntitle: x\n---\nDo it.", "test"),
        ("---\n- a list\n---\nDo it.", "mapping"),
    ],
)
def test_rejects_bad_files(text, message):
    with pytest.raises(TaskFormatError, match=message):
        parse_task(text)
