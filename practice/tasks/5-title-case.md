---
title: Add title case
files: [src/textkit/titles.py]
test: python -m pytest -q tests/test_title_case.py
---
Create `src/textkit/titles.py` with `title_case(text: str) -> str`. Capitalize each word except small words (a, an, and, of, the, to, by, in, on, or, for) inside the title, always capitalize the first and last word, and leave all-caps words such as acronyms unchanged. Make `tests/test_title_case.py` pass without editing the test.
