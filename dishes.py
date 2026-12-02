"""Dishes and cuisines the map search understands.

When a walker asks for a specific dish ("I want a doner"), the search should
only bring up places that serve it, not every restaurant nearby. This table
says which words mean each dish (accents and plurals don't matter: "Döner",
"doner" and "doners" are the same) and which Google place types fit it.

  words  words that mean this dish, in any spelling a sign might use
  types  Google types that always fit (a kebab_shop always does doner)
  maybe  Google types that fit only if the name says so too (a Turkish
         restaurant only counts for doner if it's called "... Kebab")
  query  what to ask Google for
  street a stand / walk-in kind of food: skip pricey sit-down places
  groups (optional) the map groups this lives in; default ["food"]. A drink like wine
         says ["wine", "bars"], so a wine walk doesn't fill up with any bar.

To add a dish, add a line. Google's type names:
https://developers.google.com/maps/documentation/places/web-service/place-types
"""
import re
import unicodedata

DISHES = {
    "doner": {"words": ["doner", "doener", "donner", "kebab", "kebap", "durum", "yufka"],
              "types": ["kebab_shop"], "maybe": ["turkish_restaurant", "middle_eastern_restaurant",
              "fast_food_restaurant", "meal_takeaway", "snack_bar", "restaurant", "food"],
              "query": "doner kebab", "street": True},
    "shawarma": {"words": ["shawarma", "shawerma", "shwarma", "schawarma"],
                 "types": ["shawarma_restaurant"], "maybe": ["middle_eastern_restaurant", "lebanese_restaurant",
                 "kebab_shop", "fast_food_restaurant", "meal_takeaway", "restaurant"],
                 "query": "shawarma", "street": True},
    "gyros": {"words": ["gyro", "gyros", "souvlaki"],
              "types": ["gyro_restaurant"], "maybe": ["greek_restaurant", "fast_food_restaurant", "meal_takeaway", "restaurant"],
              "query": "gyros", "street": True},
    "falafel": {"words": ["falafel", "felafel"],
                "types": ["falafel_restaurant"], "maybe": ["middle_eastern_restaurant", "israeli_restaurant",
                "lebanese_restaurant", "vegetarian_restaurant", "vegan_restaurant", "fast_food_restaurant", "restaurant"],
                "query": "falafel", "street": True},
    "hot dog": {"words": ["hot dog", "hotdog", "wurstel", "wurstelstand", "bratwurst", "currywurst", "kasekrainer", "sausage stand"],
                "types": ["hot_dog_stand", "hot_dog_restaurant"], "maybe": ["fast_food_restaurant", "snack_bar", "meal_takeaway", "restaurant"],
                "query": "hot dog sausage stand", "street": True},
    "pizza": {"words": ["pizza", "pizzeria", "pizzas"],
              "types": ["pizza_restaurant"], "maybe": ["italian_restaurant", "pizza_delivery", "fast_food_restaurant", "restaurant"],
              "query": "pizza", "street": False},
    "burger": {"words": ["burger", "hamburger", "cheeseburger"],
               "types": ["hamburger_restaurant"], "maybe": ["fast_food_restaurant", "american_restaurant", "diner", "restaurant"],
               "query": "burgers", "street": False},
    "ramen": {"words": ["ramen"],
              "types": ["ramen_restaurant"], "maybe": ["japanese_restaurant", "noodle_shop", "restaurant"],
              "query": "ramen", "street": False},
    "pho": {"words": ["pho"],
            "types": ["vietnamese_restaurant"], "maybe": ["noodle_shop", "restaurant"],
            "query": "pho vietnamese", "street": False},
    "noodles": {"words": ["noodle", "noodles", "udon", "soba", "lamian"],
                "types": ["noodle_shop", "chinese_noodle_restaurant", "ramen_restaurant"], "maybe": ["asian_restaurant", "chinese_restaurant", "japanese_restaurant", "restaurant"],
                "query": "noodles", "street": False},
    "dumplings": {"words": ["dumpling", "dim sum", "gyoza", "momo", "pierogi", "xiaolongbao"],
                  "types": ["dumpling_restaurant", "dim_sum_restaurant"], "maybe": ["chinese_restaurant", "asian_restaurant", "restaurant"],
                  "query": "dumplings", "street": False},
    "sushi": {"words": ["sushi"],
              "types": ["sushi_restaurant"], "maybe": ["japanese_restaurant", "restaurant"],
              "query": "sushi", "street": False},
    "tacos": {"words": ["taco", "taqueria"],
              "types": ["taco_restaurant"], "maybe": ["mexican_restaurant", "tex_mex_restaurant", "fast_food_restaurant", "restaurant"],
              "query": "tacos", "street": True},
    "burrito": {"words": ["burrito"],
                "types": ["burrito_restaurant"], "maybe": ["mexican_restaurant", "tex_mex_restaurant", "fast_food_restaurant", "restaurant"],
                "query": "burritos", "street": True},
    "schnitzel": {"words": ["schnitzel", "wiener schnitzel"],
                  "types": ["austrian_restaurant"], "maybe": ["german_restaurant", "european_restaurant", "restaurant"],
                  "query": "schnitzel", "street": False},
    "sandwich": {"words": ["sandwich", "panini", "banh mi", "hoagie"],
                 "types": ["sandwich_shop", "deli"], "maybe": ["cafe", "fast_food_restaurant", "restaurant"],
                 "query": "sandwiches", "street": True},
    "bagel": {"words": ["bagel"],
              "types": ["bagel_shop"], "maybe": ["bakery", "cafe", "deli", "breakfast_restaurant"],
              "query": "bagels", "street": True},
    "fish and chips": {"words": ["fish and chips", "fish n chips", "fish & chips", "chippy"],
                       "types": ["fish_and_chips_restaurant"], "maybe": ["seafood_restaurant", "british_restaurant", "fast_food_restaurant", "restaurant"],
                       "query": "fish and chips", "street": True},
    "ice cream": {"words": ["ice cream", "gelato", "gelateria", "eissalon", "frozen yogurt"],
                  "types": ["ice_cream_shop"], "maybe": ["dessert_shop", "dessert_restaurant", "cafe"],
                  "query": "ice cream gelato", "street": True},
    "donut": {"words": ["donut", "doughnut"],
              "types": ["donut_shop"], "maybe": ["bakery", "cafe", "dessert_shop"],
              "query": "donuts", "street": True},
    "bbq": {"words": ["bbq", "barbecue", "barbeque"],
            "types": ["barbecue_restaurant", "korean_barbecue_restaurant"], "maybe": ["american_restaurant", "restaurant"],
            "query": "barbecue", "street": False},
    "steak": {"words": ["steak", "steakhouse"],
              "types": ["steak_house"], "maybe": ["american_restaurant", "argentinian_restaurant", "restaurant"],
              "query": "steakhouse", "street": False},
    "tapas": {"words": ["tapas"],
              "types": ["tapas_restaurant"], "maybe": ["spanish_restaurant", "restaurant", "bar"],
              "query": "tapas", "street": False},
    "wine": {"words": ["wine", "wine bar", "vino", "vinothek", "vinotheque", "enoteca", "heuriger", "heurigen",
                      "buschenschank", "weinbar", "weinhaus", "weinstube", "weinschenke", "weingut", "winery",
                      "natural wine", "sommelier", "wine tasting"],
             "types": ["wine_bar", "winery"], "maybe": ["bar", "restaurant", "lounge_bar", "tapas_restaurant",
             "italian_restaurant", "french_restaurant", "austrian_restaurant", "cafe"],
             "query": "wine bar", "street": False, "groups": ["wine", "bars"]},
    "curry": {"words": ["curry", "biryani", "tikka", "masala"],
              "types": ["indian_restaurant", "north_indian_restaurant", "south_indian_restaurant", "pakistani_restaurant",
                        "bangladeshi_restaurant", "sri_lankan_restaurant", "japanese_curry_restaurant"], "maybe": ["thai_restaurant", "restaurant"],
              "query": "curry", "street": False},
}

