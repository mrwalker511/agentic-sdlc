import pytest

from textkit.kvconfig import parse_kv


def test_parses_pairs_comments_and_blank_lines():
    text = "# settings\nname = demo\n\nport=8080\n  debug =  true  \n"
    assert parse_kv(text) == {"name": "demo", "port": "8080", "debug": "true"}


def test_later_keys_win():
    assert parse_kv("a=1\na=2") == {"a": "2"}


def test_bad_line_names_its_line_number():
    with pytest.raises(ValueError, match="line 2"):
        parse_kv("ok=1\nnot a pair\n")
