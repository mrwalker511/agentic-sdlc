---
title: Add truncate with ellipsis
files: [src/textkit/truncate.py]
test: python -m pytest -q tests/test_truncate.py
---
Create `src/textkit/truncate.py` with `truncate(text: str, limit: int) -> str`. Cut at a word boundary, add "...", never exceed `limit`, and raise `ValueError` for limits under 4. Make `tests/test_truncate.py` pass without editing the test.
