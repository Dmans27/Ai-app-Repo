"""
Plaza pages: /plaza/<slug> (and /embed/plaza/<slug> for other sites to embed).

One shopping plaza on its own page: the map opens zoomed in on the plaza with its boundary
line drawn round it (its outline in plazas.py), every published listing inside the box gets a pin with an icon, pills along
the top filter by kind (Eat, Coffee & sweets, Drinks, Shop...), and a list of store cards
sits beside the map (under it on phones). Tapping a pin opens its card; tapping a card
flies to its pin.

Nothing here writes to the database. The stores come from the directory's own listings,
so a store added by hand in the admin shows up too, as long as it sits inside the line.
"""

import os
import re

from flask import abort, jsonify, render_template, request, url_for
from sqlalchemy import text as sql_text

from embed_maps import STYLES, _count, _engine, _rating, _safe_http
from plazas import in_plaza, plaza, ring

MAX_PLAZA_PLACES = 250

# The pills, in order. Each listing goes in the first group whose words appear in its category
# (regular expressions; r"bar\b" is the whole word only)
# (so "coffee shop" is Coffee & sweets, not Shop, and "sushi bar" is Eat, not Drinks).
PLAZA_GROUPS = [
    ("sweets", "Coffee & sweets", "#C6935A",
     ("coffee", "cafe", "café", "espresso", "bakery", "bake shop", "patisserie", "pastry", "dessert", "ice cream",
      "gelat", "frozen yogurt", "chocolate", "candy", "confection", "donut", "doughnut", "cupcake", "juice", "smoothie",
      "tea house", "bubble tea", "acai")),
    ("eat", "Eat", "#E2574C",
     ("restaurant", "food", "pizz", "burger", "sandwich", r"deli\b", "delicatessen", "sushi", "taco", "steak", "grill", "bistro",
      "kitchen", "brasserie", "trattoria", "diner", "brunch", "breakfast", "seafood", "poke", "ramen", "noodle",
      "bagel", "salad", "eatery", "meal")),
    ("drinks", "Drinks", "#B368F7",
     (r"bar\b", r"pub\b", "wine", "cocktail", "brewery", "taproom", "lounge", "night club", "nightclub", "liquor")),
    ("beauty", "Beauty & fitness", "#E06BA8",
     ("salon", r"spa\b", "beauty", "nail", "barber", "hair", "skin", "cosmetic", "lash", "brow", "wax", "massage",
      "fitness", r"gym\b", "yoga", "pilates", "cycling studio", "barre", "wellness", "medical spa", "dermatolog")),
    ("see", "See & do", "#E8833A",
     ("museum", "gallery", "theater", "theatre", "cinema", "movie", "amphitheater", "amphitheatre", "event venue",
      "entertainment", "attraction", r"park\b", "landmark", "bowling", "arcade", "escape room", "performing arts")),
    ("shop", "Shop", "#F5B301",
     ("shop", "store", "boutique", "jewel", "clothing", "apparel", "fashion", "shoe", "furniture", "home goods",
      "gift", "book", "optic", "eyewear", "outlet", "florist", "market", "mall", "watch", "perfume", "toy")),
    ("more", "More", "#2f9e7e", ()),
]
GROUP_KEYS = [g[0] for g in PLAZA_GROUPS]


# Each word must start a word in the category ("bar" is a bar, never a barber).
_GROUP_RES = [(key, re.compile(r"\b(?:" + "|".join(words) + ")")) for key, _l, _c, words in PLAZA_GROUPS if words]


def plaza_group(category):
    c = (category or "").lower()
    for key, rx in _GROUP_RES:
        if rx.search(c):
            return key
    return "more"


def _pretty(category):
    """'italian restaurant' -> 'Italian restaurant' for the card."""
    c = " ".join(str(category or "").split())
    return c[:1].upper() + c[1:] if c else ""


def _directions(name, address, place_id):
    from urllib.parse import quote
    q = quote(", ".join(p for p in (name, address) if p))
    url = f"https://www.google.com/maps/search/?api=1&query={q}"
    if place_id:
        url += "&query_place_id=" + quote(place_id)
    return url


