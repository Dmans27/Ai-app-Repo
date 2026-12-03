"""/embed/google-places: the Google fallback, against a fake Google (conftest.py)."""
import embed_maps


def search(client, walk_headers, q, **extra):
    r = client.get("/embed/google-places", headers=walk_headers,
                   query_string=dict(q=q, lat=48.2, lng=16.35, radius=2000, **extra))
    assert r.status_code == 200, r.data
    return r.get_json()


def test_doner_asks_google_for_kebab_shops(client, walk_headers, google):
    search(client, walk_headers, "doner kebab", rich=1, groups="food")
    first = google.calls[0]["body"]
    assert first["includedType"] == "kebab_shop"
    assert first["strictTypeFiltering"] is True


def test_street_food_asks_about_takeaway_and_price(client, walk_headers, google):
    search(client, walk_headers, "doner kebab", rich=1)
    assert "places.takeout" in google.calls[0]["fields"]
    assert "places.priceLevel" in google.calls[0]["fields"]


def test_too_few_then_a_plain_search(client, walk_headers, google):
    search(client, walk_headers, "doner kebab", rich=1)
    assert len(google.calls) == 2
    assert "includedType" not in google.calls[1]["body"]


def test_only_places_that_fit(client, walk_headers):
    reply = search(client, walk_headers, "doner kebab", rich=1, groups="food")
    # not the supermarket, the hotel, the pricey lounge, or the Turkish grill without kebab in its name
    assert {p["name"] for p in reply["places"]} == {"Dürüm Corner", "Ali Kebap"}
    assert all(p["group"] == "food" for p in reply["places"])
    assert reply["dish"] == "doner"


def test_ordinary_search_unchanged(client, walk_headers, google):
    search(client, walk_headers, "coffee shops", rich=1)
    assert len(google.calls) == 1
    assert "includedType" not in google.calls[0]["body"]
    assert "takeout" not in google.calls[0]["fields"]      # no extra-cost fields


def test_wine_asks_for_wine_bars_without_takeaway_fields(client, walk_headers, google):
    search(client, walk_headers, "wine bar", rich=1)
    assert google.calls[0]["body"]["includedType"] == "wine_bar"
    assert "takeout" not in google.calls[0]["fields"]


def test_unknown_type_retries_without_it(google):
    embed_maps.google_text_search("x", 48.2, 16.35, included_type="bogus_type")
    assert len(google.calls) == 2
    assert "includedType" not in google.calls[1]["body"]
