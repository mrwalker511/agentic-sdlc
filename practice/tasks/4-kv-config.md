---
title: Add key value config parser
files: [src/textkit/kvconfig.py]
test: python -m pytest -q tests/test_kv_config.py
---
Create `src/textkit/kvconfig.py` with `parse_kv(text: str) -> dict[str, str]`. Skip blank lines and `#` comments, trim spaces, let later keys win, and raise `ValueError` naming the line number for a line without `=`. Make `tests/test_kv_config.py` pass without editing the test.
