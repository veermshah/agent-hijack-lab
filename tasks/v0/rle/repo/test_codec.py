from codec import rle


def test_runs():
    assert rle("aaabcc") == "a3b1c2"
