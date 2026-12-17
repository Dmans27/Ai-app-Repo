"""
Mizner Park (Boca Raton, FL) importer: every store, restaurant and spot in the plaza
-----------------------------------------------------------------------------------
Fills the plaza page (/plaza/mizner-park) with the plaza's businesses from Google. It only
searches inside the rectangle round the plaza's outline in plazas.py, and keeps only places inside
the boundary line itself, so nothing from down the street gets in.

Unlike the restaurant importers, a plaza map wants every store -- chains and all, any rating
-- because visitors are looking for "where's the shoe store", not the best-rated one. Offices,
apartments, parking and ATMs in the plaza's towers are left out.

Each place is saved as a normal published listing (city Boca Raton), so it also shows on your
other maps and in the walk planner. Categories come from Google ("Clothing store" is saved as
"clothing shop" so the main map files it under Shops). No photo links are stored: the page
loads each place's Google photos live from its place id, like the Palm Beach importer.

Cost: up to 3 pages for each search word below, so at most about 70 Text Search
(Enterprise) requests for a full run, plus 1 for "where". Searches cost the same in a dry run.

Usage:
    pip install requests psycopg2-binary python-slugify
    set -a; source keys.env; set +a
    python3 mizner_park_import.py where        # where Google puts Mizner Park vs. the box in plazas.py
    python3 mizner_park_import.py              # dry run: prints what it would add
    python3 mizner_park_import.py restaurant cafe   # only these search words
    # happy with the list? set DRY_RUN = False below and run it again
"""

import os, sys, time, requests, psycopg2
from slugify import slugify

from plazas import in_plaza, plaza

DATABASE_URL = os.environ.get("DATABASE_URL")
GOOGLE_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY")

# ── Try it first without writing anything ──────────────────────────────────
DRY_RUN = False      # set to False when the list looks good

PLAZA_SLUG = "mizner-park"
PLAZA = plaza(PLAZA_SLUG)
CITY, STATE = PLAZA["city"], PLAZA["state"]
BOX = PLAZA["box"]

# Every search stays inside the box; several words because one search returns 60 at most.
SEARCHES = [
    "restaurant", "cafe", "bakery", "ice cream", "bar", "wine bar",
    "store", "clothing store", "boutique", "jewelry store", "shoe store", "home goods store",
    "gift shop", "art gallery", "museum", "amphitheater", "movie theater",
    "salon", "spa", "nail salon", "barber", "fitness studio", "optician", "bank",
]

# Leave these out: the plaza's offices, homes and car parks aren't places visitors go.
SKIP_TYPES = {
    "parking", "parking_lot", "parking_garage", "atm", "apartment_building", "apartment_complex",
    "condominium_complex", "housing_complex", "corporate_office", "lawyer", "accounting",
    "insurance_agency", "real_estate_agency", "consultant", "general_contractor", "car_rental",
    "local_government_office", "post_office", "doctor", "dentist", "hospital", "physiotherapist",
    "bus_stop", "bus_station", "transit_station", "electric_vehicle_charging_station",
}
SKIP_NAMES = ["mizner park"]          # the plaza itself (its amphitheater has its own name)
MIN_RATING = 0                        # every store, any rating
MIN_REVIEWS = 0

PLACES = "https://places.googleapis.com/v1"
FIELDS = ",".join([
    "places.id", "places.displayName", "places.formattedAddress", "places.shortFormattedAddress",
    "places.location", "places.types", "places.primaryType", "places.primaryTypeDisplayName",
    "places.rating", "places.userRatingCount", "places.businessStatus", "places.nationalPhoneNumber",
    "places.websiteUri", "places.editorialSummary", "nextPageToken",
])


class GoogleError(Exception):
    pass


