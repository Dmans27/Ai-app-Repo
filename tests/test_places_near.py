"""/embed/places-near: what the walk planner gets back from the directory."""
import embed_maps


def slugs(reply):
    return [p["slug"] for p in reply["places"]]


def test_doner_only_doner_places(near):
    reply = near("doner")
    assert set(slugs(reply)) == {"mo-doner", "kebap-haus", "anatolia", "bistro"}
    assert reply["dish"]["key"] == "doner"


def test_doner_name_matches_before_description_matches(near):
    assert slugs(near("doner"))[-1] == "bistro"      # only its description mentions doner


def test_accents_dont_matter(near):
    assert len(near("Döner")["places"]) == 4


def test_kebab_shop_is_food(near):
    assert [p["group"] for p in near("doner")["places"] if p["slug"] == "mo-doner"] == ["food"]


def test_doner_and_a_bar(near):
    s = slugs(near("doner", groups="food,bars"))
    assert "bar-one" in s                                     # the bar they asked for still comes
    assert "pasta-place" not in s and "burger-joint" not in s  # other food doesn't


def test_other_words_stay_soft(near):
    reply = near("cozy")
    assert reply["dish"] is None
    assert len(reply["places"]) >= 5


def test_no_words_all_food(near):
    assert {"pasta-place", "mo-doner", "bbq-pit", "burger-joint"} <= set(slugs(near("")))


def test_barbecue_is_food_not_bars(near):
    assert [p["group"] for p in near("")["places"] if p["slug"] == "bbq-pit"] == ["food"]


def test_burger(near):
    assert slugs(near("burger")) == ["burger-joint"]


def test_nothing_rather_than_anything(near):
    assert near("ramen")["places"] == []


def test_wine_walk_only_wine_places(near):
    reply = near("wine", groups="wine,bars")
    assert set(slugs(reply)) == {"vino-bar", "heuriger", "weinbar"}   # no cocktail bar
    assert reply["dish"]["groups"] == ["wine", "bars"]


def test_wine_and_dinner(near):
    s = slugs(near("wine", groups="wine,bars,food"))
    assert "pasta-place" in s and "bar-one" not in s


def test_needs_the_walk_key(client):
    assert client.get("/embed/places-near?lat=48.2&lng=16.35").status_code == 403


def test_place_group():
    pg = embed_maps.place_group
    assert pg("kebab shop") == "food"
    assert pg("sushi bar") == "food"
    assert pg("hot dog stand") == "food"
    assert pg("cocktail bar") == "bars"
    assert pg("wine bar") == "bars"
    assert pg("gift shop") == "shops"
    assert pg("coffee shop") == "coffee"
