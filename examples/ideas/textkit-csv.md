---
title: CSV helpers for textkit
private: false
---
textkit needs a couple of small CSV helpers. One reads a CSV string into a list of dicts keyed
by the header row, trimming whitespace around values. Another writes a list of dicts back out
as CSV text with a stable column order taken from the first row. Empty input should give an
empty list, and a row with the wrong number of fields should raise a ValueError that names the
row number.
