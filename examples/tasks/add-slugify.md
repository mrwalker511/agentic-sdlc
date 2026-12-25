---
title: Add a slugify helper
files:
  - src/textutils.py
  - tests/test_textutils.py
test: pytest -q tests/test_textutils.py
private: false
---
Add a `slugify(text: str) -> str` function to `src/textutils.py`.

It lowercases the text, replaces runs of non-alphanumeric characters with a single hyphen,
and strips leading and trailing hyphens. Add tests covering spaces, punctuation, repeated
separators and an empty string.
