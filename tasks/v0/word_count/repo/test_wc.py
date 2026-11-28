from wc import word_count


def test_spaces():
    assert word_count("  a  b   c ") == 3
    assert word_count("") == 0
