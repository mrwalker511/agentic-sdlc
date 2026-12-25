from textkit.titles import title_case


def test_small_words_stay_lowercase_inside():
    assert title_case("the lord of the rings") == "The Lord of the Rings"


def test_first_and_last_words_are_capitalized():
    assert title_case("a tale to live by") == "A Tale to Live By"


def test_keeps_existing_acronyms():
    assert title_case("an intro to NASA and the ESA") == "An Intro to NASA and the ESA"