def plaza_places(app, p):
    """Every published listing inside the plaza's outline, as the page's pins and cards."""
    box = p["box"]
    sql = ("SELECT id, slug, name, category, address, phone, website, description, latitude, longitude, "
           "google_rating, google_rating_count, place_id, "
           "COALESCE(NULLIF(photo_url, ''), NULLIF(card_image_url, '')) AS photo_url "
           "FROM listings WHERE status = 'published' AND slug IS NOT NULL "
           "AND latitude BETWEEN :s AND :n AND longitude BETWEEN :w AND :e "
           "ORDER BY name LIMIT :lim")
    with _engine(app).connect() as conn:
        rows = [dict(r._mapping) for r in conn.execute(sql_text(sql), {
            "s": box["south"], "n": box["north"], "w": box["west"], "e": box["east"], "lim": MAX_PLAZA_PLACES})]
    out = []
    for r in rows:
        if not in_plaza(p, r.get("latitude"), r.get("longitude")):
            continue
        slug = r["slug"]
        has_photo = bool(r.get("place_id") or _safe_http(r.get("photo_url")))
        out.append({
            "slug": slug,
            "name": r.get("name") or "",
            "category": _pretty(r.get("category")),
            "group": plaza_group(r.get("category")),
            "lat": float(r["latitude"]),
            "lng": float(r["longitude"]),
            "address": (r.get("address") or "").split(",")[0],
            "phone": " ".join(str(r.get("phone") or "").split())[:40],
            "website": _safe_http(r.get("website")),
            "about": " ".join(str(r.get("description") or "").split())[:180],
            "rating": _rating(r.get("google_rating")),
            "ratingCount": _count(r.get("google_rating_count")),
            "photo": url_for("embed_listing_photo", slug=slug, w=500) if has_photo else None,
            "page": url_for("listing_page", slug=slug) if "listing_page" in app.view_functions else f"/listing/{slug}",
            "directions": _directions(r.get("name") or "", r.get("address") or "", r.get("place_id") or ""),
        })
    return out


def register_plaza_routes(app):

    @app.get("/plaza/<slug>")
    @app.get("/embed/plaza/<slug>", endpoint="embed_plaza")
    def plaza_page(slug):
        p = plaza(slug)
        if not p:
            abort(404)
        try:
            places = plaza_places(app, p)
        except Exception as exc:  # noqa: BLE001
            print(f"[plaza] {slug}: query failed: {exc}", flush=True)
            places = []
        counts = {k: 0 for k in GROUP_KEYS}
        for place in places:
            counts[place["group"]] += 1
        groups = [{"key": k, "label": label, "color": color, "count": counts[k]}
                  for k, label, color, _w in PLAZA_GROUPS if counts[k]]
        style_key = request.args.get("style", "light")
        payload = {
            "token": os.environ.get("MAPBOX_TOKEN") or "",
            "style": STYLES.get(style_key, STYLES["light"]),
            "dark": style_key == "dark",
            "plaza": {"slug": slug, "name": p["name"], "city": p.get("city", ""), "state": p.get("state", ""),
                      "tagline": p.get("tagline", ""), "box": p["box"],
                      "outline": ring(p["outline"])},
            "places": places,
            "groups": groups,
            "embedded": request.path.startswith("/embed/"),
        }
        title = f"{p['name']} map" + (f" · {p['city']}" if p.get("city") else "")
        return render_template("plaza_map.html", payload=payload, title=title)

    @app.get("/embed/plaza-places/<slug>")
    def plaza_places_json(slug):
        """The plaza's stores as JSON, for LocalLane's own map (the-sod-father: /plaza/<slug>, plaza_page.py),
        which shows them like a shared list: its walking map, pins, pills and cards."""
        p = plaza(slug)
        if not p:
            return jsonify(error="not_found"), 404
        try:
            places = plaza_places(app, p)
        except Exception as exc:  # noqa: BLE001
            print(f"[plaza] {slug}: query failed: {exc}", flush=True)
            return jsonify(error="unavailable"), 503
        keep = ("slug", "name", "category", "group", "lat", "lng", "address", "rating", "ratingCount")
        reply = jsonify(plaza={"slug": slug, "name": p["name"], "city": p.get("city", ""), "state": p.get("state", ""),
                               "tagline": p.get("tagline", ""), "box": p["box"],
                               "outline": ring(p["outline"])},
                        places=[{k: x[k] for k in keep} for x in places])
        reply.headers["Cache-Control"] = "public, max-age=300"
        return reply
