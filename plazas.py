"""
Plaza maps: one shopping plaza on its own page, with a boundary line round it and every store
inside the line pinned.
---------------------------------------------------------------------------------------------
Each plaza is a name and an outline: the corners of the line drawn round the outside of the
plaza, as [longitude, latitude] pairs, going round in order (the last corner joins back to the
first). Only places inside the line show on the plaza's page (/plaza/<slug>, plaza_maps.py) and
on LocalLane's plaza map, and the importer (mizner_park_import.py) only adds places inside it.

To move a corner: right-click that spot in Google Maps -- the first line is "lat, lng" -- and
put it here the other way round, [lng, lat]. Add as many corners as the plaza's shape needs.
"""

PLAZAS = {
    "mizner-park": {
        "name": "Mizner Park",
        "city": "Boca Raton",
        "state": "FL",
        "tagline": "Shops, restaurants and the amphitheater along Plaza Real",
        # Round the two blocks of shops either side of Plaza Real and the park between them, then up
        # round the Boca Raton Museum of Art and the amphitheater at the north end. Traced from
        # OpenStreetMap's outline of Mizner Park, about 12 m out so shop entrances on the edge count.
        "outline": [
            [-80.08641, 26.35237],   # south-west corner (NE 2nd St side)
            [-80.08377, 26.35237],   # south-east corner
            [-80.08377, 26.35609],   # north-east corner of the east block
            [-80.08490, 26.35609],   # across to the amphitheater lawn
            [-80.08490, 26.35725],   # north-east of the amphitheater
            [-80.08641, 26.35725],   # north-west, past the museum
        ],
        "google_name": "Mizner Park, Boca Raton, FL",
    },
}


def plaza(slug):
    p = PLAZAS.get(slug)
    if p and "box" not in p:
        p["box"] = box_of(p["outline"])
    return p


def box_of(outline):
    """The smallest rectangle round the outline: south, west, north, east."""
    lngs = [pt[0] for pt in outline]
    lats = [pt[1] for pt in outline]
    return {"south": min(lats), "west": min(lngs), "north": max(lats), "east": max(lngs)}


def ring(outline):
    """The outline as a closed ring (first corner repeated at the end), for the maps."""
    pts = [[float(x), float(y)] for x, y in outline]
    return pts + [pts[0]] if pts and pts[0] != pts[-1] else pts


def in_box(box, lat, lng):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    return box["south"] <= lat <= box["north"] and box["west"] <= lng <= box["east"]


def in_outline(outline, lat, lng):
    """Is the point inside the line? (Ray casting: count the edges a line going east crosses.)"""
    try:
        y, x = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    inside = False
    pts = outline
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_plaza(p, lat, lng):
    return in_box(p["box"], lat, lng) and in_outline(p["outline"], lat, lng)
