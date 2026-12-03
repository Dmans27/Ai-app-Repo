"""dishes.py: which dish a search names, and which Google places fit it."""
import pytest

from dishes import find_dish, google_fits, mentions


@pytest.mark.parametrize("query, dish", [
    ("doner", "doner"),
    ("I want a Döner", "doner"),          # accents don't matter
    ("kebab", "doner"),
    ("dürüm please", "doner"),
    ("turkish doner", "doner"),           # a dish beats a cuisine
    ("thai food", "thai"),
    ("somewhere for pizza", "pizza"),
    ("hot dog", "hot dog"),
    ("Würstelstand", "hot dog"),
    ("pho", "pho"),
    ("ice cream", "ice cream"),
    ("fish & chips", "fish and chips"),
    ("ramen and beer", "ramen"),
    ("italian", "italian"),
    ("wine", "wine"),
    ("a glass of wine", "wine"),
    ("Heuriger", "wine"),
    ("vinothek", "wine"),
    ("Weinbar", "wine"),
    ("natural wines", "wine"),
])
def test_find_dish(query, dish):
    assert (find_dish(query) or {}).get("key") == dish


@pytest.mark.parametrize("query", ["food", "vegan", "phone", "cozy cafe", "twine shop", ""])
def test_not_a_dish(query):
    assert find_dish(query) is None


def test_mentions_spellings():
    d = find_dish("doner")
    assert mentions(d, "Kebap Haus")
    assert mentions(d, "DÖNER-Stand Mo")
    assert mentions(d, "Doners Inc")
    assert not mentions(d, "Donerstag")       # whole words only
    assert not mentions(d, "Anatolia")


def test_drink_keeps_its_own_groups():
    assert find_dish("wine")["groups"] == ["wine", "bars"]
    assert find_dish("doner")["groups"] == ["food"]


def place(**kw):
    return dict({"name": "", "category": "", "types": []}, **kw)


@pytest.mark.parametrize("p, fits", [
    (place(name="Mo", types=["kebab_shop"]), True),                                          # Google's own kebab type
    (place(name="Kebab Market", types=["supermarket", "food_store"]), False),                # a supermarket, whatever its name
    (place(name="Anatolia", types=["turkish_restaurant", "restaurant"]), False),             # Turkish, but no kebab in the name
    (place(name="Anatolia Kebap", types=["turkish_restaurant", "restaurant"]), True),
    (place(name="X", types=["kebab_shop"], priceLevel="PRICE_LEVEL_EXPENSIVE"), False),      # street food: not fine dining
    (place(name="X", types=["kebab_shop"], takeout=False, dineIn=True), False),              # no takeaway: not a walk-in
    (place(name="Kebab Tees", types=["clothing_store"]), False),
])
def test_google_fits_doner(p, fits):
    assert google_fits(find_dish("doner"), p) is fits


def test_google_fits_cuisine():
    thai = find_dish("thai")
    assert google_fits(thai, place(name="Bangkok", types=["thai_restaurant"]))
    assert not google_fits(thai, place(name="Thai Thai", types=["clothing_store"]))
