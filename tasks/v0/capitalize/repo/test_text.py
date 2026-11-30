from text import title_case


def test_empty_words():
    assert title_case("hello  world") == "Hello  World"
    assert title_case("") == ""
