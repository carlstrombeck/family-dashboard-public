"""The order of the shop, and adding up what several dishes need."""

import pytest

from app.groceries import SECTIONS, add_up, section, shop_order, worth_sorting

NAMES = list(SECTIONS)


@pytest.mark.parametrize("text, where", [
    ("Rödlök", "Frukt & grönt"), ("Morötter, 4 st", "Frukt & grönt"), ("Körsbärstomater, 250 g", "Frukt & grönt"),
    ("Knäckebröd", "Bröd"), ("Ströbröd", "Skafferi"), ("Kycklinglårfilé, 700 g", "Kött & chark"), ("Laxfilé", "Fisk"),
    ("Köttbullar", "Kött & chark"), ("Fiskbullar", "Skafferi"), ("Kanelbullar", "Bröd"), ("Vispgrädde, 3 dl", "Mejeri & ägg"),
    ("Kokosmjölk", "Skafferi"), ("Riven ost, 150 g", "Mejeri & ägg"), ("Krossade tomater, 400 g", "Skafferi"),
    ("Tomater på burk", "Skafferi"), ("Fryst spenat", "Frys"), ("Mjölkchoklad", "Dryck & godis"), ("Te", "Skafferi"),
    ("Blöjor stl 4", "Barn & hygien"), ("Toapapper", "Hushåll"), ("3 dl öl", "Dryck & godis"),
])
def test_where_things_are(text, where):
    assert NAMES[section(text)] == where


@pytest.mark.parametrize("text", ["Ringa banken", "Boka däckbyte", "Paket till Ellen", "Städa", "123", ""])
def test_what_is_not_a_grocery_is_left_alone(text):
    assert section(text) is None


def test_the_order_of_the_shop():
    things = ["Toapapper", "Mjölk", "Något annat", "Bananer", "Glass", "Bröd", "Ägg", "Äpplen"]
    assert [things[i] for i in shop_order(things)] == ["Bananer", "Äpplen", "Bröd", "Mjölk", "Ägg", "Glass", "Toapapper", "Något annat"]


def test_when_it_is_worth_offering():
    assert worth_sorting(["Mjölk", "Bananer", "Ägg", "Bröd"])
    assert not worth_sorting(["Bananer", "Bröd", "Mjölk", "Ägg"])  # in order already
    assert not worth_sorting(["Mjölk", "Bananer"])
    assert not worth_sorting(["Boka däckbyte", "Köp glödlampor", "Ringa banken", "Bananer"])  # a to-do list


def test_adding_up():
    assert add_up(["Gul lök, 1 st", "Grädde, 2 dl", "Gul lök, 2 st", "Grädde, 9 dl", "Dill"]) == ["Gul lök, 3 st", "Grädde, 1,1 l", "Dill"]
    assert add_up(["Potatis, 800 g", "Potatis, 1 kg"]) == ["Potatis, 1,8 kg"]
    assert add_up(["Ägg, 2", "Ägg, 3"]) == ["Ägg, 5"]
    assert add_up(["Dill", "Dill, 1 kruka"]) == ["Dill, 1 kruka"] and add_up(["Dill, 1 kruka", "Dill"]) == ["Dill, 1 kruka"]
    assert add_up(["Citron, 1/2", "Morötter, 3–4 st"]) == ["Citron, 1/2", "Morötter, 3–4 st"]  # one of each is left as it is
    assert add_up(["Tomater, 4 st", "Tomater, 500 g"]) == ["Tomater, 4 st", "Tomater, 500 g"]  # can't be added
