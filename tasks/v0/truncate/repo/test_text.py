from text import truncate


def test_short():
    assert truncate("hi", 5) == "hi"
    assert truncate("hello world", 8) == "hello..."
