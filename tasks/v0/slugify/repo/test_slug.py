from slug import slugify


def test_dash():
    assert slugify("Hello World") == "hello-world"