# Cuisines: "Thai food", "somewhere Indian". The same idea, the Google type is <cuisine>_restaurant.
for _c, _words in {"thai": ["thai"], "indian": ["indian"], "chinese": ["chinese"], "japanese": ["japanese"],
                   "korean": ["korean"], "vietnamese": ["vietnamese"], "mexican": ["mexican"], "italian": ["italian", "trattoria", "osteria"],
                   "turkish": ["turkish"], "greek": ["greek"], "lebanese": ["lebanese"], "ethiopian": ["ethiopian"],
                   "peruvian": ["peruvian"], "spanish": ["spanish"], "georgian": ["georgian"], "austrian": ["austrian", "beisl", "wirtshaus"]}.items():
    DISHES.setdefault(_c, {"words": _words, "types": [_c + "_restaurant"], "maybe": ["restaurant"],
                           "query": _c + " restaurant", "street": False, "cuisine": True})

# Never a place to go for a dish, whatever its name says ("Kebab Market" the supermarket).
NOT_FOOD_TYPES = {"grocery_store", "supermarket", "convenience_store", "asian_grocery_store", "food_store", "market",
                  "lodging", "hotel", "hostel", "gas_station", "liquor_store", "butcher_shop", "wholesaler",
                  "catering_service", "food_delivery", "meal_delivery", "store", "shopping_mall"}
