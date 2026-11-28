import signal

from search import bsearch


def test_finds():
    signal.alarm(5)
    assert bsearch([1, 3, 5, 7], 7) == 3
    assert bsearch([1, 3, 5, 7], 4) == -1
