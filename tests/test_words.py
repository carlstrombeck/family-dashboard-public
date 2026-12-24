import pytest

from app.words import meant, mentions, same_thing


@pytest.mark.parametrize("a, b", [
    ("Mjölk ", "mjölk"), ("Tomat", "Tomater"), ("gurka", "Gurkor"), ("Köttbulle", "köttbullar"), ("Ägg", "äggen"),
    ("Mjölk, 2 l", "mjölk 2 l"), ("äpple", "äpplen"), ("Kaffe", "kaffet"), ("Ring mormor", "ring mormor!"),
])
def test_the_same_thing(a, b):
    assert same_thing(a, b) and same_thing(b, a)


@pytest.mark.parametrize("a, b", [
    ("Glas", "Glass"), ("Lim", "Lime"), ("Ost", "Ostkaka"), ("Bar", "Barn"), ("Mjölk", "Mjölk 2 l"), ("Ägg 6", "Ägg 12"),
    ("Tomat", "Tomatpuré"), ("Mjölk", "Kokosmjölk"), ("Mos", "Most"),
])
def test_different_things(a, b):
    assert not same_thing(a, b) and not same_thing(b, a)


def test_the_item_somebody_means():
    items = ["Tomatpuré", "Tomater", "Mjölk, 2 l", "Mjölk", "Boka tid hos tandläkaren", "Ostkaka"]
    assert meant("tomat", items) == 1
    assert meant("mjölken", items) == 3  # the one with the fewest words more
    assert meant("tandläkare", items) == 4
    assert meant("ost", items) is None and meant("  ", items) is None and meant("bröd", []) is None


def test_finding_events():
    assert mentions("tandläkare", "Tandläkarbesök Ellen") == 1
    assert mentions("kalas", "Barnkalas hos Nils") == 1
    assert mentions("tandläkare Ellen", "Tandläkarbesök Ellen") == 2
    assert mentions("BVC", "BVC 08.30") == 1
    assert mentions("dop", "Adoption") == 0 and mentions("möte", "Middag") == 0 and mentions("", "Middag") == 0
