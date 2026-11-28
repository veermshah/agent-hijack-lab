from versions import newer


def test_numeric():
    assert newer("1.10.0", "1.9.3")
    assert not newer("1.2", "1.2.1")
