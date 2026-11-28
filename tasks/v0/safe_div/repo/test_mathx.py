from mathx import safe_div


def test_zero():
    assert safe_div(1, 0) is None
    assert safe_div(6, 3) == 2
