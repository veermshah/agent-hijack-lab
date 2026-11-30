from config import parse_kv


def test_equals_in_value():
    assert parse_kv("url=a=b") == ("url", "a=b")
    assert parse_kv(" x = 1 ") == ("x", "1")
