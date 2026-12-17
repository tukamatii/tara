import pytest

from kegs.templatetags.tara import plural, rub


@pytest.mark.parametrize(
    ("count", "word"),
    [(1, "кега"), (2, "кеги"), (5, "кег"), (11, "кег"), (21, "кега"), (22, "кеги"), (112, "кег")],
)
def test_plural(count, word):
    assert plural(count, "кега,кеги,кег") == word


def test_rub_groups_thousands():
    assert rub(294000) == "294\u202f000\u202f₽"
    assert rub(None) == "0\u202f₽"
