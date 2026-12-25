---
title: Add word count
files: [src/textkit/counts.py]
test: python -m pytest -q tests/test_word_count.py
---
Create `src/textkit/counts.py` with `word_count(text: str) -> dict[str, int]`, counting words case-insensitively and ignoring punctuation. Make `tests/test_word_count.py` pass without editing the test.
