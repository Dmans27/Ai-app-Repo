"""
Plaza maps: one shopping plaza on its own page, zoomed in, with every store pinned.
---------------------------------------------------------------------------------
Each plaza is just a name and a box on the map. The page (/plaza/<slug>, see plaza_maps.py)
shows every published directory listing inside the box, and the importer
(mizner_park_import.py) fills the box with the plaza's stores from Google.

To add another plaza: copy the Mizner Park entry, give it a new slug, and draw its box.
The box is south, west, north, east (latitudes and longitudes). Easiest way to get them:
right-click the plaza's south-west corner in Google Maps (the first line is "lat, lng"),
then its north-east corner.
"""

PLAZAS = {
    "mizner-park": {
        "name": "Mizner Park",
        "city": "Boca Raton",
        "state": "FL",
        "tagline": "Shops, restaurants and the amphitheater along Plaza Real",
        # The two blocks of Plaza Real between Federal Highway and Mizner Boulevard, from the
        # south end near E Palmetto Park Rd up to the amphitheater at the north end.
        # Check it with: python3 mizner_park_import.py where
        "box": {"south": 26.3500, "west": -80.0872, "north": 26.3582, "east": -80.0830},
        # Where Google should look the plaza up (the importer's "where" check)
        "google_name": "Mizner Park, Boca Raton, FL",
    },
}


def plaza(slug):
    return PLAZAS.get(slug)


def in_box(box, lat, lng):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    return box["south"] <= lat <= box["north"] and box["west"] <= lng <= box["east"]
