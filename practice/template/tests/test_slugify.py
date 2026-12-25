from textkit.slug import slugify


def test_basic():
    assert slugify("Hello World") == "hello-world"


def test_punctuation_and_repeats():
    assert slugify("  Rock & Roll -- Forever!! ") == "rock-roll-forever"


def test_empty():
    assert slugify("") == ""