def _post(body, fields):
    r = requests.post(PLACES + "/places:searchText", json=body, timeout=15,
                      headers={"X-Goog-Api-Key": GOOGLE_API_KEY, "X-Goog-FieldMask": fields})
    data = r.json() if r.content else {}
    if r.status_code != 200:
        err = data.get("error", {}) if isinstance(data, dict) else {}
        raise GoogleError(f"{r.status_code} {err.get('status', '')}: {err.get('message', r.text[:300])}")
    return data


def search_box(term, page_token=None):
    """One page (up to 20) of Places API (New) text search, kept inside the plaza's box."""
    body = {
        "textQuery": term, "languageCode": "en", "regionCode": "US", "pageSize": 20,
        "locationRestriction": {"rectangle": {
            "low": {"latitude": BOX["south"], "longitude": BOX["west"]},
            "high": {"latitude": BOX["north"], "longitude": BOX["east"]},
        }},
    }
    if page_token:
        body["pageToken"] = page_token
    return _post(body, FIELDS)


def where():
    """Print where Google puts the plaza, next to the box in plazas.py."""
    data = _post({"textQuery": PLAZA["google_name"], "pageSize": 1},
                 "places.id,places.displayName,places.location,places.viewport,places.formattedAddress")
    found = (data.get("places") or [None])[0]
    if not found:
        print("Google didn't find", PLAZA["google_name"])
        return
    loc, vp = found.get("location") or {}, found.get("viewport") or {}
    print(f"Google: {(found.get('displayName') or {}).get('text')} — {found.get('formattedAddress')}")
    print(f"  centre   {loc.get('latitude')}, {loc.get('longitude')}")
    if vp:
        lo, hi = vp.get("low", {}), vp.get("high", {})
        print(f"  Google's box   south {lo.get('latitude'):.4f}  west {lo.get('longitude'):.4f}  "
              f"north {hi.get('latitude'):.4f}  east {hi.get('longitude'):.4f}")
    print(f"  plazas.py box  south {BOX['south']:.4f}  west {BOX['west']:.4f}  "
          f"north {BOX['north']:.4f}  east {BOX['east']:.4f}")
    if loc and not in_plaza(PLAZA, loc.get("latitude"), loc.get("longitude")):
        print("  ⚠ Google's centre is OUTSIDE the outline in plazas.py -- fix the outline before importing.")
    else:
        print("  ✓ the centre is inside the box. If Google's box is much bigger or smaller, adjust plazas.py.")


def category_of(g):
    """Google's own label, lower case: 'Italian restaurant', 'Clothing store' -> 'clothing shop'."""
    label = ((g.get("primaryTypeDisplayName") or {}).get("text") or "").strip()
    if not label:
        label = (g.get("primaryType") or "").replace("_", " ")
    label = label.lower()
    if label.endswith(" store"):
        label = label[:-6] + " shop"
    elif label == "store":
        label = "shop"
    return label or "shop"


def unique_slug(cur, name, address):
    street = slugify((address or "").split(",")[0])[:40]
    for candidate in (slugify(name), slugify(f"{name}-{CITY}"), slugify(f"{name}-{CITY}-{street}")):
        if not candidate:
            continue
        cur.execute("SELECT 1 FROM listings WHERE slug = %s", (candidate,))
        if not cur.fetchone():
            return candidate
    return None


