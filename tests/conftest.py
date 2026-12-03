"""Test setup for the directory app (embed_maps.py, dishes.py).

Everything runs against a throwaway in-memory SQLite database and a fake Google:
no keys.env, no Render database, no real Google or Mapbox calls, nothing billed.

Run from the ai-app folder:   python -m pytest
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# Set before embed_maps is imported. Fake values only: the tests never talk to the real services.
WALK_KEY = "test-walk-key-" + "x" * 18
os.environ["WALK_PLAN_KEY"] = WALK_KEY
os.environ["GOOGLE_MAPS_API_KEY"] = "fake-google-key"
os.environ.setdefault("MAPBOX_TOKEN", "pk.eyJ1IjoidGVzdCIsImEiOiJ0ZXN0In0.test")
os.environ.setdefault("GOOGLE_DAILY_CAP", "100000")

from flask import Flask                                   # noqa: E402
from flask_sqlalchemy import SQLAlchemy                   # noqa: E402
from sqlalchemy import text                               # noqa: E402
from sqlalchemy.pool import StaticPool                    # noqa: E402

import embed_maps                                         # noqa: E402

# Listings around one spot in Vienna (48.2, 16.35), all within a few hundred metres.
# (slug, name, category, description, my_tags, lat, lng, rating, photo_url)
LISTINGS = [
    ("mo-doner", "Mo's Döner", "kebab shop", "", "", 48.2000, 16.3500, 4.6, "https://img.example.com/p.jpg"),
    ("kebap-haus", "Kebap Haus", "restaurant", "", "", 48.2010, 16.3510, 4.2, None),
    ("anatolia", "Anatolia", "turkish restaurant", "Grill plates.", "doner, takeaway, walk-in", 48.2020, 16.3490, 4.4, None),
    ("pasta-place", "Pasta Place", "italian restaurant", "Fresh pasta.", "", 48.2005, 16.3505, 4.9, None),
    ("burger-joint", "Burger Joint", "restaurant", "Burgers and fries", "", 48.2003, 16.3503, 4.7, None),
    ("bar-one", "Bar One", "cocktail bar", "", "", 48.2001, 16.3501, 4.5, None),
    ("bbq-pit", "Smoky Pit", "barbecue restaurant", "", "", 48.2002, 16.3502, 4.5, None),
    ("bistro", "Bistro Blue", "restaurant", "Our menu has a famous doner plate", "", 48.2004, 16.3504, 4.8, None),
    ("vino-bar", "Vinothek Zum Glas", "wine bar", "", "", 48.2006, 16.3506, 4.7, None),
    ("heuriger", "Heuriger Schmid", "restaurant", "Young wine from our own vineyard", "", 48.2007, 16.3507, 4.6, None),
    ("weinbar", "Weinbar Rudi", "bar", "", "", 48.2008, 16.3508, 4.4, None),
]


# ── A fake Google Places (Text Search) ─────────────────────────────────────
def gplace(pid, name, ptype, types, **extra):
    p = {"id": pid, "displayName": {"text": name}, "formattedAddress": "Wien", "location": {"latitude": 48.2, "longitude": 16.35},
         "primaryType": ptype, "types": types, "businessStatus": "OPERATIONAL", "rating": 4.5, "userRatingCount": 100,
         "primaryTypeDisplayName": {"text": ptype.replace("_", " ")}}
    p.update(extra)
    return p


# What a plain search returns: a mix, including things a doner search must NOT show.
GOOGLE_PLAIN = [
    gplace("gid0000001a", "Kebab Market", "supermarket", ["supermarket", "food_store"]),
    gplace("gid0000002a", "Istanbul Grill", "turkish_restaurant", ["turkish_restaurant", "restaurant"]),
    gplace("gid0000003a", "Ali Kebap", "turkish_restaurant", ["turkish_restaurant", "restaurant"], takeout=True, dineIn=True),
    gplace("gid0000004a", "Fancy Doner Lounge", "fine_dining_restaurant", ["fine_dining_restaurant", "restaurant"],
           priceLevel="PRICE_LEVEL_VERY_EXPENSIVE"),
    gplace("gid0000005a", "Hotel Kebab", "hotel", ["hotel", "lodging"]),
]
# What a search with includedType returns (Google's strict type filter).
GOOGLE_TYPED = [gplace("gid0000006a", "Dürüm Corner", "kebab_shop", ["kebab_shop", "food"], takeout=True)]


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


class FakeGoogle:
    """Stands in for requests.post to Google. .calls records what was asked."""

    def __init__(self):
        self.calls = []

    def __call__(self, url, json=None, timeout=None, headers=None):
        self.calls.append({"url": url, "body": json, "fields": (headers or {}).get("X-Goog-FieldMask", "")})
        if json.get("includedType") == "bogus_type":
            return FakeResponse(400, {"error": "unknown type"})
        if json.get("includedType"):
            return FakeResponse(200, {"places": GOOGLE_TYPED})
        return FakeResponse(200, {"places": GOOGLE_PLAIN})


class SavedList:   # embed_maps wants the model; these tests never use it
    pass


@pytest.fixture(scope="session")
def app():
    app = Flask(__name__, template_folder=os.path.join(ROOT, "templates"))
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
    db = SQLAlchemy(app)
    with app.app_context():
        with db.engine.begin() as c:
            c.execute(text(
                "CREATE TABLE listings (id INTEGER PRIMARY KEY, slug TEXT, name TEXT, category TEXT, city TEXT, state TEXT, "
                "address TEXT, description TEXT, latitude REAL, longitude REAL, google_rating REAL, google_rating_count INT, "
                "my_rating REAL, my_take TEXT, my_tags TEXT, peanut_free INT, peanut_walkers INT, status TEXT, place_id TEXT, "
                "phone TEXT, website TEXT, source TEXT, featured INT, created_at TEXT, updated_at TEXT, photo_url TEXT, "
                "card_image_url TEXT, photo_urls_json TEXT)"))
            for slug, name, cat, desc, tags, lat, lng, rating, photo in LISTINGS:
                c.execute(text("INSERT INTO listings (slug, name, category, description, my_tags, latitude, longitude, "
                               "google_rating, status, city, photo_url) VALUES (:s, :n, :c, :d, :t, :la, :ln, :r, "
                               "'published', 'Vienna', :ph)"),
                          dict(s=slug, n=name, c=cat, d=desc, t=tags, la=lat, ln=lng, r=rating, ph=photo))

    def query_one(sql, params=None):
        with db.engine.connect() as c:
            row = c.execute(text(sql), params or {}).first()
            return dict(row._mapping) if row else None

    real_ensure = embed_maps._ensure_tables
    embed_maps._ensure_tables = lambda app: None      # the test table above is all these routes need
    try:
        with app.app_context():
            embed_maps.register_embed_routes(app, SavedList, query_one)
    finally:
        embed_maps._ensure_tables = real_ensure
    return app


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def walk_headers():
    return {"X-Walk-Key": WALK_KEY}


@pytest.fixture(autouse=True)
def google(monkeypatch):
    """Every test gets the fake Google, and any other outside call (Google photos, Mapbox
    geocoding...) fails at once: nothing real can be called, or billed, by accident."""
    import requests

    fake = FakeGoogle()

    def no_network(url, *a, **k):
        raise requests.ConnectionError(f"tests don't call outside services ({str(url)[:60]})")
    monkeypatch.setattr(requests, "post", fake)
    monkeypatch.setattr(requests, "get", no_network)
    monkeypatch.setattr(requests, "request", no_network)
    return fake


@pytest.fixture()
def near(client, walk_headers):
    """near(q, groups) -> the /embed/places-near reply (what the walk planner asks the directory)."""
    def ask(q, groups="food", **extra):
        r = client.get("/embed/places-near", headers=walk_headers,
                       query_string=dict(lat=48.2, lng=16.35, radius=2000, q=q, groups=groups, **extra))
        assert r.status_code == 200, r.data
        return r.get_json()
    return ask