FOODISH = {"food", "restaurant", "meal_takeaway", "snack_bar", "food_court", "deli", "cafe", "bar", "pub", "bakery"}
PRICEY = {"PRICE_LEVEL_EXPENSIVE", "PRICE_LEVEL_VERY_EXPENSIVE"}


def fold(text):
    """Lower case without accents: 'Döner Würstelstand' -> 'doner wurstelstand'."""
    t = str(text or "").replace("ß", "ss").replace("ı", "i").replace("&", " and ")
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode("ascii").lower()


def _pattern(words):
    parts = []
    for w in sorted({fold(w) for w in words}, key=len, reverse=True):
        w = r"\s*".join(re.escape(x) for x in w.split())   # "hot dog" also matches "hotdog"
        parts.append(w + r"(?:s|es|n)?")                   # plurals: kebabs, tacos, wursteln
    return re.compile(r"\b(?:" + "|".join(parts) + r")\b")


_PATTERNS = {key: _pattern(d["words"] + [key]) for key, d in DISHES.items()}


def find_dish(text):
    """The dish (or cuisine) named in a search, or None: {'key', 'label', 'query', ...}.
    A dish beats a cuisine ('turkish doner' is doner); the first one named wins."""
    t = fold(text)
    best = None
    for key, pat in _PATTERNS.items():
        m = pat.search(t)
        if not m:
            continue
        rank = (1 if DISHES[key].get("cuisine") else 0, m.start())
        if best is None or rank < best[0]:
            best = (rank, key)
    if not best:
        return None
    key = best[1]
    return dict(DISHES[key], key=key, label=key, groups=DISHES[key].get("groups") or ["food"])


def mentions(dish, *texts):
    """True if any of these texts names the dish (any spelling, accents ignored)."""
    pat = _PATTERNS[dish["key"]]
    return any(pat.search(fold(t)) for t in texts if t)


def google_fits(dish, place):
    """Does a Google place (shaped by embed_maps._google_shape, with 'types') fit the dish?"""
    types = set(place.get("types") or [])
    if types & NOT_FOOD_TYPES and not types & set(dish["types"]):
        return False
    if dish.get("street"):
        if place.get("priceLevel") in PRICEY:
            return False        # a doner stand, not a fine-dining place
        if place.get("takeout") is False and place.get("dineIn") is not None:
            return False        # says it does no takeaway: not a walk-in
    if types & set(dish["types"]):
        return True
    if not mentions(dish, place.get("name"), place.get("category")):
        return False            # a Turkish restaurant isn't a doner place unless its name says kebab
    return (not types or bool(types & set(dish["maybe"]))
            or any(t.endswith("_restaurant") or t in FOODISH for t in types))
