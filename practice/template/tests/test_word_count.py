from textkit.counts import word_count


def test_counts_words_case_insensitively():
    assert word_count("The cat and the hat") == {"the": 2, "cat": 1, "and": 1, "hat": 1}


def test_ignores_punctuation():
    assert word_count("Hi! Hi, there.") == {"hi": 2, "there": 1}


def test_empty():
    assert word_count("   ") == {}