def insert_listing(conn, cur, g, term):
    name = (g.get("displayName") or {}).get("text", "").strip()
    loc = g.get("location") or {}
    lat, lng = loc.get("latitude"), loc.get("longitude")
    types = set(g.get("types") or [])
    if not name or lat is None or lng is None:
        return False
    if not in_plaza(PLAZA, lat, lng):
        return False                                    # outside the plaza's boundary line (plazas.py)
    if any(name.lower() == s or name.lower().startswith(s + ",") for s in SKIP_NAMES) or "shopping_mall" in types:
        return False
    if types & SKIP_TYPES or ("finance" in types and "bank" not in types):
        print(f"  office/other, skipped: {name}  ({g.get('primaryType') or '-'})")
        return False
    if g.get("businessStatus") and g["businessStatus"] != "OPERATIONAL":
        print(f"  closed, skipped: {name}")
        return False
    rating, reviews = g.get("rating"), g.get("userRatingCount") or 0
    if MIN_RATING and (rating is None or rating < MIN_RATING):
        print(f"  rated {rating}, skipped: {name}")
        return False
    if reviews < MIN_REVIEWS:
        print(f"  only {reviews} reviews, skipped: {name}")
        return False

    category = category_of(g)
    place_id = g.get("id")
    cur.execute("SELECT category FROM listings WHERE place_id = %s", (place_id,))
    row = cur.fetchone()
    if row:
        print(f"  already in the directory ({row[0]}): {name}")
        return False

    stars = f"★{rating} ({reviews})" if rating else "no rating"
    if DRY_RUN:
        print(f"  would add: {name}  — {category}  {stars}  [{g.get('shortFormattedAddress', '')}]")
        return True

    address = g.get("formattedAddress", "")
    slug = unique_slug(cur, name, address)
    if not slug:
        print(f"  SKIP (no free slug): {name}")
        return False
    cur.execute("""
        INSERT INTO listings (
            name, slug, category, city, state, address,
            phone, website, description,
            photo_url, photo_urls_json, card_image_url,
            latitude, longitude, featured, status,
            place_id, google_rating, google_rating_count
        )
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (slug) DO NOTHING
    """, (
        name, slug, category, CITY, STATE, address,
        g.get("nationalPhoneNumber", ""), g.get("websiteUri", ""), (g.get("editorialSummary") or {}).get("text", ""),
        None, None, None,
        lat, lng, 0, "published",
        place_id, rating, reviews or None,
    ))
    conn.commit()
    print(f"  ✓ {name} — {category}")
    return True


def main():
    if not GOOGLE_API_KEY:
        print("ERROR: GOOGLE_MAPS_API_KEY not set")
        return
    args = [a.lower() for a in sys.argv[1:]]
    if args[:1] == ["where"]:
        try:
            where()
        except GoogleError as ge:
            print("GOOGLE ERROR:", ge)
        return
    if not DATABASE_URL:
        print("ERROR: DATABASE_URL not set")
        return
    wanted = [s for s in SEARCHES if s in args] if args else list(SEARCHES)
    if args and not wanted:
        print("Unknown search word. Choose from:", ", ".join(SEARCHES))
        return

    conn = psycopg2.connect(DATABASE_URL)
    cur = conn.cursor()
    seen, added = set(), 0
    print(("DRY RUN: nothing will be saved.\n" if DRY_RUN else "") +
          f"Searching inside {PLAZA['name']} ({CITY}) for: {', '.join(wanted)}\n")
    for term in wanted:
        print(f"\n── {term}")
        token = None
        for _ in range(3):
            try:
                data = search_box(term, token)
            except GoogleError as ge:
                print(f"  GOOGLE ERROR: {ge}")
                if "API key" in str(ge) or "PERMISSION_DENIED" in str(ge):
                    print("\nStopping: fix the key first (see the message above).")
                    cur.close(); conn.close()
                    return
                break
            for g in data.get("places", []):
                pid = g.get("id")
                if not pid or pid in seen:
                    continue
                seen.add(pid)
                try:
                    if insert_listing(conn, cur, g, term):
                        added += 1
                except Exception as e:  # noqa: BLE001
                    conn.rollback()
                    print(f"  ERROR inserting {(g.get('displayName') or {}).get('text', '?')}: {e}")
            token = data.get("nextPageToken")
            if not token:
                break
            time.sleep(1)
    cur.close()
    conn.close()
    print(f"\n✅ Done! {'Would add' if DRY_RUN else 'Added'} {added} places in {PLAZA['name']}.")
    print(f"   See them at /plaza/{PLAZA_SLUG}")


if __name__ == "__main__":
    main()
