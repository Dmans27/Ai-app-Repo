import os
import re
import json
import time
import random
import base64
import uuid
import traceback
import sqlite3
from datetime import datetime
from functools import wraps
from flask import redirect
from models import UserSavedList
import base64
from datetime import datetime, timezone, timedelta



import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import markdown

from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, abort, session, jsonify
from sqlalchemy.sql.functions import user
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

from openai import OpenAI
from openai import APIError, RateLimitError, APITimeoutError

import requests
from urllib.parse import urlparse

from concurrent.futures import ThreadPoolExecutor
from json_repair import repair_json


from flask import Flask
from models import db
from auth import auth
from flask_login import LoginManager


from flask import request, render_template, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, SavedList, SavedPlace, BusinessClaim, UserSavedList, Donation



import cloudinary
import cloudinary.uploader
import cloudinary.api
import os



AI_EXECUTOR = ThreadPoolExecutor(max_workers=2)
AI_JOBS = {}  # job_id -> dict(status, result, error, created_at)
# -----------------------
# App + config
# -----------------------



from sqlalchemy import create_engine, text as sql_text

app = Flask(__name__, static_folder='static', static_url_path='/static')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SQLITE_PATH = os.path.join(BASE_DIR, "cms.db")

database_url = os.environ.get("DATABASE_URL")

if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url or f"sqlite:///{SQLITE_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-change-me-please")

# ── Keep users signed in across app restarts (closing the phone app / browser
# shouldn't sign anyone out — only an explicit Log Out, or the cookie expiring
# after a full year, should). DATABASE_URL is only set on Render, so local dev
# (plain http://) still gets working cookies without the Secure flag. ──
IS_PRODUCTION = bool(database_url)
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(days=365)
app.config["SESSION_COOKIE_SECURE"] = IS_PRODUCTION
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["REMEMBER_COOKIE_DURATION"] = timedelta(days=365)
app.config["REMEMBER_COOKIE_SECURE"] = IS_PRODUCTION
app.config["REMEMBER_COOKIE_HTTPONLY"] = True

app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 280,
    "pool_size": 5,
    "max_overflow": 10
}



cloudinary.config(
    cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
    api_key=os.environ.get("CLOUDINARY_API_KEY"),
    api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
    secure=True
)

db.init_app(app)

engine = create_engine(
    app.config["SQLALCHEMY_DATABASE_URI"],
    pool_pre_ping=True,
    pool_recycle=280,
    pool_size=5,
    max_overflow=10,
    future=True
)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False


def create_core_tables():
    with engine.begin() as conn:

        # ---------------------------------------------------
        # Pages
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS pages (
                id SERIAL PRIMARY KEY,
                slug TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                template TEXT NOT NULL DEFAULT 'landing_default',
                status TEXT NOT NULL DEFAULT 'draft',
                tag_title TEXT,
                hero_title TEXT,
                card_image_url TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
            
        

        # ---------------------------------------------------
        # Sections
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS sections (
                id SERIAL PRIMARY KEY,
                page_id INTEGER NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
                sort_order INTEGER NOT NULL DEFAULT 0,
                section_type TEXT NOT NULL DEFAULT 'paragraph',
                heading TEXT,
                body TEXT,
                media_path TEXT,
                media_alt TEXT,
                media_caption TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        
        

        
        # ---------------------------------------------------
        # Social Section
        # ---------------------------------------------------
        
        
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS shared_lists (
            id SERIAL PRIMARY KEY,
            list_id INTEGER NOT NULL,
            sender_id INTEGER NOT NULL,
            recipient_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(list_id, sender_id, recipient_id)
            )
        """));

        # ---------------------------------------------------
        # Listings
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS listings (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                slug TEXT UNIQUE,
                category TEXT,
                city TEXT,
                state TEXT,
                address TEXT,
                phone TEXT,
                website TEXT,
                description TEXT,
                latitude DOUBLE PRECISION,
                longitude DOUBLE PRECISION,
                photo_url TEXT,
                photo_urls_json TEXT,
                card_image_url TEXT,
                featured INTEGER DEFAULT 0,
                status TEXT DEFAULT 'published',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Ads
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS ads (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                placement TEXT NOT NULL,
                image_url TEXT,
                headline TEXT,
                body TEXT,
                button_text TEXT,
                target_url TEXT,
                is_active INTEGER DEFAULT 1,
                sort_order INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Facts
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS facts (
                id SERIAL PRIMARY KEY,
                topic TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT,
                snippet TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Conversations
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS conversations (
                id SERIAL PRIMARY KEY,
                user_id INTEGER,
                session_id TEXT,
                state_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Conversation Messages
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS conversation_messages (
                id SERIAL PRIMARY KEY,
                conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Listing Comments
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS listing_comments (
                id SERIAL PRIMARY KEY,
                listing_id INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
                author_name TEXT NOT NULL,
                author_email TEXT,
                body TEXT NOT NULL,
                rating INTEGER NOT NULL DEFAULT 5,
                is_approved INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Directory Meta
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS directory_page_meta (
                id SERIAL PRIMARY KEY,
                page_id INTEGER UNIQUE NOT NULL REFERENCES pages(id) ON DELETE CASCADE,
                city TEXT NOT NULL,
                state TEXT NOT NULL,
                category TEXT NOT NULL,
                intro_text TEXT
            );
        """))

        # ---------------------------------------------------
        # Feed Posts
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS feed_posts (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NOT NULL,
                post_type TEXT NOT NULL DEFAULT 'text',
                title TEXT,
                body TEXT,
                image_url TEXT,
                listing_id INTEGER,
                saved_list_id INTEGER,
                city TEXT,
                is_public INTEGER NOT NULL DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))

        # ---------------------------------------------------
        # Feed Post Images (supports multiple photos per post;
        # feed_posts.image_url is kept for older posts / as the
        # "first photo" shorthand)
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS feed_post_images (
                id SERIAL PRIMARY KEY,
                post_id INTEGER NOT NULL REFERENCES feed_posts(id) ON DELETE CASCADE,
                image_url TEXT NOT NULL,
                position INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        conn.execute(sql_text("""
            CREATE INDEX IF NOT EXISTS idx_feed_post_images_post_id
            ON feed_post_images (post_id);
        """))

        # ---------------------------------------------------
        # Feed Likes
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS feed_post_likes (
                id SERIAL PRIMARY KEY,
                post_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(post_id, user_id)
            );
        """))
        
        
        
        # ---------------------------------------------------
        
        # Usernames
        
        # ---------------------------------------------------
        
        
        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS username VARCHAR(30) UNIQUE;
        """))
 
        # Backfill existing users who don't have a username yet
        # Uses the part before @ in their email as a base
        conn.execute(sql_text("""
            UPDATE "user"
            SET username = LOWER(REGEXP_REPLACE(
                SPLIT_PART(email, '@', 1) || '_' || CAST(id AS TEXT),
                '[^a-z0-9_]', '', 'g'
            ))
            WHERE username IS NULL;
        """))

        # ---------------------------------------------------
        # Feed Comments
        # ---------------------------------------------------
        conn.execute(sql_text("""
            CREATE TABLE IF NOT EXISTS feed_post_comments (
                id SERIAL PRIMARY KEY,
                post_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                body TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """))
        
        
        
        conn.execute(sql_text("""
            ALTER TABLE listings
            ADD COLUMN IF NOT EXISTS place_id TEXT;
        """))

        # Google's own star rating + review count for a listing, captured at
        # import time (or by a backfill pass) from the Places API. Kept
        # separate from listing_comments (our own users' reviews) so the two
        # never get mixed together in one average.
        conn.execute(sql_text("""
            ALTER TABLE listings
            ADD COLUMN IF NOT EXISTS google_rating DOUBLE PRECISION;
        """))

        conn.execute(sql_text("""
            ALTER TABLE listings
            ADD COLUMN IF NOT EXISTS google_rating_count INTEGER;
        """))

        # photo_url was originally VARCHAR(500); newer Google Places API photo
        # URLs are often longer than that and were failing to save with a
        # silent 500 error. Widen it to unbounded text.
        conn.execute(sql_text("""
            ALTER TABLE saved_place
            ALTER COLUMN photo_url TYPE TEXT;
        """))

        conn.execute(sql_text("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_listings_place_id
            ON listings(place_id)
            WHERE place_id IS NOT NULL;
        """))
        
        
        
        
        conn.execute(sql_text("""
    CREATE TABLE IF NOT EXISTS user_friends (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
        friend_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
        status TEXT DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, friend_id)
    );
"""))
        
        
        
        conn.execute(sql_text("""
        CREATE TABLE IF NOT EXISTS user_saved_lists (
            id SERIAL PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
            saved_list_id INTEGER NOT NULL REFERENCES saved_list(id) ON DELETE CASCADE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT uq_user_saved_list UNIQUE (user_id, saved_list_id)
        );
    """))

    # Added separately in its own try/except (same reasoning as the
    # has_seen_welcome column below): the big block above runs every
    # statement in one unguarded transaction, so isolating new columns here
    # means a failure adding this one can never crash the rest of boot.
    # Links a listing to the organization account that owns/manages it, so
    # an org's self-serve profile can be found in the same Discover feed as
    # every other listing.
    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE listings
                ADD COLUMN IF NOT EXISTS owner_user_id INTEGER;
            """))
    except Exception as e:
        print(f"[core tables] failed to add 'listings.owner_user_id': {e}", flush=True)

    # Optional fundraising goal an organization sets for itself (onboarding
    # form), in cents like Donation.amount_cents so the two are directly
    # comparable without a conversion step. NULL means no goal was set --
    # the Discover detail sheet just skips the progress bar in that case.
    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE listings
                ADD COLUMN IF NOT EXISTS fundraising_goal_cents INTEGER;
            """))
    except Exception as e:
        print(f"[core tables] failed to add 'listings.fundraising_goal_cents': {e}", flush=True)



def ensure_user_profile_columns():
    with engine.begin() as conn:

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS favorite_categories TEXT;
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS home_city VARCHAR(120);
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS budget_style VARCHAR(50);
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS intent_type VARCHAR(120);
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS causes TEXT;
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS age_range VARCHAR(20);
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS sex VARCHAR(30);
        """))

        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS onboarding_complete BOOLEAN DEFAULT FALSE;
        """))
        
        conn.execute(sql_text("""
            ALTER TABLE "user"
            ADD COLUMN IF NOT EXISTS profile_image_url TEXT;
        """))

    # Added separately in its own try/except: the block above runs every
    # statement under one transaction with no error handling, so a single
    # failing ALTER there crashes app startup entirely (this has bitten us
    # before). Keeping this new column isolated means it can never take the
    # rest of boot down with it.
    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE "user"
                ADD COLUMN IF NOT EXISTS has_seen_welcome BOOLEAN DEFAULT FALSE;
            """))
    except Exception as e:
        print(f"[user profile columns] failed to add 'has_seen_welcome': {e}", flush=True)

    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE "user"
                ADD COLUMN IF NOT EXISTS is_organization BOOLEAN DEFAULT FALSE;
            """))
    except Exception as e:
        print(f"[user profile columns] failed to add 'is_organization': {e}", flush=True)

    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE "user"
                ADD COLUMN IF NOT EXISTS org_mission TEXT;
            """))
    except Exception as e:
        print(f"[user profile columns] failed to add 'org_mission': {e}", flush=True)

    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE "user"
                ADD COLUMN IF NOT EXISTS stripe_account_id VARCHAR(255);
            """))
    except Exception as e:
        print(f"[user profile columns] failed to add 'stripe_account_id': {e}", flush=True)

    try:
        with engine.begin() as conn:
            conn.execute(sql_text("""
                ALTER TABLE "user"
                ADD COLUMN IF NOT EXISTS stripe_connected_at TIMESTAMP;
            """))
    except Exception as e:
        print(f"[user profile columns] failed to add 'stripe_connected_at': {e}", flush=True)

    print("user profile columns checked", flush=True)
    
    
    
    
    
def create_friendships_table():
    try:
        with engine.connect() as conn:
            conn.execute(sql_text("""
                CREATE TABLE IF NOT EXISTS friendships (
                    id            SERIAL PRIMARY KEY,
                    requester_id  INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                    addressee_id  INTEGER NOT NULL REFERENCES "user"(id) ON DELETE CASCADE,
                    status        VARCHAR(20) NOT NULL DEFAULT 'pending',
                    created_at    TIMESTAMP DEFAULT NOW(),
                    CONSTRAINT uq_friendship UNIQUE (requester_id, addressee_id)
                );
            """))
            conn.execute(sql_text("""
                CREATE INDEX IF NOT EXISTS idx_fr_req ON friendships(requester_id);
            """))
            conn.execute(sql_text("""
                CREATE INDEX IF NOT EXISTS idx_fr_add ON friendships(addressee_id);
            """))
            conn.commit()
    except Exception as e:
        print(f"[friendships table] {e}")
    
    



def init_db():
    with app.app_context():
        db.create_all()
        create_core_tables()
        create_friendships_table()   # ← add this line
        ensure_user_profile_columns()
        print("[SQLALCHEMY DB URL]", db.engine.url, flush=True)


def bootstrap_app():
    init_db()
    print("init_db() finished", flush=True)


bootstrap_app()











login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.init_app(app)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


app.register_blueprint(auth)

UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

load_dotenv()
load_dotenv(os.path.join(BASE_DIR, "keys.env"))

print("CWD:", os.getcwd())
print("SERPER_API_KEY exists:", bool(os.environ.get("SERPER_API_KEY")))
print("OPENAI_API_KEY exists:", bool(os.environ.get("OPENAI_API_KEY")))

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}

client = OpenAI(
    api_key=os.environ.get("OPENAI_API_KEY"),
    timeout=240,
    max_retries=0
)      
        
        
        
        
        
 


            
            
    
        
    
    


# -----------------------
# Helpers
# -----------------------






def geocode_location_name(location_name):
    if not GOOGLE_MAPS_API_KEY or not location_name:
        return None

    cleaned = location_name.strip()

    # remove business/category words so "bars in los angeles" doesn't geocode as a bar
    category_words = [
        "bars", "bar", "restaurants", "restaurant", "coffee", "coffee shops",
        "tacos", "pizza", "brunch", "dinner", "lunch", "breakfast",
        "near me", "nearby", "tonight", "best", "good"
    ]

    lowered = cleaned.lower()
    for word in category_words:
        lowered = lowered.replace(word, "")

    cleaned = lowered.strip(" ,")

    if not cleaned:
        return None

    try:
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {
            "address": cleaned,
            "key": GOOGLE_MAPS_API_KEY
        }

        res = requests.get(url, params=params, timeout=10).json()

        if res.get("status") != "OK" or not res.get("results"):
            return None

        result = res["results"][0]
        loc = result["geometry"]["location"]

        return {
            "city": result.get("formatted_address", cleaned),
            "lat": loc["lat"],
            "lng": loc["lng"]
        }

    except Exception as e:
        print("[GEOCODE_LOCATION_ERROR]", str(e), flush=True)
        return None








def safe_query_all(sql, params=None, fallback=None, label="SAFE_QUERY_ALL"):
    try:
        return query_all(sql, params)
    except sqlite3.OperationalError as e:
        print(f"[{label}]", str(e), flush=True)
        return [] if fallback is None else fallback
    except Exception as e:
        print(f"[{label}_UNEXPECTED]", str(e), flush=True)
        return [] if fallback is None else fallback


def safe_query_one(sql, params=None, fallback=None, label="SAFE_QUERY_ONE"):
    try:
        return query_one(sql, params)
    except sqlite3.OperationalError as e:
        print(f"[{label}]", str(e), flush=True)
        return fallback
    except Exception as e:
        print(f"[{label}_UNEXPECTED]", str(e), flush=True)
        return fallback




def is_broad_query(message: str) -> bool:
    text = (message or "").strip().lower()

    broad_phrases = [
        "food near me",
        "restaurants near me",
        "bars near me",
        "coffee near me",
        "find food",
        "find bars",
        "find coffee",
        "where should i go",
        "something to eat",
    ]
    return any(p in text for p in broad_phrases)


def detect_category_from_message(message: str):
    text = (message or "").strip().lower()

    category_keywords = {
        "coffee": ["coffee", "cafe", "espresso", "latte"],
        "bars": ["bar", "bars", "cocktail", "cocktails", "pub", "drinks"],
        "restaurants": ["restaurant", "restaurants", "food", "eat", "dinner", "lunch"],
        "burgers": ["burger", "burgers"],
        "pizza": ["pizza"],
        "sushi": ["sushi"],
        "mexican": ["mexican", "tacos", "taqueria"],
        "shopping": ["shopping", "shops", "boutiques", "stores"],
        "gym": ["gym", "fitness", "workout"],
    }

    for category, keywords in category_keywords.items():
        if any(word in text for word in keywords):
            return category
    return None


def maybe_reset_state_for_new_topic(state: dict, message: str) -> dict:
    state = dict(state or {})
    detected_category = detect_category_from_message(message)
    old_category = state.get("category")

    if detected_category and old_category and detected_category != old_category:
        return {
            "category": detected_category,
            "city": state.get("city"),
            "area": state.get("area"),
            "lat": state.get("lat"),
            "lng": state.get("lng"),
            "vibe": None,
            "purpose": None,
            "last_followup": None,
        }

    return state


def update_state_from_message(state: dict, message: str, lat=None, lng=None) -> dict:
    state = dict(state or {})
    text = (message or "").strip().lower()

    state.setdefault("category", None)
    state.setdefault("city", None)
    state.setdefault("area", None)
    state.setdefault("vibe", None)
    state.setdefault("purpose", None)
    state.setdefault("lat", None)
    state.setdefault("lng", None)
    state.setdefault("last_followup", None)

    if lat is not None:
        state["lat"] = lat
    if lng is not None:
        state["lng"] = lng

    detected_category = detect_category_from_message(message)
    if detected_category:
        state["category"] = detected_category

    city_override = extract_city(message)

    if city_override:
        state["city"] = city_override
        state["lat"] = None
        state["lng"] = None

    if "near path" in text:
        state["area"] = "near PATH"
    elif "uptown" in text:
        state["area"] = "uptown"
    elif "downtown" in text:
        state["area"] = "downtown"
    elif "waterfront" in text:
        state["area"] = "waterfront"

    if any(word in text for word in ["quiet", "quieter", "calm"]):
        state["vibe"] = "quiet"
    elif any(word in text for word in ["lively", "fun", "busy", "energetic"]):
        state["vibe"] = "lively"
    elif any(word in text for word in ["casual", "relaxed", "easygoing"]):
        state["vibe"] = "casual"
    elif any(word in text for word in ["romantic", "date night", "date-night"]):
        state["vibe"] = "date-night"

    if any(word in text for word in ["work", "study", "laptop-friendly"]):
        state["purpose"] = "work"
    elif any(word in text for word in ["quick", "fast", "grab and go", "grab-and-go"]):
        state["purpose"] = "quick"
    elif any(word in text for word in ["date", "date night", "date-night"]):
        state["purpose"] = "date"

    return state


def should_ask_followup(state):
    category = state.get("category")
    city = state.get("city")
    lat = state.get("lat")
    lng = state.get("lng")
    vibe = state.get("vibe")
    purpose = state.get("purpose")

    if not category:
        return True, "What kind of place are you looking for?", "category"

    if not city and not (lat and lng):
        return True, "What city or area are you in?", "location"

    if category == "coffee" and not vibe and not purpose:
        return True, "Do you want a cozy coffee shop, a quiet work spot, or something quick?", "coffee_vibe"

    if category in ["restaurants", "bars"] and not vibe and not purpose:
        return True, "What kind of vibe are you looking for — casual, lively, quick, or date-night?", "food_vibe"

    return False, None, None


def build_query_from_state(state: dict) -> str:
    parts = [
        state.get("vibe"),
        state.get("purpose"),
        state.get("category"),
        state.get("area"),
        state.get("city"),
    ]
    return " ".join([p for p in parts if p]).strip()


def resolve_search_location(state: dict, lat=None, lng=None):
    city = (state.get("city") or "").strip() or None
    user_lat = state.get("lat")
    user_lng = state.get("lng")
    location_source = "conversation"

    if city:
        city_lat, city_lng = geocode_city(city, None)
        if city_lat is not None and city_lng is not None:
            return city_lat, city_lng, "city"

    if user_lat is None or user_lng is None:
        try:
            if lat is not None and lng is not None:
                return float(lat), float(lng), "browser"
        except (TypeError, ValueError):
            pass

    return user_lat, user_lng, location_source


def bucket_results(internal_results, external_results, query, searched_city):
    internal_results = rows_to_dicts(internal_results)
    external_results = rows_to_dicts(external_results)

    for r in internal_results:
        r["source"] = "internal"

    for r in external_results:
        r["source"] = "external"

    featured_internal = [
        r for r in internal_results
        if int(r.get("featured", 0)) == 1
        and is_relevant_featured_result(
            r,
            query=query,
            searched_city=searched_city,
            max_featured_distance=10
        )
    ]

    regular_internal = [r for r in internal_results if r not in featured_internal]
    combined = featured_internal + regular_internal + external_results

    return featured_internal, regular_internal, external_results, combined


def build_recommendation_reply(state: dict, results: list) -> str:
    if not results:
        return (
            "I couldn't find any strong nearby matches yet. "
            "Try a different category or give me a more specific area."
        )

    category = state.get("category") or "places"
    vibe = state.get("vibe")
    purpose = state.get("purpose")
    city = state.get("city")

    lead = "Here are some good"
    if vibe:
        lead += f" {vibe}"
    if purpose:
        lead += f" {purpose}"
    lead += f" {category}"

    if city:
        lead += f" in {city}"

    top_names = [r.get("name") for r in results[:4] if r.get("name")]
    if top_names:
        return f"{lead.title()}. I’d start with {', '.join(top_names)}."
    return f"{lead.title()}."



import json
import uuid
from flask import session

from sqlalchemy import create_engine, text as sql_text
import os

DATABASE_URL = os.environ.get("DATABASE_URL")

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)

def get_or_create_session_id():
    if "chat_session_id" not in session:
        session["chat_session_id"] = str(uuid.uuid4())
    return session["chat_session_id"]

def load_or_create_conversation(user_id=None):
    session_id = get_or_create_session_id()

    if user_id:
        conversation = query_one(
            """
            SELECT *
            FROM conversations
            WHERE user_id = :user_id
            ORDER BY updated_at DESC, id DESC
            LIMIT 1
            """,
            {"user_id": user_id}
        )
    else:
        conversation = query_one(
            """
            SELECT *
            FROM conversations
            WHERE session_id = :session_id
            ORDER BY updated_at DESC, id DESC
            LIMIT 1
            """,
            {"session_id": session_id}
        )

    if conversation:
        return conversation

    with engine.begin() as conn:
        row = conn.execute(
            sql_text("""
                INSERT INTO conversations (
                    user_id,
                    session_id,
                    state_json
                )
                VALUES (
                    :user_id,
                    :session_id,
                    :state_json
                )
                RETURNING *
            """),
            {
                "user_id": user_id,
                "session_id": session_id,
                "state_json": json.dumps({})
            }
        ).first()

    return dict(row._mapping)

def save_message(conversation_id, role, content):
    execute(
        """
        INSERT INTO conversation_messages (
            conversation_id,
            role,
            content
        )
        VALUES (
            :conversation_id,
            :role,
            :content
        )
        """,
        {
            "conversation_id": conversation_id,
            "role": role,
            "content": content
        }
    )

    execute(
        """
        UPDATE conversations
        SET updated_at = CURRENT_TIMESTAMP
        WHERE id = :conversation_id
        """,
        {
            "conversation_id": conversation_id
        }
    )

def load_messages(conversation_id, limit=12):
    """Most recent `limit` messages, oldest-first (so they read naturally
    when joined into a prompt) — used to give the AI chat planner real
    conversation context instead of re-deriving intent from scratch."""
    rows = query_all(
        """
        SELECT role, content
        FROM conversation_messages
        WHERE conversation_id = :conversation_id
        ORDER BY id DESC
        LIMIT :limit
        """,
        {
            "conversation_id": conversation_id,
            "limit": limit
        }
    )
    rows = rows_to_dicts(rows)
    rows.reverse()
    return rows

def load_state(conversation):
    raw = conversation.get("state_json") or "{}"
    try:
        return json.loads(raw)
    except Exception:
        return {}

def save_state(conversation_id, state):
    execute(
        """
        UPDATE conversations
        SET state_json = :state_json,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = :conversation_id
        """,
        {
            "state_json": json.dumps(state),
            "conversation_id": conversation_id
        }
    )




KNOWN_CITY_COORDS = {
    "nashville": (36.1627, -86.7816),
    "miami": (25.7617, -80.1918),
    "austin": (30.2672, -97.7431),
    "chicago": (41.8781, -87.6298),
    "naperville": (41.7508, -88.1535),
    "new york": (40.7128, -74.0060),
    "denver": (39.7392, -104.9903)
}




def update_state_from_message(state, message, lat=None, lng=None):
    text = (message or "").strip().lower()

    state.setdefault("category", None)
    state.setdefault("city", None)
    state.setdefault("area", None)
    state.setdefault("vibe", None)
    state.setdefault("purpose", None)
    state.setdefault("lat", lat)
    state.setdefault("lng", lng)

    if lat is not None:
        state["lat"] = lat
    if lng is not None:
        state["lng"] = lng

    category_keywords = {
        "coffee": ["coffee", "cafe", "espresso", "latte"],
        "burgers": ["burger", "burgers"],
        "pizza": ["pizza"],
        "bars": ["bar", "bars", "cocktails", "drinks", "pub"],
        "restaurants": ["restaurant", "restaurants", "food", "eat", "dinner", "lunch"],
        "sushi": ["sushi"],
        "mexican": ["mexican", "tacos", "taqueria"],
    }
    
    
    
    location_override = detect_location_from_query(message)

    if location_override:
        state["city"] = location_override["city"]
        state["lat"] = location_override["lat"]
        state["lng"] = location_override["lng"]

    for category, keywords in category_keywords.items():
        if any(k in text for k in keywords):
            state["category"] = category
            break

    city_override = extract_city(message)

    if city_override:
        state["city"] = city_override
        state["lat"] = None
        state["lng"] = None

    if "near path" in text:
        state["area"] = "near PATH"
    elif "uptown" in text:
        state["area"] = "uptown"
    elif "downtown" in text:
        state["area"] = "downtown"
    elif "waterfront" in text:
        state["area"] = "waterfront"

    # --- vibe handling ---
    if any(word in text for word in ["quiet", "quieter", "calm"]):
        state["vibe"] = "quiet"
    elif any(word in text for word in ["lively", "fun", "busy", "energetic"]):
        state["vibe"] = "lively"
    elif any(word in text for word in ["casual", "relaxed", "easygoing"]):
        state["vibe"] = "casual"
    elif any(word in text for word in ["romantic", "date night", "date-night", "date"]):
        state["vibe"] = "date-night"

    # --- purpose handling ---
    if any(word in text for word in ["work", "study", "laptop-friendly"]):
        state["purpose"] = "work"
    elif any(word in text for word in ["quick", "fast", "grab and go", "grab-and-go"]):
        state["purpose"] = "quick"
    elif any(word in text for word in ["date", "date night", "date-night"]):
        state["purpose"] = "date"

    return state









def run_conversational_search(state):
    category = state.get("category")
    city = state.get("city")
    lat = state.get("lat")
    lng = state.get("lng")
    vibe = state.get("vibe")
    purpose = state.get("purpose")
    area = state.get("area")

    query_parts = []
    if category:
        query_parts.append(category)
    if vibe:
        query_parts.append(vibe)
    if purpose:
        query_parts.append(purpose)
    if area:
        query_parts.append(area)
    if city:
        query_parts.append(city)

    query_text = " ".join(query_parts).strip()

    # Search internal listings first
    internal_results = search_internal_listings(
        q=query_text,
        lat=lat,
        lng=lng,
        limit=10
    )

    # Then search Google Places
    external_results = google_places_text_search(
        query=query_text,
        lat=lat,
        lng=lng,
        limit=10
    ) if query_text else []

    # Combine results
    results = internal_results + external_results

    return results




def build_recommendation_reply(state, results):
    category = state.get("category") or "places"
    vibe = state.get("vibe")
    purpose = state.get("purpose")
    city = state.get("city")

    intro_parts = ["Here are some good"]
    if vibe:
        intro_parts.append(vibe)
    if purpose:
        intro_parts.append(purpose)
    intro_parts.append(category)

    if city:
        intro_parts.append(f"in {city}")

    intro = " ".join(intro_parts).replace("  ", " ").strip()

    top_names = [r.get("name") for r in results[:4] if r.get("name")]
    if top_names:
        return f"{intro.title()}. I’d start with {', '.join(top_names)}."
    return f"{intro.title()}. I found a few options worth checking out."




def build_google_photo_url(photo_name, max_width=1200):
    if not photo_name:
        return None

    return (
        f"https://places.googleapis.com/v1/{photo_name}/media"
        f"?maxWidthPx={max_width}&key={GOOGLE_MAPS_API_KEY}"
    )
    
    

def attach_google_photo_gallery(place):
    photos = place.get("photos") or []
    gallery = []

    for photo in photos[:5]:
        photo_name = photo.get("name")
        if not photo_name:
            continue

        url = build_google_photo_url(photo_name, max_width=1200)
        if not url:
            continue

        gallery.append({
            "url": url,
            "attributions": photo.get("authorAttributions", [])
        })

    place["photo_gallery"] = gallery
    return place




def build_google_photo_url(photo_name, max_width=800):
    if not photo_name:
        return None
    return (
        f"https://places.googleapis.com/v1/{photo_name}/media"
        f"?key={GOOGLE_MAPS_API_KEY}&maxWidthPx={max_width}"
    )
    
    
    



def geocode_city(city: str, state: str = None):
    if city:
        fallback = KNOWN_CITY_COORDS.get(city.strip().lower())
        if fallback:
            return fallback

    if not GOOGLE_MAPS_API_KEY or not city:
        return None, None

    query = city.strip()
    if state:
        query = f"{city}, {state}"

    url = "https://maps.googleapis.com/maps/api/geocode/json"
    params = {
        "address": query,
        "key": GOOGLE_MAPS_API_KEY
    }

    try:
        r = requests.get(url, params=params, timeout=20)
        r.raise_for_status()
        data = r.json()

        print("[GEOCODE_CITY_QUERY]", query, flush=True)
        print("[GEOCODE_CITY_RESPONSE]", data, flush=True)

        status = data.get("status")
        if status != "OK":
            return None, None

        results = data.get("results", []) or []
        if not results:
            return None, None

        location = results[0].get("geometry", {}).get("location", {})
        return location.get("lat"), location.get("lng")

    except Exception as e:
        print("[GEOCODE_CITY_ERROR]", str(e), flush=True)
        return None, None






def rows_to_dicts(rows):
    output = []

    for row in rows or []:
        if isinstance(row, dict):
            output.append(row)
        else:
            output.append(dict(row))

    return output




def build_map_results(internal_results, external_results):
    map_results = []

    for l in internal_results:
        if l.get("latitude") is not None and l.get("longitude") is not None:
            map_results.append({
                "name": l.get("name"),
                "lat": l.get("latitude"),
                "lng": l.get("longitude"),
                "category": l.get("category"),
                "slug": l.get("slug"),
                "source": "internal",
                "website": l.get("website"),
            })

    for l in external_results:
        if l.get("latitude") is not None and l.get("longitude") is not None:
            map_results.append({
                "name": l.get("name"),
                "lat": l.get("latitude"),
                "lng": l.get("longitude"),
                "category": l.get("category"),
                "slug": None,
                "source": "google",
                "website": l.get("website"),
            })

    return map_results



def summarize_ai_results(user_message, internal_results, external_results):
    combined = internal_results[:3] + external_results[:3]

    if not combined:
        return "I couldn’t find a strong match for that search yet. Try a broader phrase like coffee, dentist, or gym."

    names = [r.get("name") for r in combined if r.get("name")]
    top_names = ", ".join(names[:3])

    return f'I found a few strong options for "{user_message}". A good place to start is {top_names}.'


def get_active_ads(placement: str, limit: int = 10):
    return query_all(
        """
        SELECT *
        FROM ads
        WHERE is_active = 1
          AND placement = :placement
        ORDER BY sort_order ASC, id DESC
        LIMIT :limit
        """,
        {
            "placement": placement,
            "limit": limit
        }
    )


def map_context(map_lat, map_lng, map_results):
    return {
        "center": {
            "lat": map_lat,
            "lng": map_lng
        },
        "results": map_results or []
    }
    
    
 


def category_icon(category: str) -> str:
    if not category:
        return "📍"

    category = category.lower().strip()

    # Organization "cause" categories (set during org onboarding, e.g.
    # "Environment & Conservation") don't match the Google-Places-style
    # snake_case keys below -- check these substrings first so every org
    # listing gets a real icon instead of falling through to the default
    # pin. Mirrors orgCauseEmoji() in discover.html's client-side JS.
    cause_icons = (
        ("animal", "🐾"),
        ("education", "🎓"),
        ("environment", "🌍"),
        ("conservation", "🌍"),
        ("mental health", "🧠"),
        ("health", "🏥"),
        ("medical", "🏥"),
        ("hunger", "🥫"),
        ("food security", "🥫"),
        ("homeless", "🏠"),
        ("housing", "🏠"),
        ("human rights", "⚖️"),
        ("justice", "⚖️"),
        ("disaster", "🆘"),
        ("children", "🧒"),
        ("youth", "🧒"),
    )
    for needle, icon in cause_icons:
        if needle in category:
            return icon

    icons = {
        "coffee_shop": "☕",
        "coffee": "☕",
        "restaurant": "🍔",
        "bar": "🍸",
        "bar_and_grill": "🍸",
        "gym": "💪",
        "dentist": "🦷",
        "doctor": "🩺",
        "pharmacy": "💊",
        "plumber": "🔧",
        "electrician": "⚡",
        "hair_salon": "💇",
        "beauty_salon": "💅",
        "spa": "🧖",
        "bakery": "🥐",
        "cafe": "☕",
        "hotel": "🏨",
        "real_estate_agency": "🏠",
        "car_repair": "🚗",
        "school": "🏫",
        "charity": "❤️",
        "nonprofit": "❤️",
    }

    return icons.get(category, "📍")

   
app.jinja_env.globals.update(category_icon=category_icon)
app.jinja_env.globals.update(
    category_icon=category_icon,
    map_context=map_context
)


def categories_match(query: str, category: str) -> bool:
    q = (query or "").lower()
    c = (category or "").lower()

    category_map = {
        "coffee": ["coffee", "coffee shop", "cafe", "cafes"],
        "coffee shop": ["coffee", "coffee shop", "cafe", "cafes"],
        "restaurant": ["restaurant", "restaurants", "pizza", "burger", "food"],
        "barber": ["barber", "barbershop", "hair salon"],
        "gym": ["gym", "fitness", "workout"],
        "charity": ["charity", "charities", "nonprofit", "non-profit", "donate", "donation"],
        "nonprofit": ["charity", "charities", "nonprofit", "non-profit", "donate", "donation"],
    }

    for canonical, keywords in category_map.items():
        if q == canonical or q in keywords:
            return c in keywords or c == canonical

    return q in c





def google_place_photo_uri(photo_name: str, max_width: int = 600):
    """
    Convert a Google Places photo resource name into a displayable photo URL.
    Example photo_name:
    places/ChIJ.../photos/AeeoHc...
    """
    if not GOOGLE_MAPS_API_KEY or not photo_name:
        return None

    url = f"https://places.googleapis.com/v1/{photo_name}/media"

    headers = {
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY
    }

    params = {
        "maxWidthPx": max_width,
        "skipHttpRedirect": "true"
    }

    try:
        r = requests.get(url, headers=headers, params=params, timeout=20)

        if not r.ok:
            print("[GOOGLE_PHOTO_STATUS]", r.status_code, flush=True)
            print("[GOOGLE_PHOTO_BODY]", r.text, flush=True)
            r.raise_for_status()

        data = r.json()
        return data.get("photoUri")

    except Exception as e:
        print("[GOOGLE_PHOTO_ERROR]", str(e), flush=True)
        return None



def google_place_photo_uri(photo_name: str, max_width: int = 600):
    """
    photo_name looks like:
    places/PLACE_ID/photos/PHOTO_REFERENCE
    """
    if not GOOGLE_MAPS_API_KEY or not photo_name:
        return None

    url = f"https://places.googleapis.com/v1/{photo_name}/media"

    headers = {
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY
    }

    params = {
        "maxWidthPx": max_width,
        "skipHttpRedirect": "true"
    }

    try:
        r = requests.get(url, headers=headers, params=params, timeout=20)

        if not r.ok:
            print("[GOOGLE_PHOTO_STATUS]", r.status_code, flush=True)
            print("[GOOGLE_PHOTO_BODY]", r.text, flush=True)
            r.raise_for_status()

        data = r.json()
        return data.get("photoUri")

    except Exception as e:
        print("[GOOGLE_PHOTO_ERROR]", str(e), flush=True)
        return None






def seed_directory_pages():
    cities = [
        ("Naperville", "IL"),
        ("Wellington", "FL"),
        ("West Palm Beach", "FL"),
        ("Aurora", "IL"),
        ("Plainfield", "IL"),
        ("Boca Raton", "FL"),
        ("Joliet", "IL"),
        ("Orlando", "FL"),
        ("Tampa", "FL"),
        ("Miami", "FL"),
        ("Chicago", "IL"),
        ("Downers Grove", "IL"),
        ("Elmhurst", "IL"),
        ("St. Charles", "IL"),
        ("Bolingbrook", "IL"),
        ("Lisle", "IL"),
        ("Palm Beach Gardens", "FL"),
        ("Lake Worth", "FL"),
        ("Delray Beach", "FL"),
        ("Fort Lauderdale", "FL"),
    ]

    categories = [
        ("restaurant", "Restaurants"),
        ("coffee", "Coffee Shops"),
        ("dentist", "Dentists"),
        ("gym", "Gyms"),
        ("plumber", "Plumbers"),
    ]

    with get_conn() as conn:
        for city, state in cities:
            for category_slug, category_label in categories:
                slug = slugify(f"{category_label} in {city} {state}")
                title = f"Best {category_label} in {city}, {state}"
                description = f"Find the best {category_label.lower()} in {city}, {state}. Browse local listings and discover nearby businesses."
                hero_title = f"Best {category_label} in {city}, {state}"
                tag_title = f"{city}, {state}"

                execute(
    """
    INSERT INTO pages (
        slug,
        title,
        description,
        template,
        status,
        tag_title,
        hero_title,
        created_at,
        updated_at
    )
    VALUES (
        :slug,
        :title,
        :description,
        'landing_default',
        'published',
        :tag_title,
        :hero_title,
        CURRENT_TIMESTAMP,
        CURRENT_TIMESTAMP
    )
    ON CONFLICT (slug) DO NOTHING
    """,
    {
        "slug": slug,
        "title": title,
        "description": description,
        "tag_title": tag_title,
        "hero_title": hero_title
    }
)

                page = conn.execute("SELECT id FROM pages WHERE slug = ?", (slug,)).fetchone()
                if not page:
                    continue

                intro_text = f"Explore top {category_label.lower()} in {city}, {state}. Compare local options and find a business near you."

                conn.execute("""
                    INSERT OR IGNORE INTO directory_page_meta
                    (page_id, city, state, category, intro_text)
                    VALUES (?, ?, ?, ?, ?)
                """, (page["id"], city, state, category_slug, intro_text))

        conn.commit()







def merge_search_results(internal_results, google_results, max_internal=10, max_google=10):
    return {
        "internal": internal_results[:max_internal],
        "external": google_results[:max_google],
    }



def response_text(resp) -> str:
    if resp is None:
        return ""

    t = getattr(resp, "output_text", None)
    if isinstance(t, str) and t.strip():
        return t.strip()

    out = getattr(resp, "output", None) or []
    chunks = []

    for item in out:
        content = item.get("content") if isinstance(item, dict) else getattr(item, "content", None)
        content = content or []

        for part in content:
            ptype = part.get("type") if isinstance(part, dict) else getattr(part, "type", None)
            ptext = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)

            # Handle nested text shapes like {"text": {"value": "..."}} if they occur
            if isinstance(ptext, dict):
                ptext = ptext.get("value") or ptext.get("text") or ""

            if ptype in ("output_text", "text") and isinstance(ptext, str):
                chunks.append(ptext)

    return "".join(chunks).strip()



def generate_ai_payload_and_save(page_id: int, topic: str, audience: str, tone: str) -> dict:
    start = time.time()

    facts = retrieve_facts(topic)
    sources_block = "\n".join(
        f"[source:{f['id']}] {f['title']} ({f.get('url','')})\n"
        f"{(f['snippet'][:280] + '…') if len(f['snippet']) > 280 else f['snippet']}"
        for f in facts
    ) or "NO_SOURCES_AVAILABLE"

    prompt = f"""
Topic: {topic}
Audience: {audience}
Tone: {tone}

SOURCES (use these only for factual claims):
{sources_block}

Return JSON ONLY matching the provided schema.
No markdown. No extra text.
""".strip()

    MAX_SECTION_IMAGES = 0
    HERO_IMAGE_SIZE = "1024x1024"
    SECTION_IMAGE_SIZE = "512x512"

    last_err = None
    resp = None
    raw = ""
    data = None

    # ----------------------------
    # 1) Generate + parse BLOG PLAN (plan only)
    # ----------------------------
    plan = None
    last_err = None
    raw = ""

    max_out = 3000  # will bump if we hit max_output_tokens

    for i in range(3):
        try:
            resp = client.responses.create(
                model="gpt-5-mini",
                input=[
                    {
                        "role": "system",
                        "content": (
                            "You are an expert SEO content strategist.\n"
                            "Return VALID JSON only matching the provided schema.\n"
                            "No markdown. No explanations.\n"
                            "Do not invent facts.\n"
                            "Use SOURCES only for factual claims.\n"
                            "If SOURCES are insufficient, still return valid JSON and note the claim cannot be verified.\n"
                            "For every outline item, ALWAYS include subheadings (use [] if none).\n"
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                max_output_tokens=max_out,
                reasoning={"effort": "low"},
                text={"format": BLOG_PLAN_FORMAT},
                store=False,
            )

            status = getattr(resp, "status", None)
            incomplete = getattr(resp, "incomplete_details", None)
            reason = getattr(incomplete, "reason", None) if incomplete else None

            if status == "incomplete" and reason == "max_output_tokens":
                last_err = f"Response incomplete due to max_output_tokens (max_out={max_out})"
                max_out = min(max_out + 1500, 8000)  # bump for next attempt
                _retry_sleep(i)
                continue

            raw = response_text(resp)
            if not raw:
                last_err = "Empty model output"
                print("[AI_EMPTY_OUTPUT] resp.output=", getattr(resp, "output", None), flush=True)
                print("[AI_EMPTY_OUTPUT] resp=", resp, flush=True)
                _retry_sleep(i)
                continue

            try:
                plan = safe_json_loads(raw)
                break
            except Exception as e:
                last_err = f"Plan JSON parse failed: {e}"
                if looks_truncated_json(raw):
                    _retry_sleep(i)
                    continue
                break

        except (RateLimitError, APITimeoutError, APIError) as e:
            last_err = str(e)
            _retry_sleep(i)

    if plan is None:
        raise RuntimeError(
            f"Model did not return valid JSON. detail={last_err} raw_head={raw[:200]!r}"
        )
    
    
    
    # ----------------------------
    # 2) Generate sections from plan (section-by-section)
    # ----------------------------
    sections_out = []

    for idx, item in enumerate(plan.get("outline", []), start=1):
        heading = (item.get("heading") or "").strip()
        goal = (item.get("goal") or "").strip()
        subheads = item.get("subheadings") or []
        subheads_txt = "\n".join(f"- {h}" for h in subheads) if subheads else "None"

        section_prompt = f"""
Write ONE blog section in JSON.

Topic: {topic}
Audience: {audience}
Tone: {tone}

SOURCES (use these only for factual claims):
{sources_block}

Section heading: {heading}
Goal: {goal}
Subheadings:
{subheads_txt}

Rules:
- Output VALID JSON only matching the schema.
- Body should be 300–400 words.
- Use Markdown in the body.
- Use bullet lists where helpful.
- Do not repeat content from other sections.
- If sources are insufficient, still write valid JSON and state that a claim cannot be verified.
""".strip()

        sec_data = None
        sec_raw = ""
        sec_err = None

        for attempt in range(3):
            try:
                sec_resp = client.responses.create(
                    model="gpt-5-mini",
                    input=[
                        {"role": "system", "content": "You write a single blog section as strict JSON."},
                        {"role": "user", "content": section_prompt},
                    ],
                    max_output_tokens=2000,
                    text={"format": BLOG_SECTION_FORMAT},
                    store=False,
                )

                sec_raw = response_text(sec_resp)
                if not sec_raw:
                    sec_err = "Empty model output"
                    _retry_sleep(attempt)
                    continue

                sec_data = safe_json_loads(sec_raw)
                sec_data["body"] = normalize_bullets(sec_data.get("body", ""))

                sections_out.append(sec_data)
                break

            except Exception as e:
                sec_err = e
                _retry_sleep(attempt)

        if sec_data is None:
            raise RuntimeError(
                "Section generation failed. "
                f"detail={sec_err} "
                f"raw_head={sec_raw[:300]!r} "
                f"raw_tail={sec_raw[-300:]!r} "
                f"failed_section_heading={heading!r}"
            )

    # Add FAQ as a final section
    faq_items = plan.get("faq") or []
    if faq_items:
        faq_md = "\n".join([
            f"**{q.get('question','').strip()}**\n\n{q.get('answer','').strip()}\n"
            for q in faq_items
        ])

        sections_out.append({
            "section_type": "heading_paragraph",
            "heading": "FAQ",
            "body": normalize_bullets(faq_md.strip())
        })

    data = {
        "title": plan["title"],
        "description": plan["meta_description"],
        "tag_title": plan["title"],
        "hero_title": plan["hero_title"],
        "sections": sections_out,
    }

    # 2) Moderation
    mod = client.moderations.create(
        model="omni-moderation-latest",
        input=(
            (data.get("title") or "") + "\n" +
            (data.get("description") or "") + "\n" +
            "\n".join((s.get("body") or "") for s in data.get("sections", []))
        )
    )
    if mod.results[0].flagged:
        raise RuntimeError("AI output flagged by moderation.")

    # 3) Hero image
    hero_img = client.images.generate(
        model="gpt-image-1",
        prompt=(
            f"Hero image for a website landing page about: {data['title']}.\n"
            f"Audience: {audience}\n"
            f"Tone: {tone}\n"
            "Style: clean, modern, professional, high quality.\n"
            "No text on the image."
        ),
        size=HERO_IMAGE_SIZE,
    )
    hero_url = save_b64_png_to_uploads(hero_img.data[0].b64_json, prefix="hero")
    
    

    # 4) Save to DB (your existing logic)
    sections_in = data.get("sections", []) or []
    with get_conn() as conn:
        conn.execute("""
    UPDATE pages
    SET slug=?, title=?, description=?, tag_title=?, hero_title=?, updated_at=?
    WHERE id=?
""", (
    plan["slug"],              # <- add this
    data["title"],
    data["description"],
    data.get("tag_title", ""),
    data.get("hero_title", ""),
    datetime.utcnow().isoformat(),
    page_id,
))

        conn.execute("DELETE FROM sections WHERE page_id=?", (page_id,))
        sort_order = 0

        # hero image section
        conn.execute("""
            INSERT INTO sections (
                page_id, sort_order, section_type, heading, body,
                media_path, media_alt, media_caption, updated_at
            ) VALUES (?, ?, 'image', ?, ?, ?, ?, ?, ?)
        """, (
            page_id, sort_order,
            "", "",
            hero_url, data["title"], "AI generated hero image",
            datetime.utcnow().isoformat()
        ))
        sort_order += 1

        for s in sections_in:
            conn.execute("""
                INSERT INTO sections (page_id, sort_order, section_type, heading, body, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                page_id, sort_order,
                (s.get("section_type") or "paragraph"),
                (s.get("heading") or ""),
                normalize_bullets(s.get("body", "")),
                datetime.utcnow().isoformat()
            ))
            sort_order += 1

        conn.commit()

    return {
        "ok": True,
        "page_id": page_id,
        "seconds": round(time.time() - start, 1),
        "hero_image_url": hero_url,
    }
    
    
    



def _run_ai_job(job_id: str, page_id: int, topic: str, audience: str, tone: str):
    AI_JOBS[job_id]["status"] = "running"
    try:
        # Call your existing logic here.
        # Easiest approach: move your existing admin_ai_generate body
        # (the heavy part) into a function that RETURNS the JSON payload.
        result_payload = generate_ai_payload_and_save(page_id, topic, audience, tone)

        AI_JOBS[job_id]["status"] = "done"
        AI_JOBS[job_id]["result"] = result_payload
    except Exception as e:
        AI_JOBS[job_id]["status"] = "error"
        AI_JOBS[job_id]["error"] = str(e)
        AI_JOBS[job_id]["traceback"] = traceback.format_exc()

        # Print to terminal reliably
        print("[AI_JOB_ERROR]", str(e), flush=True)
        print(AI_JOBS[job_id]["traceback"], flush=True)




def response_text(resp) -> str:
    """
    Extract text from an OpenAI Responses API response across SDK shapes.
    """
    if resp is None:
        return ""

    t = getattr(resp, "output_text", None)
    if isinstance(t, str) and t.strip():
        return t.strip()

    out = getattr(resp, "output", None) or []
    chunks = []

    for item in out:
        content = item.get("content") if isinstance(item, dict) else getattr(item, "content", None)
        content = content or []

        for part in content:
            ptype = part.get("type") if isinstance(part, dict) else getattr(part, "type", None)
            ptext = part.get("text") if isinstance(part, dict) else getattr(part, "text", None)

            if ptype in ("output_text", "text") and isinstance(ptext, str):
                chunks.append(ptext)

    return "".join(chunks).strip()


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS





def slugify(s: str) -> str:
    s = (s or "").strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s


def normalize_params(params):
    if params is None:
        return {}

    if isinstance(params, dict):
        return params

    raise ValueError(
        "Tuple/list SQL params are no longer supported. "
        "Use named params like :id with {'id': value}."
    )


def query_all(sql, params=None):
    params = normalize_params(params)

    with engine.connect() as conn:
        result = conn.execute(sql_text(sql), params)
        return [dict(row._mapping) for row in result.fetchall()]


def query_one(sql, params=None):
    params = normalize_params(params)

    with engine.connect() as conn:
        row = conn.execute(sql_text(sql), params).first()
        return dict(row._mapping) if row else None


def execute(sql, params=None):
    params = normalize_params(params)

    with engine.begin() as conn:
        result = conn.execute(sql_text(sql), params)

        try:
            return result.scalar_one_or_none()
        except Exception:
            return None


def get_conn():
    return engine.begin()


def next_sort_order(page_id: int) -> int:
    row = query_one("SELECT COALESCE(MAX(sort_order), -1) AS m FROM sections WHERE page_id=?", (page_id,))
    return int(row["m"]) + 1


def retrieve_facts(topic: str, limit: int = 8):
    rows = query_all("""
        SELECT id, title, url, snippet
        FROM facts
        WHERE topic LIKE ? OR title LIKE ?
        ORDER BY id DESC
        LIMIT ?
    """, (f"%{topic}%", f"%{topic}%", limit))
    return [dict(r) for r in rows]


def create_admin_if_missing(email: str, password: str):
    email = email.strip().lower()
    existing = query_one("SELECT id FROM users WHERE email=?", (email,))
    if existing:
        return

    pw_hash = generate_password_hash(password)
    execute(
        "INSERT INTO users (email, password_hash, is_admin) VALUES (?, ?, 1)",
        (email, pw_hash)
    )


def save_b64_png_to_uploads(b64_png: str, prefix: str = "ai") -> str:
    filename = f"{prefix}_{uuid.uuid4().hex}.png"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    with open(filepath, "wb") as f:
        f.write(base64.b64decode(b64_png))
    return f"/static/uploads/{filename}"


def normalize_bullets(md: str) -> str:
    if not md:
        return md
    md = re.sub(r"\s*-\s+", "\n- ", md)
    md = re.sub(r"\n{3,}", "\n\n", md).strip()
    return md


@app.template_filter("md")
def md_filter(text):
    return markdown.markdown(text or "", extensions=["extra"])


def _retry_sleep(i: int):
    time.sleep((2 ** i) + random.random())


def looks_truncated_json(s: str) -> bool:
    s = (s or "").strip()
    if not s:
        return True

    # Must start like JSON
    if not s.startswith("{"):
        return False

    # Unbalanced braces/brackets => truncated
    if s.count("{") > s.count("}"):
        return True
    if s.count("[") > s.count("]"):
        return True

    # Unterminated string => truncated
    if s.count('"') % 2 == 1:
        return True

    # BIG ONE for your logs: missing the final "]}"
    if not s.endswith("}"):
        return True
    if '"sections"' in s and not s.rstrip().endswith("]}"):
        # Many valid JSON objects end with "}" not "]}", so we only enforce this
        # when sections exists (like your schema).
        if not s.rstrip().endswith("]}"):
            # Could be "... ]\n}" too; allow whitespace between
            if not re.search(r"\]\s*\}\s*$", s):
                return True

    return False




def safe_json_loads(raw):
    try:
        return json.loads(raw)
    except Exception:
        # attempt repair
        raw = raw.replace("'", '"')
        return json.loads(raw)








BLOG_PLAN_FORMAT = {
    "type": "json_schema",
    "name": "blog_plan",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["title", "meta_description", "slug", "hero_title", "outline", "faq"],
        "properties": {
            "title": {"type": "string"},
            "meta_description": {"type": "string"},
            "slug": {"type": "string"},
            "hero_title": {"type": "string"},
                "outline": {
                    "type": "array",
                    "minItems": 5,
                    "maxItems": 10,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["id", "heading", "goal", "subheadings"],
                        "properties": {
                            "id": {"type": "string"},
                            "heading": {"type": "string"},
                            "goal": {"type": "string"},
                            "subheadings": {
                                "type": "array",
                                "items": {"type": "string"}
                            }
                        }
                    }
                },
            "faq": {
                "type": "array",
                "maxItems": 5,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["question", "answer"],
                    "properties": {
                        "question": {"type": "string"},
                        "answer": {"type": "string"}
                    }
                }
            }
        }
    }
}

BLOG_SECTION_FORMAT = {
    "type": "json_schema",
    "name": "blog_section",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["section_type", "heading", "body"],
        "properties": {
            "section_type": {"type": "string", "enum": ["heading_paragraph"]},
            "heading": {"type": "string"},
            "body": {"type": "string"}
        }
    }
}


import requests
from flask import jsonify, request, abort

SERPER_API_KEY = os.environ.get("SERPER_API_KEY")


def serper_search(query: str, num: int = 5):
    api_key = os.environ.get("SERPER_API_KEY")  # read at call-time
    if not api_key:
        raise RuntimeError("SERPER_API_KEY is not set")

    url = "https://google.serper.dev/search"
    headers = {
        "X-API-KEY": api_key,
        "Content-Type": "application/json",
    }
    payload = {"q": query, "num": num}

    r = requests.post(url, headers=headers, json=payload, timeout=30)

    if not r.ok:
        # show Serper’s actual message
        raise RuntimeError(f"Serper HTTP {r.status_code}: {r.text}")

    return r.json()



GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY")

print("GOOGLE_MAPS_API_KEY loaded:", bool(GOOGLE_MAPS_API_KEY), flush=True)
print("GOOGLE_MAPS_API_KEY first 8:", (GOOGLE_MAPS_API_KEY or "")[:8], flush=True)


# -----------------------
# Stripe Connect (donations)
# -----------------------
# Every piece here is None/blank until these env vars are set on the server --
# that's expected until there's a real Stripe account with Connect turned on.
# Routes that need Stripe check for that and fail gracefully (flash a message,
# redirect) rather than crashing, the same way MAPBOX_TOKEN being unset just
# means the map doesn't render instead of a 500.
import stripe

STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY")
STRIPE_PUBLISHABLE_KEY = os.environ.get("STRIPE_PUBLISHABLE_KEY")
STRIPE_CONNECT_CLIENT_ID = os.environ.get("STRIPE_CONNECT_CLIENT_ID")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET")
PLATFORM_FEE_PERCENT = 5.0  # Dony's cut of every donation; the organization gets the rest

if STRIPE_SECRET_KEY:
    stripe.api_key = STRIPE_SECRET_KEY

print("STRIPE_SECRET_KEY loaded:", bool(STRIPE_SECRET_KEY), flush=True)
print("STRIPE_CONNECT_CLIENT_ID loaded:", bool(STRIPE_CONNECT_CLIENT_ID), flush=True)


from math import radians, sin, cos, sqrt, atan2

def haversine_miles(lat1, lng1, lat2, lng2):
    r = 3958.8
    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)

    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return r * c


import math


def haversine_miles(lat1, lng1, lat2, lng2):
    r = 3958.8

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def search_internal_listings(
    q: str = "",
    lat: float = None,
    lng: float = None,
    limit: int = 20,
    max_distance_miles: float = 50,
    owner_only: bool = False
):
    sql = """
        SELECT
            id,
            name,
            slug,
            category,
            city,
            state,
            address,
            phone,
            website,
            description,
            featured,
            latitude,
            longitude,
            COALESCE(NULLIF(photo_url, ''), NULLIF(card_image_url, '')) AS photo_url,
            photo_urls_json,
            card_image_url,
            google_rating,
            google_rating_count,
            owner_user_id,
            fundraising_goal_cents
        FROM listings
        WHERE status = 'published'
    """

    # Restrict to listings created through organization signup/onboarding
    # (owner_user_id set) rather than every published listing, including the
    # older Google-Places-sourced business data from before Dony became a
    # donation-discovery app. Only the Discover map asks for this right now.
    if owner_only:
        sql += " AND owner_user_id IS NOT NULL "

    params = {}

    q_lower = (q or "").lower().strip()

    if q_lower:
        sql += """
            AND (
                LOWER(name) LIKE :term
                OR LOWER(category) LIKE :term
                OR LOWER(description) LIKE :term
                OR LOWER(city) LIKE :term
            )
        """
        params["term"] = f"%{q_lower}%"

    # When we have the caller's coordinates, order by real distance in SQL
    # *before* the LIMIT is applied. The old "ORDER BY featured DESC, name
    # ASC LIMIT N" filled its whole fetch window alphabetically across ALL
    # cities combined — so once the table held enough listings from one
    # city, a different city's listings could get squeezed out of the
    # fetched rows entirely before distance was ever considered in Python,
    # even though real nearby places existed. Ordering by distance here
    # means the LIMIT window is always populated with the genuinely
    # closest published listings first, regardless of city or alphabetics.
    if lat is not None and lng is not None:
        sql += """
            AND latitude IS NOT NULL AND longitude IS NOT NULL
            ORDER BY
                featured DESC,
                (3958.8 * acos(LEAST(1.0, GREATEST(-1.0,
                    cos(radians(:lat)) * cos(radians(latitude)) *
                    cos(radians(longitude) - radians(:lng)) +
                    sin(radians(:lat)) * sin(radians(latitude))
                )))) ASC
        """
        params["lat"] = lat
        params["lng"] = lng
    else:
        sql += """
            ORDER BY featured DESC, name ASC
        """

    sql += " LIMIT :limit"
    params["limit"] = limit * 4

    results = query_all(sql, params)
    results = rows_to_dicts(results)

    filtered_results = []

    for item in results:
        item["distance_miles"] = None

        item_lat = item.get("latitude")
        item_lng = item.get("longitude")

        if (
            lat is not None
            and lng is not None
            and item_lat is not None
            and item_lng is not None
        ):
            try:
                item["distance_miles"] = round(
                    haversine_miles(
                        float(lat),
                        float(lng),
                        float(item_lat),
                        float(item_lng)
                    ),
                    1
                )
            except Exception:
                item["distance_miles"] = None

        score = 0

        if q_lower:
            name = (item.get("name") or "").lower()
            category = (item.get("category") or "").lower()
            description = (item.get("description") or "").lower()
            city_text = (item.get("city") or "").lower()

            if q_lower in category:
                score += 5
            if q_lower in name:
                score += 4
            if q_lower in description:
                score += 2
            if q_lower in city_text:
                score += 1

        item["relevance_score"] = score

        if lat is not None and lng is not None:
            if (
                item["distance_miles"] is not None
                and item["distance_miles"] <= max_distance_miles
            ):
                filtered_results.append(item)
        else:
            filtered_results.append(item)

    if lat is not None and lng is not None:
        filtered_results.sort(
            key=lambda x: (
                -(x.get("relevance_score", 0)),
                -int(x.get("featured", 0)),
                x["distance_miles"] if x["distance_miles"] is not None else 999999,
                (x.get("name") or "").lower()
            )
        )
    else:
        filtered_results.sort(
            key=lambda x: (
                -(x.get("relevance_score", 0)),
                -int(x.get("featured", 0)),
                (x.get("name") or "").lower()
            )
        )

    return filtered_results[:limit]


def is_relevant_featured_result(item, query: str, searched_city: str = None, max_featured_distance: float = 10):
    item_category = (item.get("category") or "").lower()
    item_name = (item.get("name") or "").lower()
    item_description = (item.get("description") or "").lower()
    item_city = (item.get("city") or "").lower()
    q = (query or "").lower().strip()

    text_blob = f"{item_name} {item_category} {item_description}"

    query_matches = q in text_blob if q else True
    city_matches = True

    if searched_city:
        city_matches = item_city == searched_city.lower()

    distance_matches = True
    if item.get("distance_miles") is not None:
        distance_matches = float(item["distance_miles"]) <= max_featured_distance

    return query_matches and city_matches and distance_matches


@app.post("/shared-lists/<int:shared_id>/accept")
@login_required
def accept_shared_list(shared_id):
    shared = query_one("""
        SELECT *
        FROM shared_lists
        WHERE id = :id AND recipient_id = :user_id
    """, {"id": shared_id, "user_id": current_user.id})

    if not shared:
        abort(404)

    # for now, mark accepted
    execute("""
        UPDATE shared_lists
        SET status = 'accepted'
        WHERE id = :id
    """, {"id": shared_id})

    flash("List saved.")
    return redirect(url_for("account"))


@app.post("/lists/<int:list_id>/share")
@login_required
def share_list_internal(list_id):
    recipient_id = request.form.get("recipient_id")

    saved_list = SavedList.query.filter_by(
        id=list_id,
        user_id=current_user.id
    ).first_or_404()

    if not recipient_id:
        flash("Choose a user to share with.")
        return redirect(request.referrer or url_for("account"))

    execute("""
        INSERT INTO shared_lists (
            list_id,
            sender_id,
            recipient_id,
            status
        )
        VALUES (
            :list_id,
            :sender_id,
            :recipient_id,
            'pending'
        )
        ON CONFLICT (list_id, sender_id, recipient_id) DO NOTHING
    """, {
        "list_id": list_id,
        "sender_id": current_user.id,
        "recipient_id": int(recipient_id)
    })
    
    
    print("[SHARE_LIST_INTERNAL]", {
    "list_id": list_id,
    "sender_id": current_user.id,
    "recipient_id": recipient_id
}, flush=True)
    
    

    flash("List shared.")
    return redirect(request.referrer or url_for("account"))






@app.post("/friends/<int:user_id>/add")
@login_required
def add_friend(user_id):
    if user_id == current_user.id:
        flash("You cannot add yourself.")
        return redirect(request.referrer or url_for("account"))

    existing = query_one(
        """
        SELECT id
        FROM user_friends
        WHERE user_id = :user_id
          AND friend_id = :friend_id
        """,
        {
            "user_id": current_user.id,
            "friend_id": user_id
        }
    )

    if not existing:
        execute(
            """
            INSERT INTO user_friends (
                user_id,
                friend_id,
                status,
                created_at
            )
            VALUES (
                :user_id,
                :friend_id,
                'pending',
                CURRENT_TIMESTAMP
            )
            """,
            {
                "user_id": current_user.id,
                "friend_id": user_id
            }
        )

    flash("Friend request sent.")
    return redirect(request.referrer or url_for("account"))


@app.get("/messages/<int:user_id>")
@login_required
def messages_with_user(user_id):
    other_user = User.query.get_or_404(user_id)

    return render_template(
        "messages.html",
        other_user=other_user
    )





from flask import request, jsonify
from flask_login import current_user


AI_CHAT_PLAN_FORMAT = {
    "type": "json_schema",
    "name": "ai_chat_plan",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["intent", "reply", "search_query", "category_hint", "city"],
        "properties": {
            "intent": {
                "type": "string",
                "enum": ["search", "clarify"]
            },
            "reply": {
                "type": "string",
                "description": "Only used when intent is 'clarify' — a short, warm, specific reply or question. Empty string when intent is 'search'."
            },
            "search_query": {
                "type": "string",
                "description": "A natural-language search phrase capturing what the user wants (vibe, dietary needs, group size, budget, occasion, etc). Empty string when intent is 'clarify'."
            },
            "category_hint": {
                "type": "string",
                "description": "Single best-guess category word for filtering, e.g. 'coffee', 'restaurant', 'bar', 'pizza', 'sushi', 'shopping'. Empty string if unclear."
            },
            "city": {
                "type": "string",
                "description": "Only set this if the user explicitly named a NEW city or area in their latest message. Otherwise leave as empty string so we keep using the location we already have."
            }
        }
    }
}


def plan_ai_chat_turn(user_message: str, history: list, has_location: bool, known_city: str = None) -> dict:
    """LLM call #1: understands the user's free-form message (given recent
    conversation history) and decides whether we have enough to search, or
    need to ask something first. Replaces the old fixed-keyword state
    machine so arbitrary phrasing (dietary needs, vibe, "like X but cheaper",
    group size, budget, etc) actually gets understood instead of silently
    ignored."""
    fallback = {
        "intent": "search",
        "reply": "",
        "search_query": user_message,
        "category_hint": "",
        "city": ""
    }

    history_lines = "\n".join(
        f"{m['role']}: {m['content']}" for m in history[-8:]
    ) or "(no earlier messages)"

    if known_city:
        location_note = f"We already know the user's area: {known_city}."
    elif has_location:
        location_note = "We have the user's current coordinates but not a named city."
    else:
        location_note = "We do NOT have any location for the user yet."

    prompt = f"""
You are the query-understanding step for Dony, a food & drink discovery app.
Only food, drinks, cafes, bars, and related local spots are in scope — nothing else.

Conversation so far:
{history_lines}

Latest user message:
{user_message}

{location_note}

Decide:
- If you have enough to search (a location, and at least a general sense of
  what they want), set intent to "search" and fill in search_query (a
  natural-language phrase capturing vibe, dietary needs, group size, budget,
  occasion — anything relevant) and category_hint (one general category word).
- If you do NOT have a location at all (see note above) and the user hasn't
  named one in this message, set intent to "clarify" and write a short,
  specific, friendly reply asking what city or area they're in.
- If the message is too vague to search even with a location (e.g. just
  "hi"), set intent to "clarify" and ask a short, natural follow-up question
  — never a generic canned line, actually respond to what they said.
- Only fill in "city" if the user explicitly named a NEW city or area in
  their latest message. Leave it blank otherwise so we keep using the known
  location.
- Never fill in both a clarify reply and a search_query in the same response.
""".strip()

    try:
        resp = client.responses.create(
            model="gpt-5-mini",
            input=[
                {
                    "role": "system",
                    "content": "Return JSON only, matching the provided schema. No markdown, no extra text."
                },
                {"role": "user", "content": prompt},
            ],
            max_output_tokens=500,
            reasoning={"effort": "low"},
            text={"format": AI_CHAT_PLAN_FORMAT},
            store=False,
        )
        raw = response_text(resp)
        plan = safe_json_loads(raw)
        if plan.get("intent") not in ("search", "clarify"):
            return fallback
        return plan
    except Exception as e:
        print("[AI_CHAT_PLAN_ERROR]", str(e), flush=True)
        return fallback


def compose_ai_chat_reply(user_message: str, results: list, searched_city: str = None, profile_text: str = "") -> str:
    """LLM call #2: writes the actual reply text, grounded only in the real
    search results we found — never invents places. Also leans on the
    user's stated account preferences (favorite categories, budget style,
    intent, home city from onboarding), when available, so picks and tone
    match who they said they are, not just what they typed this message.
    Replaces the old fixed "Here are some good {category} in {city}"
    template."""
    if not results:
        area = f" in {searched_city}" if searched_city else " nearby"
        return f"I couldn't find any strong matches{area} yet. Try a different category, or a broader area."

    candidates = []
    for r in results[:10]:
        bits = [r.get("name") or "Unnamed place"]
        if r.get("category"):
            bits.append(f"category: {r['category']}")
        rating = r.get("avg_rating") or r.get("rating")
        if rating:
            bits.append(f"rating: {rating}")
        if r.get("city"):
            bits.append(f"city: {r['city']}")
        if r.get("description"):
            bits.append(f"description: {r['description'][:160]}")
        if r.get("distance_miles") is not None:
            bits.append(f"{r['distance_miles']} mi away")
        candidates.append(" | ".join(bits))

    candidates_block = "\n".join(f"- {c}" for c in candidates)

    profile_block = (
        f"\nWhat we know about this user from their account (set at signup) "
        f"— use it to favor matches that fit, but never let it override what "
        f"they're actually asking for right now:\n{profile_text}\n"
        if profile_text else ""
    )

    prompt = f"""
You are a warm, knowledgeable local food & drink concierge for Dony.

The user asked: "{user_message}"
{profile_block}
Here are the real candidate places we found (only use these — never mention
a place that isn't in this list):
{candidates_block}

Write a short, natural, conversational reply (2-4 sentences, no markdown, no
bullet points — this is a chat bubble) recommending 2-4 of the strongest
matches by name, with a brief reason each grounded in the data above. Sound
like a knowledgeable local friend, not a search engine.
""".strip()

    try:
        resp = client.responses.create(
            model="gpt-5-mini",
            input=[
                {
                    "role": "system",
                    "content": "Plain text only. No markdown, no JSON, no bullet points."
                },
                {"role": "user", "content": prompt},
            ],
            max_output_tokens=300,
            reasoning={"effort": "low"},
            store=False,
        )
        text = response_text(resp)
        if text:
            return text
    except Exception as e:
        print("[AI_CHAT_COMPOSE_ERROR]", str(e), flush=True)

    # Fallback: still real, still not a hallucination — just less personalized.
    top_names = [r.get("name") for r in results[:4] if r.get("name")]
    area = f" in {searched_city}" if searched_city else ""
    return f"Here are some good options{area}. I'd start with {', '.join(top_names)}."


@app.post("/ai-chat")
def ai_chat():
    try:
        data = request.get_json(silent=True) or {}
        message = (data.get("message") or "").strip()
        lat = data.get("lat")
        lng = data.get("lng")

        if not message:
            return jsonify({"error": "Message is required."}), 400

        user_id = current_user.id if current_user.is_authenticated else None

        conversation = load_or_create_conversation(user_id=user_id)
        conversation_id = conversation["id"]

        state = load_state(conversation)
        history = load_messages(conversation_id, limit=12)

        save_message(conversation_id, "user", message)

        known_city = (state.get("city") or "").strip() or None
        has_location = bool(known_city or state.get("lat") or (lat is not None and lng is not None))

        plan = plan_ai_chat_turn(message, history, has_location, known_city)

        if plan.get("intent") == "clarify":
            reply = plan.get("reply") or "What city or area are you in? I need a location to narrow it down."
            save_state(conversation_id, state)
            save_message(conversation_id, "assistant", reply)
            return jsonify({
                "conversation_id": conversation_id,
                "reply": reply,
                "summary": reply,
                "needs_clarification": True,
                "results": [],
                "featured_internal": [],
                "regular_internal": [],
                "external_results": [],
                "state": state
            })

        new_city = (plan.get("city") or "").strip()
        if new_city:
            state["city"] = new_city
            state["lat"] = None
            state["lng"] = None

        searched_city = (state.get("city") or "").strip() or None
        user_lat, user_lng, location_source = resolve_search_location(state, lat=lat, lng=lng)

        if user_lat is None or user_lng is None:
            no_location_reply = "What city or area are you in? I need a location to narrow it down."
            save_state(conversation_id, state)
            save_message(conversation_id, "assistant", no_location_reply)
            return jsonify({
                "conversation_id": conversation_id,
                "reply": no_location_reply,
                "summary": no_location_reply,
                "needs_clarification": True,
                "results": [],
                "featured_internal": [],
                "regular_internal": [],
                "external_results": [],
                "state": state
            })

        state["lat"] = user_lat
        state["lng"] = user_lng
        save_state(conversation_id, state)

        category_hint = (plan.get("category_hint") or "").strip().lower()
        search_query = (plan.get("search_query") or "").strip() or message

        internal_results = []
        external_results = []

        try:
            internal_results = search_internal_listings(
                q=category_hint or search_query,
                lat=user_lat,
                lng=user_lng,
                limit=20
            )
            internal_results = enrich_internal_results_with_ratings(internal_results)
        except Exception as e:
            print("[AI_CHAT_INTERNAL_ERROR]", str(e), flush=True)
            internal_results = []

        try:
            external_results = google_places_text_search(
                query=search_query,
                lat=user_lat,
                lng=user_lng,
                limit=20
            )
        except Exception as e:
            print("[AI_CHAT_EXTERNAL_ERROR]", str(e), flush=True)
            external_results = []

        print("[AI_CHAT_CATEGORY_HINT]", category_hint, flush=True)
        print("[AI_CHAT_SEARCH_QUERY]", search_query, flush=True)
        print("[AI_CHAT_INTERNAL_COUNT]", len(internal_results), flush=True)
        print("[AI_CHAT_EXTERNAL_COUNT]", len(external_results), flush=True)

        featured_internal, regular_internal, external_results, results = bucket_results(
            internal_results=internal_results,
            external_results=external_results,
            query=category_hint or search_query,
            searched_city=searched_city
        )

        profile_text = get_user_profile_text(current_user) if current_user.is_authenticated else ""
        reply = compose_ai_chat_reply(message, results, searched_city, profile_text)
        save_message(conversation_id, "assistant", reply)

        return jsonify({
            "conversation_id": conversation_id,
            "reply": reply,
            "summary": reply,
            "needs_clarification": False,
            "results": results,
            "featured_internal": featured_internal,
            "regular_internal": regular_internal,
            "external_results": external_results,
            "map_center": {
                "lat": user_lat,
                "lng": user_lng
            },
            "location_source": location_source,
            "searched_city": searched_city,
            "searched_state": None,
            "state": state
        })

    except Exception as e:
        print("[AI_CHAT_ERROR]", str(e), flush=True)
        print(traceback.format_exc(), flush=True)
        return jsonify({"error": str(e)}), 500


@app.post("/lists/<int:list_id>/save")
@login_required
def save_public_list(list_id):
    saved_list = SavedList.query.filter_by(
        id=list_id,
        is_public=True
    ).first_or_404()

    existing = UserSavedList.query.filter_by(
        user_id=current_user.id,
        saved_list_id=saved_list.id
    ).first()

    if not existing:
        db.session.add(
            UserSavedList(
                user_id=current_user.id,
                saved_list_id=saved_list.id
            )
        )
        db.session.commit()

    flash("List saved.")
    return redirect(request.referrer or url_for("account"))


@app.post("/lists/<int:list_id>/unsave")
@login_required
def unsave_public_list(list_id):
    existing = UserSavedList.query.filter_by(
        user_id=current_user.id,
        saved_list_id=list_id
    ).first()

    if existing:
        db.session.delete(existing)
        db.session.commit()

    flash("List removed.")
    return redirect(request.referrer or url_for("account"))   
    

    
    
    
from flask import url_for
import os
import uuid
from werkzeug.utils import secure_filename
from io import BytesIO




@app.post("/feed/create")
@login_required
def create_feed_post():
    body = (request.form.get("body") or "").strip()
    city = (request.form.get("city") or "").strip()

    listing_id_raw = (request.form.get("listing_id") or "").strip()
    listing_id = int(listing_id_raw) if listing_id_raw.isdigit() else None

    # Up to 6 photos per post.
    photos = [p for p in request.files.getlist("photos") if p and p.filename][:6]
    image_urls = []

    for photo in photos:
        photo_bytes = photo.read()

        print("[FEED_PHOTO_NAME]", photo.filename, flush=True)
        print("[FEED_PHOTO_CONTENT_TYPE]", photo.content_type, flush=True)
        print("[FEED_PHOTO_BYTES]", len(photo_bytes), flush=True)

        if len(photo_bytes) == 0:
            continue

        content_type = photo.content_type or "image/jpeg"
        encoded_photo = base64.b64encode(photo_bytes).decode("utf-8")
        data_uri = f"data:{content_type};base64,{encoded_photo}"

        try:
            upload_result = cloudinary.uploader.upload(
                data_uri,
                folder="localai/feed",
                resource_type="image"
            )
            image_urls.append(upload_result["secure_url"])
        except Exception as e:
            print("[FEED_PHOTO_UPLOAD_ERROR]", str(e), flush=True)

    if photos and not image_urls:
        flash("We couldn't upload your photo(s) — please try again.")
        return redirect(url_for("feed"))

    if not body and not image_urls and not listing_id:
        flash("Write something, add a photo, or tag a place.")
        return redirect(url_for("feed"))

    new_post_id = execute(
        """
        INSERT INTO feed_posts (
            user_id,
            post_type,
            body,
            image_url,
            listing_id,
            city,
            is_public
        )
        VALUES (
            :user_id,
            :post_type,
            :body,
            :image_url,
            :listing_id,
            :city,
            1
        )
        RETURNING id
        """,
        {
            "user_id": current_user.id,
            "post_type": "photo" if image_urls else "text",
            "body": body or None,
            "image_url": image_urls[0] if image_urls else None,
            "listing_id": listing_id,
            "city": city or None
        }
    )

    if new_post_id and image_urls:
        for position, url in enumerate(image_urls):
            execute(
                """
                INSERT INTO feed_post_images (post_id, image_url, position)
                VALUES (:post_id, :image_url, :position)
                """,
                {"post_id": new_post_id, "image_url": url, "position": position}
            )

    # Posting from somewhere other than /feed (e.g. the home page's own
    # compose sheet) can ask to land back there instead of on the feed —
    # only a relative, same-site path is honored.
    redirect_to = (request.form.get("redirect_to") or "").strip()
    if redirect_to.startswith("/") and not redirect_to.startswith("//"):
        return redirect(redirect_to)

    return redirect(url_for("feed"))





@app.post("/account/profile-photo")
@login_required
def update_profile_photo():
    profile_photo = request.files.get("profile_photo")

    if not profile_photo or not profile_photo.filename:
        flash("Please choose a photo.")
        return redirect(url_for("account_profile"))

    profile_photo.stream.seek(0)

    upload_result = cloudinary.uploader.upload(
        profile_photo.stream,
        folder="localai/profiles",
        resource_type="image"
    )

    current_user.profile_image_url = upload_result["secure_url"]

    db.session.commit()

    flash("Profile photo updated.")
    return redirect(url_for("account_profile"))
    
    
    
@app.post("/feed/<int:post_id>/comment")
@login_required
def comment_feed_post(post_id):
    body = (request.form.get("body") or "").strip()
    wants_json = request.headers.get("X-Requested-With") == "fetch"

    if not body:
        if wants_json:
            return jsonify({"error": "Comment can't be empty."}), 400
        return redirect(url_for("feed"))

    new_comment_id = execute(
        """
        INSERT INTO feed_post_comments (
            post_id,
            user_id,
            body
        )
        VALUES (
            :post_id,
            :user_id,
            :body
        )
        RETURNING id
        """,
        {
            "post_id": post_id,
            "user_id": current_user.id,
            "body": body
        }
    )

    if wants_json:
        comment_count = query_one(
            "SELECT COUNT(*) AS c FROM feed_post_comments WHERE post_id = :post_id",
            {"post_id": post_id}
        )["c"]
        return jsonify({
            "comment": {
                "id": new_comment_id,
                "body": body,
                "user_name": (current_user.name or current_user.email or "User").split(" ")[0]
            },
            "comment_count": comment_count
        })

    return redirect(url_for("feed"))


@app.post("/feed/<int:post_id>/like")
@login_required
def toggle_feed_post_like(post_id):
    existing = query_one(
        "SELECT id FROM feed_post_likes WHERE post_id = :post_id AND user_id = :user_id",
        {"post_id": post_id, "user_id": current_user.id}
    )

    if existing:
        execute(
            "DELETE FROM feed_post_likes WHERE post_id = :post_id AND user_id = :user_id",
            {"post_id": post_id, "user_id": current_user.id}
        )
        liked = False
    else:
        execute(
            """
            INSERT INTO feed_post_likes (post_id, user_id)
            VALUES (:post_id, :user_id)
            ON CONFLICT (post_id, user_id) DO NOTHING
            """,
            {"post_id": post_id, "user_id": current_user.id}
        )
        liked = True

    like_count = query_one(
        "SELECT COUNT(*) AS c FROM feed_post_likes WHERE post_id = :post_id",
        {"post_id": post_id}
    )["c"]

    return jsonify({"liked": liked, "like_count": like_count})
    
    
    
    
    
@app.post("/ai-chat/reset")
def reset_ai_chat():
    user_id = current_user.id if current_user.is_authenticated else None
    session_id = get_or_create_session_id()

    with engine.begin() as conn:
        if user_id:
            conn.execute(
                sql_text("""
                    DELETE FROM conversation_messages
                    WHERE conversation_id IN (
                        SELECT id
                        FROM conversations
                        WHERE user_id = :user_id
                    )
                """),
                {"user_id": user_id}
            )

            conn.execute(
                sql_text("""
                    DELETE FROM conversations
                    WHERE user_id = :user_id
                """),
                {"user_id": user_id}
            )
        else:
            conn.execute(
                sql_text("""
                    DELETE FROM conversation_messages
                    WHERE conversation_id IN (
                        SELECT id
                        FROM conversations
                        WHERE session_id = :session_id
                    )
                """),
                {"session_id": session_id}
            )

            conn.execute(
                sql_text("""
                    DELETE FROM conversations
                    WHERE session_id = :session_id
                """),
                {"session_id": session_id}
            )

    session.pop("chat_session_id", None)

    return jsonify({"ok": True})







@app.post("/ai-search")
def ai_search():
    try:
        data = request.get_json(silent=True) or {}
        user_message = (data.get("message") or "").strip()

        if not user_message:
            return jsonify({"error": "Message is required."}), 400

        intent = call_llm_for_search_intent(user_message)

        query = (intent.get("query") or "").strip()
        use_current_location = bool(intent.get("use_current_location", True))
        city = (intent.get("city") or "").strip() or None
        state = (intent.get("state") or "").strip() or None

        lat = data.get("lat")
        lng = data.get("lng")

        user_lat = None
        user_lng = None
        location_source = "fallback"

        # 1. If user named a city, always use that first
        if city:
            city_lat, city_lng = geocode_city(city, state)

            if city_lat is not None and city_lng is not None:
                user_lat = city_lat
                user_lng = city_lng
                location_source = "city"
            else:
                return jsonify({
                    "error": f'Could not resolve location for "{city}".'
                }), 400

        # 2. Only use browser location when NO city was named
        elif use_current_location:
            try:
                if lat is not None and lng is not None:
                    user_lat = float(lat)
                    user_lng = float(lng)
                    location_source = "browser"
            except (TypeError, ValueError):
                user_lat = None
                user_lng = None

        # 3. Final fallback
        if user_lat is None or user_lng is None:
            return jsonify({
                "error": "Could not get your current location. Please allow location access or type a city."
            }), 400

        print("[AI_SEARCH_MESSAGE]", user_message, flush=True)
        print("[AI_SEARCH_INTENT]", intent, flush=True)
        print("[AI_SEARCH_FINAL_LOCATION]", {
            "lat": user_lat,
            "lng": user_lng,
            "location_source": location_source,
            "city": city,
            "state": state
        }, flush=True)

        internal_results = search_internal_listings(
            q=query,
            lat=user_lat,
            lng=user_lng,
            limit=20
        )

        print("[AI_SEARCH_INTERNAL_COUNT]", len(internal_results), flush=True)
        for r in internal_results[:5]:
            print("[AI_SEARCH_INTERNAL_ITEM]", {
                "name": r.get("name"),
                "city": r.get("city"),
                "state": r.get("state"),
                "distance_miles": r.get("distance_miles")
            }, flush=True)

        external_results = []
        if query:
            external_results = google_places_text_search(
                query=query,
                lat=user_lat,
                lng=user_lng,
                limit=20
            )

        print("[AI_SEARCH_EXTERNAL_COUNT]", len(external_results), flush=True)
        for r in external_results[:5]:
            print("[AI_SEARCH_EXTERNAL_ITEM]", {
                "name": r.get("name"),
                "address": r.get("address"),
                "distance_miles": r.get("distance_miles")
            }, flush=True)

        internal_results = rows_to_dicts(internal_results)
        external_results = rows_to_dicts(external_results)

        featured_internal = [
            r for r in internal_results
            if int(r.get("featured", 0)) == 1
            and is_relevant_featured_result(
                r,
                query=query,
                searched_city=city,
                max_featured_distance=10
            )
        ]

        regular_internal = [
            r for r in internal_results
            if r not in featured_internal
        ]

        # Build AI summary here
        featured_names = [
            r["name"] for r in featured_internal[:4]
            if r.get("name")
        ]

        regular_names = [
            r["name"] for r in regular_internal[:4]
            if r.get("name")
        ]

        external_names = [
            r["name"] for r in external_results[:4]
            if r.get("name")
        ]

        if featured_names:
            ai_summary = (
                f"If you're looking for good options nearby, I'd start with "
                f"{', '.join(featured_names)}. "
                f"These are some of the strongest featured spots in the area."
            )

            if regular_names:
                ai_summary += (
                    f" I also included nearby places like "
                    f"{', '.join(regular_names)} so you have more options."
                )

        elif regular_names:
            ai_summary = (
                f"A good place to start is {', '.join(regular_names)}. "
                f"I also included more nearby options below so you can compare what looks best."
            )

        elif external_names:
            ai_summary = (
                f"I found a few nearby places that I highly recommend checking out, including "
                f"{', '.join(external_names)}."
            )

        else:
            ai_summary = (
                "I couldn't find any strong nearby matches yet. "
                "Try a different category or a more specific city."
            )
            
            
        if "coffee" in query.lower():
            prefix = "If you're looking for coffee nearby, I'd start with "
        elif "restaurant" in query.lower():
            prefix = "If you're deciding where to eat, I'd start with "
        else:
            prefix = "If you're looking for good options nearby, I'd start with "

        map_results = []

        return jsonify({
            "message": user_message,
            "intent": intent,
            "summary": ai_summary,
            "featured_internal": featured_internal,
            "regular_internal": regular_internal,
            "external_results": external_results,
            "map_center": {
                "lat": user_lat,
                "lng": user_lng
            },
            "location_source": location_source,
            "searched_city": city,
            "searched_state": state,
            "map_results": map_results
        })

    except Exception as e:
        print("[AI_SEARCH_ERROR]", str(e), flush=True)
        return jsonify({"error": str(e)}), 500
    
    



    


@app.post("/admin/pages/<int:page_id>/refresh-sources")
def admin_refresh_sources(page_id):
    # Ensure page exists
    page = query_one(
    "SELECT * FROM pages WHERE id = :page_id",
    {"page_id": page_id}
)
    if not page:
        abort(404)

    topic = (request.form.get("topic") or page["title"] or "").strip()
    if not topic:
        return jsonify({"error": "Topic is required to fetch sources."}), 400

    try:
        results = serper_search(topic, num=8)
        organic = results.get("organic", []) or []

        inserted = 0
        facts = []

        with get_conn() as conn:
            for item in organic[:8]:
                title = (item.get("title") or "").strip()
                url = (item.get("link") or "").strip()
                snippet = (item.get("snippet") or "").strip()

                if not title or not snippet:
                    continue

                conn.execute(
                    """
                    INSERT INTO facts (topic, title, url, snippet, created_at)
                    VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                    """,
                    (topic, title, url, snippet),
                )
                inserted += 1

                facts.append({
                    "title": title,
                    "url": url,
                    "snippet": snippet
                })

            conn.commit()

        return jsonify({"ok": True, "inserted": inserted, "facts": facts}), 200

    except RuntimeError as e:
        return jsonify({"error": str(e)}), 400
    except requests.HTTPError as e:
        return jsonify({"error": f"Serper HTTP error: {e}"}), 502
    except Exception as e:
        return jsonify({"error": f"Source fetch failed: {type(e).__name__}: {e}"}), 500
    
    
    
    
    
    
    
# -----------------------
# Auth decorators
# -----------------------



def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        if int(session.get("is_admin", 0)) != 1:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


# -----------------------
# Routes
# -----------------------


import io
import qrcode
from flask import send_file



@app.get("/lists/<slug>/qr.png")
def public_list_qr_png(slug):
    saved_list = SavedList.query.filter_by(
        slug=slug,
        is_public=True
    ).first_or_404()

    share_url = url_for(
        "view_public_list",
        slug=saved_list.slug,
        _external=True
    )

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4
    )

    qr.add_data(share_url)
    qr.make(fit=True)

    img = qr.make_image(
        fill_color="black",
        back_color="white"
    )

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="image/png",
        download_name=f"{saved_list.slug}-qr.png"
    )


@app.get("/u/<int:user_id>/map")
def user_public_map(user_id):
    """
    A public, read-only page showing every place a user has saved across
    all of their lists, plotted on one map — the "share my whole map"
    feature. No login required to view; the shareable link/QR code itself
    is the access control (only the owner can generate/copy it from their
    Saved page).
    """
    owner = User.query.get_or_404(user_id)

    lists = SavedList.query.filter_by(user_id=owner.id).all()

    map_places = []
    all_places = []

    for saved_list in lists:
        for place in saved_list.places:
            # Resolve the matching directory listing (if any) so we can
            # link "Show listing" back to its public listing page, and pull
            # its photo gallery too — same lookup priority and photo
            # resolution used on the account map.
            listing = None

            if getattr(place, "listing_id", None):
                listing = query_one(
                    "SELECT slug, photo_url, photo_urls_json FROM listings WHERE id = :id LIMIT 1",
                    {"id": place.listing_id}
                )

            if not listing and getattr(place, "place_id", None):
                listing = query_one(
                    "SELECT slug, photo_url, photo_urls_json FROM listings WHERE place_id = :place_id LIMIT 1",
                    {"place_id": place.place_id}
                )

            if not listing and place.name:
                listing = query_one(
                    "SELECT slug, photo_url, photo_urls_json FROM listings WHERE LOWER(name) = LOWER(:name) LIMIT 1",
                    {"name": place.name}
                )

            resolved_photo_url = place.photo_url or (listing["photo_url"] if listing else "") or ""

            resolved_photo_urls = []
            if listing and listing.get("photo_urls_json"):
                try:
                    resolved_photo_urls = json.loads(listing["photo_urls_json"]) or []
                except (TypeError, ValueError):
                    resolved_photo_urls = []
            if not resolved_photo_urls and resolved_photo_url:
                resolved_photo_urls = [resolved_photo_url]
            resolved_photo_urls = resolved_photo_urls[:10]

            place_dict = {
                "name": place.name,
                "address": place.address or "",
                "website": place.website or "",
                "category": place.category or "",
                "photo_url": resolved_photo_url,
                "notes": place.notes or "",
                "latitude": place.latitude,
                "longitude": place.longitude,
                "slug": listing["slug"] if listing else None,
            }

            all_places.append(place_dict)

            if place.latitude and place.longitude:
                map_places.append({
                    "name": place.name,
                    "lat": float(place.latitude),
                    "lng": float(place.longitude),
                    "category": place.category or "",
                    "address": place.address or "",
                    "website": place.website or "",
                    "photo_url": resolved_photo_url,
                    "photo_urls": resolved_photo_urls,
                    "city": (getattr(place, "city", None) or "").strip(),
                    "cuisine": (getattr(place, "cuisine", None) or place.category or "").strip(),
                })

    return render_template(
        "public_map.html",
        owner=owner,
        places=all_places,
        map_places=map_places,
        mapbox_token=os.environ.get("MAPBOX_TOKEN"),
        mapbox_style_url=os.environ.get(
            "MAPBOX_STYLE_URL",
            "mapbox://styles/mapbox/dark-v11"
        ),
    )


@app.get("/u/<int:user_id>/map/qr.png")
def user_public_map_qr_png(user_id):
    owner = User.query.get_or_404(user_id)

    share_url = url_for("user_public_map", user_id=owner.id, _external=True)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=10,
        border=4
    )

    qr.add_data(share_url)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    return send_file(
        buffer,
        mimetype="image/png",
        download_name=f"local-ai-map-{owner.id}-qr.png"
    )



@app.get("/admin/seed-directory-pages")
def admin_seed_directory_pages():
    seed_directory_pages()
    return "Seeded directory pages."


@app.get("/d/<slug>")
def directory_page(slug):
    page = safe_query_one("""
        SELECT p.*, d.city, d.state, d.category, d.intro_text
        FROM pages p
        JOIN directory_page_meta d ON d.page_id = p.id
        WHERE p.slug = ? AND p.status = 'published'
    """, (slug,), label="DIRECTORY_PAGE_ERROR")

    if not page:
        abort(404)

    listings = safe_query_all("""
        SELECT *
        FROM listings
        WHERE status = 'published'
          AND LOWER(category) LIKE LOWER(?)
          AND LOWER(city) = LOWER(?)
          AND LOWER(state) = LOWER(?)
        ORDER BY featured DESC, name ASC
        LIMIT 50
    """, (
        f"%{page['category']}%",
        page["city"],
        page["state"]
    ), label="DIRECTORY_PAGE_LISTINGS_ERROR")

    return render_template(
        "directory_city_category.html",
        page=page,
        listings=listings
    )
    
    
    
    
    
@app.get("/feed")
def feed():
    viewer_id = current_user.id if current_user.is_authenticated else -1

    posts = query_all("""
    SELECT
        p.*,
        COALESCE(NULLIF(u.name, ''), u.email, 'User') AS user_name,
        u.profile_image_url AS user_photo,
        l.name AS listing_name,
        l.slug AS listing_slug,
        l.category AS listing_category,
        (
            SELECT COUNT(*)
            FROM feed_post_likes
            WHERE post_id = p.id
        ) AS like_count,
        (
            SELECT COUNT(*)
            FROM feed_post_comments
            WHERE post_id = p.id
        ) AS comment_count,
        EXISTS(
            SELECT 1
            FROM feed_post_likes
            WHERE post_id = p.id AND user_id = :viewer_id
        ) AS liked_by_me
    FROM feed_posts p
    LEFT JOIN "user" u
        ON u.id = p.user_id
    LEFT JOIN listings l
        ON l.id = p.listing_id
    WHERE p.is_public = 1
    ORDER BY p.id DESC
    LIMIT 50
""", {"viewer_id": viewer_id})

    # Surface friends' posts first. Uses the existing Friendship model
    # (accepted requests, either direction) rather than a global feed.
    friend_ids = set()
    if current_user.is_authenticated:
        accepted = Friendship.query.filter(
            db.or_(
                Friendship.requester_id == current_user.id,
                Friendship.addressee_id == current_user.id
            ),
            Friendship.status == 'accepted'
        ).all()
        for f in accepted:
            friend_ids.add(
                f.addressee_id if f.requester_id == current_user.id else f.requester_id
            )

    for post in posts:
        post["is_friend"] = post.get("user_id") in friend_ids
        post["time_ago"] = relative_time(post.get("created_at"))
        post["comments"] = query_all(
            """
            SELECT
                c.*,
                COALESCE(NULLIF(u.name, ''), u.email, 'User') AS user_name
            FROM feed_post_comments c
            LEFT JOIN "user" u
                ON u.id = c.user_id
            WHERE c.post_id = :post_id
            ORDER BY c.id ASC
            """,
            {
                "post_id": post["id"]
            }
        )
        gallery = query_all(
            "SELECT image_url FROM feed_post_images WHERE post_id = :post_id ORDER BY position ASC",
            {"post_id": post["id"]}
        )
        post["images"] = [row["image_url"] for row in gallery] or (
            [post["image_url"]] if post.get("image_url") else []
        )

    if friend_ids:
        # Stable sort: friends' posts float to the top, but each group
        # (friends / everyone else) keeps its original newest-first order.
        posts.sort(key=lambda p: not p["is_friend"])

    return render_template("feed.html", posts=posts)



@app.get("/admin/import-google-place")
def import_google_place():
    place_id = (request.args.get("place_id") or "").strip()

    if not place_id:
        return "Missing place_id", 400

    existing_place = query_one(
        """
        SELECT slug
        FROM listings
        WHERE place_id = :place_id
        """,
        {"place_id": place_id}
    )

    if existing_place:
        return redirect(f"/listing/{existing_place['slug']}")

    url = f"https://places.googleapis.com/v1/places/{place_id}"

    headers = {
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": ",".join([
            "id",
            "displayName",
            "formattedAddress",
            "location",
            "primaryType",
            "websiteUri",
            "photos"
        ])
    }

    try:
        r = requests.get(url, headers=headers, timeout=20)

        if not r.ok:
            print("[IMPORT_GOOGLE_PLACE_STATUS]", r.status_code, flush=True)
            print("[IMPORT_GOOGLE_PLACE_BODY]", r.text, flush=True)
            return "Failed to fetch place from Google", 502

        data = r.json()

        name = (data.get("displayName") or {}).get("text") or "Untitled Place"
        address = data.get("formattedAddress") or ""
        category = data.get("primaryType") or ""
        website = data.get("websiteUri") or ""

        location = data.get("location") or {}
        latitude = location.get("latitude")
        longitude = location.get("longitude")

        photos = data.get("photos") or []
        photo_url = None
        photo_urls = []

        print("[IMPORT_GOOGLE_PLACE_PHOTO_COUNT]", len(photos), flush=True)

        for photo in photos[:10]:
            photo_name = photo.get("name")

            if not photo_name:
                continue

            print("[IMPORT_GOOGLE_PLACE_PHOTO_NAME]", photo_name, flush=True)

            resolved_url = google_place_photo_uri(photo_name, max_width=1200)

            if resolved_url:
                photo_urls.append(resolved_url)

        if photo_urls:
            photo_url = photo_urls[0]

        print("[IMPORT_GOOGLE_PLACE_PHOTO_URLS]", photo_urls, flush=True)

        base_slug = slugify(name)
        slug = base_slug

        existing_slug = query_one(
            """
            SELECT slug
            FROM listings
            WHERE slug = :slug
            """,
            {"slug": slug}
        )

        if existing_slug:
            slug = f"{base_slug}-{place_id[:8]}"

        existing_final_slug = query_one(
            """
            SELECT slug
            FROM listings
            WHERE slug = :slug
            """,
            {"slug": slug}
        )

        if existing_final_slug:
            return redirect(f"/listing/{existing_final_slug['slug']}")

        execute(
            """
            INSERT INTO listings (
                place_id,
                name,
                slug,
                category,
                address,
                website,
                latitude,
                longitude,
                photo_url,
                photo_urls_json,
                status,
                featured,
                created_at,
                updated_at
            )
            VALUES (
                :place_id,
                :name,
                :slug,
                :category,
                :address,
                :website,
                :latitude,
                :longitude,
                :photo_url,
                :photo_urls_json,
                'published',
                0,
                CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP
            )
            """,
            {
                "place_id": place_id,
                "name": name,
                "slug": slug,
                "category": category,
                "address": address,
                "website": website,
                "latitude": latitude,
                "longitude": longitude,
                "photo_url": photo_url,
                "photo_urls_json": json.dumps(photo_urls)
            }
        )

        return redirect(f"/listing/{slug}")

    except Exception as e:
        print("[IMPORT_GOOGLE_PLACE_ERROR]", str(e), flush=True)
        return "Import failed", 500


@app.get("/admin/refresh-listing-photos")
@login_required
def refresh_listing_photos():
    """
    Re-fetches fresh photos from Google Places for listings whose photo is
    missing or points at the old legacy Places Photo API
    (maps.googleapis.com/maps/api/place/photo) — those photo_reference
    tokens go stale over time and start failing to load.

    Query params:
      place_id  - refresh just one listing by its Google place_id
      limit     - max number of stale listings to process in one call (default 25, max 100)
    """
    if not GOOGLE_MAPS_API_KEY:
        return jsonify({"error": "Missing GOOGLE_MAPS_API_KEY"}), 500

    single_place_id = (request.args.get("place_id") or "").strip()

    try:
        limit = min(max(int(request.args.get("limit", 25) or 25), 1), 100)
    except ValueError:
        limit = 25

    if single_place_id:
        rows = query_all(
            """
            SELECT id, place_id, name, photo_url
            FROM listings
            WHERE place_id = :place_id
            LIMIT 1
            """,
            {"place_id": single_place_id}
        )
    else:
        rows = query_all(
            """
            SELECT id, place_id, name, photo_url
            FROM listings
            WHERE place_id IS NOT NULL
              AND place_id <> ''
              AND (
                    photo_url IS NULL
                 OR photo_url = ''
                 OR photo_url LIKE '%maps.googleapis.com/maps/api/place/photo%'
              )
            ORDER BY id
            LIMIT :limit
            """,
            {"limit": limit}
        )

    results = []

    for row in rows:
        place_id = row["place_id"]
        name = row["name"]

        try:
            url = f"https://places.googleapis.com/v1/places/{place_id}"
            headers = {
                "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
                "X-Goog-FieldMask": "photos"
            }
            r = requests.get(url, headers=headers, timeout=20)

            if not r.ok:
                print("[REFRESH_PHOTO_STATUS]", name, r.status_code, r.text, flush=True)
                results.append({"id": row["id"], "name": name, "status": "google_error", "code": r.status_code})
                continue

            data = r.json()
            photos = data.get("photos") or []
            photo_urls = []

            for photo in photos[:10]:
                photo_name = photo.get("name")

                if not photo_name:
                    continue

                resolved_url = google_place_photo_uri(photo_name, max_width=1200)

                if resolved_url:
                    photo_urls.append(resolved_url)

            if not photo_urls:
                results.append({"id": row["id"], "name": name, "status": "no_photos_found"})
                continue

            execute(
                """
                UPDATE listings
                SET photo_url = :photo_url,
                    photo_urls_json = :photo_urls_json,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """,
                {
                    "photo_url": photo_urls[0],
                    "photo_urls_json": json.dumps(photo_urls),
                    "id": row["id"]
                }
            )

            results.append({"id": row["id"], "name": name, "status": "updated", "photo_count": len(photo_urls)})

        except Exception as e:
            print("[REFRESH_PHOTO_ERROR]", name, str(e), flush=True)
            results.append({"id": row["id"], "name": name, "status": "error", "error": str(e)})

        time.sleep(0.15)

    return jsonify({"processed": len(results), "results": results})


@app.get("/admin/dedupe-listings")
@login_required
def dedupe_listings():
    """
    Finds published listings that are the same real-world place entered
    more than once (same name + same city, e.g. from re-importing the
    same business under a slightly different place_id). For each group of
    duplicates it keeps one "best" row (prefers one with a photo, then the
    most recently updated) and marks the rest status='duplicate' so they
    drop out of Discover/search but nothing is actually deleted.

    Query params:
      apply  - set to 1 to actually apply the changes. Without it, this is
               a dry run that just reports what it would do.
    """
    apply_changes = (request.args.get("apply") or "") == "1"

    rows = query_all(
        """
        SELECT id, name, city, address, photo_url, updated_at
        FROM listings
        WHERE status = 'published'
        """
    )

    def norm(s):
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())

    groups = {}
    for r in rows:
        key = (norm(r["name"]), norm(r["city"]) or norm(r["address"])[:24])
        groups.setdefault(key, []).append(r)

    def keeper_score(r):
        has_photo = 1 if (r.get("photo_url") or "").strip() else 0
        updated = r.get("updated_at")
        return (has_photo, updated or "")

    dupe_groups = []
    archived_ids = []

    for key, group in groups.items():
        if len(group) < 2:
            continue

        group_sorted = sorted(group, key=keeper_score, reverse=True)
        keeper = group_sorted[0]
        losers = group_sorted[1:]

        dupe_groups.append({
            "name": keeper["name"],
            "kept_id": keeper["id"],
            "archived_ids": [l["id"] for l in losers],
        })
        archived_ids.extend(l["id"] for l in losers)

    if apply_changes and archived_ids:
        for lid in archived_ids:
            execute(
                """
                UPDATE listings
                SET status = 'duplicate', updated_at = CURRENT_TIMESTAMP
                WHERE id = :id
                """,
                {"id": lid}
            )

    return jsonify({
        "applied": apply_changes,
        "duplicate_groups_found": len(dupe_groups),
        "listings_archived": len(archived_ids) if apply_changes else 0,
        "details": dupe_groups,
    })




@app.get("/admin/ai-jobs/<job_id>")
def ai_job_status(job_id):
    job = AI_JOBS.get(job_id)
    if not job:
        return jsonify({"error": "job not found"}), 404

    # (optional) cleanup old jobs
    # if time.time() - job["created_at"] > 3600: del AI_JOBS[job_id]

    return jsonify({
        "status": job["status"],
        "result": job["result"],
        "error": job["error"],
    })
    
    
    
@app.get("/ai-search")
def home():
    articles = query_all("""
        SELECT id, slug, title, description, updated_at, card_image_url
        FROM pages
        WHERE status = 'published'
        ORDER BY updated_at DESC, id DESC
        LIMIT 8
""")

    homepage_top_ads = get_active_ads("homepage_top", limit=1)
    homepage_inline_ads = get_active_ads("homepage_inline", limit=3)

    user_lists = []
    default_saved_list_id = None

    if current_user.is_authenticated:
        user_lists = SavedList.query.filter_by(
            user_id=current_user.id
        ).order_by(SavedList.title.asc()).all()

        first_list = user_lists[0] if user_lists else None
        default_saved_list_id = first_list.id if first_list else None

    return render_template(
    "directory_home.html",
    articles=articles,
    article_style="spotlight",
    homepage_top_ads=homepage_top_ads,
    homepage_inline_ads=homepage_inline_ads,
    default_saved_list_id=default_saved_list_id,
    user_lists=user_lists,
    mapbox_token=os.getenv("MAPBOX_TOKEN", ""),
)



from math import radians, sin, cos, sqrt, atan2

def haversine_miles(lat1, lng1, lat2, lng2):
    r = 3958.8  # Earth radius in miles

    dlat = radians(lat2 - lat1)
    dlng = radians(lng2 - lng1)

    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlng / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return r * c


def google_place_photo_uri(photo_name: str, max_width: int = 600):
    if not GOOGLE_MAPS_API_KEY or not photo_name:
        return None

    return (
        f"https://places.googleapis.com/v1/{photo_name}/media"
        f"?maxWidthPx={max_width}&key={GOOGLE_MAPS_API_KEY}"
    )

def google_places_text_search(query: str, lat: float = None, lng: float = None, limit: int = 10):
    if not GOOGLE_MAPS_API_KEY or not query:
        return []

    url = "https://places.googleapis.com/v1/places:searchText"

    has_location = lat is not None and lng is not None

    body = {
        "textQuery": query,
        "maxResultCount": max(1, min(int(limit or 10), 20))
    }

    if has_location:
        body["locationBias"] = {
            "circle": {
                "center": {
                    "latitude": float(lat),
                    "longitude": float(lng)
                },
                "radius": 12000.0
            }
        }

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
        "X-Goog-FieldMask": ",".join([
            "places.id",
            "places.displayName",
            "places.formattedAddress",
            "places.location",
            "places.primaryType",
            "places.rating",
            "places.userRatingCount",
            "places.googleMapsUri",
            "places.websiteUri",
            "places.photos"
        ])
    }

    print("[GOOGLE_PLACES_QUERY]", query, flush=True)
    print("[GOOGLE_PLACES_LOCATION]", lat, lng, flush=True)
    print("[GOOGLE_PLACES_BODY]", body, flush=True)
    print("[GOOGLE_API_REQUEST_BODY]", body, flush=True)

    try:
        r = requests.post(url, headers=headers, json=body, timeout=20)

        if not r.ok:
            print("[GOOGLE_PLACES_STATUS]", r.status_code, flush=True)
            print("[GOOGLE_PLACES_RESPONSE]", r.text, flush=True)
            return []

        data = r.json()

    except Exception as e:
        print("[GOOGLE_PLACES_ERROR]", str(e), flush=True)
        return []

    places = data.get("places") or []
    results = []

    for p in places:
        location = p.get("location") or {}
        display_name = p.get("displayName") or {}
        photos = p.get("photos") or []

        place_lat = location.get("latitude")
        place_lng = location.get("longitude")

        photo_name = None
        photo_url = None
        photo_urls = []
        photo_gallery = []

        for photo in photos[:5]:
            name = photo.get("name")
            if not name:
                continue

            photo_uri = google_place_photo_uri(name, max_width=1200)
            if not photo_uri:
                continue

            if not photo_name:
                photo_name = name

            if not photo_url:
                photo_url = google_place_photo_uri(name, max_width=600) or photo_uri

            photo_urls.append(photo_uri)
            photo_gallery.append({"url": photo_uri})

        item = {
            "source": "google",
            "badge": "Nearby result",
            "place_id": p.get("id"),
            "slug": None,
            "name": display_name.get("text") or "Unnamed place",
            "category": p.get("primaryType") or "",
            "city": "",
            "state": "",
            "address": p.get("formattedAddress") or "",
            "phone": None,
            "website": p.get("websiteUri") or p.get("googleMapsUri") or "",
            "google_maps_uri": p.get("googleMapsUri") or "",
            "description": None,
            "featured": 0,
            "latitude": place_lat,
            "longitude": place_lng,
            "rating": p.get("rating"),
            "review_count": p.get("userRatingCount"),
            "photo_name": photo_name,
            "photo_url": photo_url,
            "photo_urls": photo_urls,
            "photo_gallery": photo_gallery,
            "distance_miles": None,
        }

        if has_location and place_lat is not None and place_lng is not None:
            try:
                item["distance_miles"] = round(
                    haversine_miles(
                        float(lat),
                        float(lng),
                        float(place_lat),
                        float(place_lng)
                    ),
                    1
                )
            except Exception as e:
                print("[GOOGLE_PLACES_DISTANCE_ERROR]", str(e), flush=True)
                item["distance_miles"] = None

        results.append(item)

    if has_location:
        results = [
            r for r in results
            if r.get("distance_miles") is not None
            and r["distance_miles"] <= LOCAL_RADIUS_MILES
        ]

        results.sort(
            key=lambda x: (
                x["distance_miles"],
                x.get("name") or ""
            )
        )
    else:
        results.sort(key=lambda x: x.get("name") or "")

    print("[GOOGLE_PLACES_RESULTS_COUNT]", len(results), flush=True)

    return results



import hashlib
import json

def normalize_search_query(q: str) -> str:
    if not q:
        return ""

    q = q.lower().strip()

    replacements = {
        "near me": "",
        "nearby": "",
        "in my area": "",
        "around me": ""
    }

    for old, new in replacements.items():
        q = q.replace(old, new)

    return q.strip()




def detect_intent(q):
    q = (q or "").lower()

    if "coffee" in q or "cafe" in q:
        return "coffee_shop"
    if "bar" in q or "drink" in q:
        return "bar"
    if "restaurant" in q or "food" in q:
        return "restaurant"
    if "things to do" in q or "explore" in q:
        return "discover"

    return "general"



def build_ai_prompt(user_query, city, featured_results, nearby_results):
    return f"""
You are a helpful local guide.

The user asked: "{user_query}"
User city/location: {city or "unknown"}

Write a short, friendly recommendation in 3 to 5 sentences.
Keep it conversational and specific.
Mention 1 to 3 of the featured places if available.
Then mention that more nearby options are listed below.
Do not make up businesses that are not provided.

Featured places:
{featured_results}

Nearby places:
{nearby_results}
"""




def make_google_cache_key(query: str, lat: float = None, lng: float = None) -> str:
    raw = f"{query}|{lat}|{lng}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_google_cached_results(cache_key: str):
    row = query_one("""
        SELECT response_json
        FROM google_places_cache
        WHERE cache_key = ?
        LIMIT 1
    """, (cache_key,))

    if not row:
        return None

    try:
        return json.loads(row["response_json"])
    except Exception:
        return None
    
    
    



def save_google_cached_results(cache_key: str, results: list):
    execute("""
        INSERT INTO google_places_cache (cache_key, response_json, created_at)
        VALUES (?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(cache_key) DO UPDATE SET
            response_json = excluded.response_json,
            created_at = CURRENT_TIMESTAMP
    """, (cache_key, json.dumps(results)))


import math

LOCAL_RADIUS_MILES = 25


def haversine_miles(lat1, lon1, lat2, lon2):
    r = 3959.0  # Earth radius in miles

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return r * c


def filter_nearby_results(results, user_lat, user_lng, radius_miles=25):
    if user_lat is None or user_lng is None:
        return results

    nearby = []

    for item in results:
        lat = item.get("latitude")
        lng = item.get("longitude")

        if lat is None or lng is None:
            continue

        try:
            lat = float(lat)
            lng = float(lng)
        except (TypeError, ValueError):
            continue

        distance = haversine_miles(user_lat, user_lng, lat, lng)

        if distance <= radius_miles:
            item["distance_miles"] = round(distance, 1)
            nearby.append(item)

    nearby.sort(key=lambda x: x.get("distance_miles", 999999))
    return nearby


import re

def extract_city(query):
    patterns = [
        r"in ([a-zA-Z\s]+)",
        r"near ([a-zA-Z\s]+)"
    ]

    for pattern in patterns:
        match = re.search(pattern, query.lower())
        if match:
            return match.group(1).strip()

    return None



import requests

def geocode_city(city_name):
    try:
        url = "https://maps.googleapis.com/maps/api/geocode/json"
        params = {
            "address": city_name,
            "key": GOOGLE_MAPS_API_KEY
        }

        res = requests.get(url, params=params).json()

        if res["results"]:
            loc = res["results"][0]["geometry"]["location"]
            return {"lat": loc["lat"], "lng": loc["lng"]}

    except Exception as e:
        print("[GEOCODE_ERROR]", str(e), flush=True)

    return None


@app.get("/search")
def search():
    q_raw = (request.args.get("q") or "").strip()
    q = normalize_search_query(q_raw)

    # ✅ ADD THIS (Step 1: detect city)
    city_override = extract_city(q_raw)


    lat_raw = (request.args.get("lat") or "").strip()
    lng_raw = (request.args.get("lng") or "").strip()

    user_lat = None
    user_lng = None

    try:
        if lat_raw and lng_raw:
            user_lat = float(lat_raw)
            user_lng = float(lng_raw)
    except ValueError:
        user_lat = None
        user_lng = None

    has_user_location = user_lat is not None and user_lng is not None

    # ✅ ADD THIS (Step 2: override location BEFORE searches)
    if city_override:
        print("[CITY_OVERRIDE]", city_override, flush=True)

        geo = geocode_city(city_override)
        if geo:
            user_lat = geo["lat"]
            user_lng = geo["lng"]
            has_user_location = True

    print("[SEARCH_QUERY]", q_raw, flush=True)
    print("[SEARCH_NORMALIZED]", q, flush=True)
    print("[SEARCH_LAT_LNG]", user_lat, user_lng, flush=True)
    print("[FINAL_USER_LOCATION]", user_lat, user_lng, flush=True)

    internal_results = search_internal_listings(
        q=q,
        lat=user_lat if has_user_location else None,
        lng=user_lng if has_user_location else None,
        limit=30
    ) or []

    if has_user_location:
        internal_results = filter_nearby_results(
            internal_results,
            user_lat,
            user_lng,
            radius_miles=LOCAL_RADIUS_MILES
        )

    external_results = []

    if q:
        external_results = google_places_text_search(
            query=q,
            lat=user_lat if has_user_location else None,
            lng=user_lng if has_user_location else None,
            limit=25
        ) or []

    if has_user_location:
        external_results = filter_nearby_results(
            external_results,
            user_lat,
            user_lng,
            radius_miles=LOCAL_RADIUS_MILES
        )

    featured_results = [r for r in internal_results if r.get("featured")]
    nearby_results = [r for r in internal_results if not r.get("featured")]

    featured_results = featured_results[:3]
    nearby_results = nearby_results[:10]

    ai_answer = generate_local_answer(
        user_query=q_raw,
        featured_results=featured_results,
        nearby_results=nearby_results
    )

    map_results = []

    for l in internal_results:
        lat = l.get("latitude")
        lng = l.get("longitude")

        if lat is not None and lng is not None:
            map_results.append({
                "name": l.get("name"),
                "lat": lat,
                "lng": lng,
                "category": l.get("category"),
                "slug": l.get("slug"),
                "source": "internal",
                "distance_miles": l.get("distance_miles"),
            })

    for l in external_results:
        lat = l.get("latitude")
        lng = l.get("longitude")

        if lat is not None and lng is not None:
            map_results.append({
                "name": l.get("name"),
                "lat": lat,
                "lng": lng,
                "category": l.get("category"),
                "slug": None,
                "source": "google",
                "website": l.get("website"),
                "distance_miles": l.get("distance_miles"),
            })

    try:
        search_ads = get_active_ads("search_inline", limit=3)
    except Exception as e:
        print("[SEARCH_ADS_ERROR]", str(e), flush=True)
        search_ads = []

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return jsonify({
            "internal_results": internal_results,
            "external_results": external_results,
            "map_results": map_results,
            "user_lat": user_lat,
            "user_lng": user_lng,
        })

    return render_template(
        "search_results.html",
        query=q_raw,
        ai_answer=ai_answer,
        featured_results=featured_results,
        nearby_results=nearby_results,
        user_lat=user_lat,
        user_lng=user_lng,
        internal_results=internal_results,
        external_results=external_results,
        map_lat=user_lat,
        map_lng=user_lng,
        map_results=map_results,
        google_maps_api_key=GOOGLE_MAPS_API_KEY,
        search_ads=search_ads,
        local_radius_miles=LOCAL_RADIUS_MILES,
    )
    
    
def generate_local_answer(user_query, featured_results, nearby_results):
    if featured_results:
        names = [x.get("name") for x in featured_results[:2] if x.get("name")]
        if len(names) == 1:
            featured_text = names[0]
        else:
            featured_text = " and ".join(names)
        return (
            f"If you're looking for a good option, I’d start with {featured_text}. "
            f"These are strong featured picks based on your search. "
            f"I also included more nearby places below in case you want a few extra options."
        )

    if nearby_results:
        first_name = nearby_results[0].get("name", "a nearby place")
        return (
            f"A good place to start is {first_name}. "
            f"I also found a few more nearby options below so you can compare what’s closest and best for you."
        )
        
        

    return "I couldn’t find a strong local match yet, but try refining the city or category and I’ll suggest better nearby options."
    
    
import math

def haversine(lat1, lon1, lat2, lon2):
    R = 3959  # miles
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return R * c




@app.get("/listing-data/<slug>")
def listing_data(slug):
    listing = query_one(
        """
        SELECT *
        FROM listings
        WHERE slug = :slug
        LIMIT 1
        """,
        {"slug": slug}
    )

    if not listing:
        return {"error": "Not found"}, 404

    photos = []

    try:
        if listing.get("photo_urls_json"):
            photos = json.loads(listing["photo_urls_json"]) or []
    except Exception as e:
        print("[LISTING_DATA_PHOTO_JSON_ERROR]", str(e), flush=True)

    if listing.get("photo_url") and listing["photo_url"] not in photos:
        photos.insert(0, listing["photo_url"])

    print("[LISTING_DATA_SLUG]", slug, flush=True)
    print("[LISTING_DATA_PHOTOS_COUNT]", len(photos), flush=True)

    # Raised-so-far, same helper the Discover panel and the listing page
    # both already use, so all three places agree on this number.
    if listing.get("fundraising_goal_cents"):
        enrich_internal_results_with_donations([listing])

    # Most recent "Messages of support" -- the Discover panel's expanded
    # view shows these inline instead of sending the donor to the full
    # listing page just to read/leave one.
    messages = query_all(
        """
        SELECT author_name, body, created_at
        FROM listing_comments
        WHERE listing_id = :listing_id AND is_approved = 1
        ORDER BY created_at DESC
        LIMIT 20
        """,
        {"listing_id": listing.get("id")}
    ) or []

    return {
        "name": listing.get("name"),
        "category": listing.get("category"),
        "address": listing.get("address"),
        "phone": listing.get("phone"),
        "website": listing.get("website"),
        "photo_url": listing.get("photo_url"),
        "photos": photos,
        "description": listing.get("description") or "",
        "latitude": listing.get("latitude"),
        "longitude": listing.get("longitude"),
        "slug": listing.get("slug"),
        "goal_cents": listing.get("fundraising_goal_cents"),
        "raised_cents": listing.get("raised_cents", 0),
        "messages": messages,
    }
    

    

def _peanut_eats(category):
    """A place to eat or drink (where "not checked for peanut-free yet" is worth saying)."""
    from embed_maps import EAT_GROUPS, place_group
    return place_group(category) in EAT_GROUPS


def _peanut_month(value):
    """ "2026-11-24" -> "Nov 2026" for the peanut-free badge ("" when unknown)."""
    try:
        return datetime.strptime(str(value or "")[:7], "%Y-%m").strftime("%b %Y")
    except ValueError:
        return ""

@app.get("/listing/<slug>")
def listing_page(slug):
    listing = query_one(
        """
        SELECT *
        FROM listings
        WHERE slug = :slug
          AND status = 'published'
        """,
        {"slug": slug}
    )

    if not listing:
        abort(404)

    # Donation progress, for the same goal/raised progress bar the Discover
    # detail panel shows -- reuses that helper so the two never drift out of
    # sync on how "raised so far" is computed.
    if listing.get("fundraising_goal_cents"):
        enrich_internal_results_with_donations([listing])

    default_list_id = None
    if current_user.is_authenticated:
        default_list = SavedList.query.filter_by(user_id=current_user.id) \
            .order_by(SavedList.created_at.asc()) \
            .first()

        if not default_list:
            # slug is NOT NULL + unique on saved_list; the create_list() route
            # below generates one the same way -- this default-list shortcut
            # was missing it entirely, which crashed every first-time visit
            # to / and /listing/<slug> with a NotNullViolation on commit.
            default_slug = f"my-places-{current_user.id}"
            if SavedList.query.filter_by(slug=default_slug).first():
                default_slug = f"{default_slug}-{int(time.time())}"

            default_list = SavedList(
                user_id=current_user.id,
                title="My Places",
                description="Places I saved from Dony",
                slug=default_slug,
                is_public=False
            )
            db.session.add(default_list)
            db.session.commit()

        default_list_id = default_list.id

    related = query_all(
        """
        SELECT *
        FROM listings
        WHERE id != :id
          AND status = 'published'
          AND (
            category = :category
            OR city = :city
          )
        ORDER BY featured DESC, id DESC
        LIMIT 6
        """,
        {
            "id": listing.get("id"),
            "category": listing.get("category") or "",
            "city": listing.get("city") or ""
        }
    ) or []

    comments = query_all(
        """
        SELECT *
        FROM listing_comments
        WHERE listing_id = :listing_id
        ORDER BY created_at DESC
        """,
        {"listing_id": listing.get("id")}
    ) or []

    rating_summary = {
        "comment_count": 0,
        "avg_rating": 0
    }

    try:
        rating_summary = query_one(
            """
            SELECT
                COUNT(*) AS comment_count,
                COALESCE(ROUND(AVG(NULLIF(rating, 0))::numeric, 1), 0) AS avg_rating
            FROM listing_comments
            WHERE listing_id = :listing_id
            """,
            {"listing_id": listing.get("id")}
        ) or rating_summary
    except Exception as e:
        print("[LISTING_RATING_SUMMARY_ERROR]", str(e), flush=True)

    listing_photos = []

    try:
        if listing.get("photo_urls_json"):
            listing_photos = json.loads(listing["photo_urls_json"]) or []
    except Exception as e:
        print("[LISTING_PHOTO_JSON_ERROR]", str(e), flush=True)

    if not listing_photos and listing.get("photo_url"):
        listing_photos = [listing["photo_url"]]

    goal_cents = listing.get("fundraising_goal_cents") or 0
    raised_cents = listing.get("raised_cents") or 0
    donation_progress_percent = min(100, round((raised_cents / goal_cents) * 100)) if goal_cents > 0 else 0

    return render_template(
        "listing_page.html",
        listing=listing,
        related=related,
        comments=comments,
        listing_photos=listing_photos,
        rating_summary=rating_summary,
        default_list_id=default_list_id,
        donation_progress_percent=donation_progress_percent,
        curator_name=(os.environ.get("CURATOR_NAME") or "Danny").strip()[:40] or "Danny",
        peanut_month=_peanut_month(listing.get("peanut_checked")),
        peanut_walkers_month=_peanut_month(listing.get("peanut_walkers_at")),
        peanut_eats=_peanut_eats(listing.get("category")),
        mapbox_token=os.environ.get("MAPBOX_TOKEN"),
        mapbox_style_url=os.environ.get(
            "MAPBOX_STYLE_URL",
            "mapbox://styles/mapbox/light-v11"
        ),
    )
    
    
    
    
    
    
  # =============================================================
#  ADD THESE ROUTES TO cms_app.py
#
#  1. GET  /api/places/<place_id>/reviews  — fetches reviews + rating summary
#  2. POST /reviews/create                 — submits a new review
#
#  These power the place detail popup sheet.
#  Place them near your existing listing_comments routes.
# =============================================================


# ------------------------------------------------------------------
# GET /api/places/<place_id>/reviews
#
# Called by the popup JS to load ratings + reviews for any place.
# Works for both internal listings (looked up by slug or place_id)
# and external Google results (looked up by Google place_id).
#
# Returns JSON:
# {
#   "average_rating": 4.2,
#   "total_reviews": 38,
#   "breakdown": {"5": 52, "4": 28, "3": 12, "2": 5, "1": 3},
#   "reviews": [
#     {
#       "user_name": "Jane D.",
#       "rating": 5,
#       "body": "Great spot!",
#       "created_at_relative": "2 days ago"
#     }
#   ]
# }
# ------------------------------------------------------------------

from datetime import datetime, timezone

def relative_time(dt_value):
    """
    Convert a datetime or ISO string to a human-readable relative string.
    e.g. '2 days ago', '1 week ago', 'just now'
    """
    if not dt_value:
        return ""

    if isinstance(dt_value, str):
        try:
            # Handle both 'Z' suffix and offset-naive strings
            dt_value = dt_value.replace("Z", "+00:00")
            dt_value = datetime.fromisoformat(dt_value)
        except Exception:
            return ""

    # Make both offset-aware for comparison
    now = datetime.now(timezone.utc)
    if dt_value.tzinfo is None:
        dt_value = dt_value.replace(tzinfo=timezone.utc)

    diff = now - dt_value
    seconds = int(diff.total_seconds())

    if seconds < 60:
        return "just now"
    if seconds < 3600:
        mins = seconds // 60
        return f"{mins} minute{'s' if mins != 1 else ''} ago"
    if seconds < 86400:
        hours = seconds // 3600
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    if seconds < 604800:
        days = seconds // 86400
        return f"{days} day{'s' if days != 1 else ''} ago"
    if seconds < 2592000:
        weeks = seconds // 604800
        return f"{weeks} week{'s' if weeks != 1 else ''} ago"
    if seconds < 31536000:
        months = seconds // 2592000
        return f"{months} month{'s' if months != 1 else ''} ago"

    years = seconds // 31536000
    return f"{years} year{'s' if years != 1 else ''} ago"


@app.get("/api/places/<place_identifier>/reviews")
def api_place_reviews(place_identifier):
    """
    place_identifier can be:
      - A numeric listing id            e.g. "42"
      - A listing slug                  e.g. "cultivar-coffee"
      - A Google place_id               e.g. "ChIJN1t_tDeuEmsRUsoyG83frY4"

    Resolution order:
      1. Try numeric id
      2. Try place_id column (covers Google-imported listings)
      3. Try slug
    """
    listing = None

    # 1. Numeric id
    if place_identifier.isdigit():
        listing = query_one(
            "SELECT id, name FROM listings WHERE id = :id AND status = 'published'",
            {"id": int(place_identifier)}
        )

    # 2. Google place_id or internal place_id column
    if not listing:
        listing = query_one(
            "SELECT id, name FROM listings WHERE place_id = :pid AND status = 'published'",
            {"pid": place_identifier}
        )

    # 3. Slug
    if not listing:
        listing = query_one(
            "SELECT id, name FROM listings WHERE slug = :slug AND status = 'published'",
            {"slug": place_identifier}
        )

    if not listing:
        # Return empty structure — the popup handles "no reviews yet" gracefully
        return jsonify({
            "average_rating": None,
            "total_reviews": 0,
            "breakdown": {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0},
            "reviews": []
        })

    listing_id = listing["id"]

    # ── Rating summary ──────────────────────────────────────────
    summary = query_one(
        """
        SELECT
            COUNT(*)                                    AS total_reviews,
            COALESCE(
                ROUND(AVG(NULLIF(rating, 0))::numeric, 1),
                0
            )                                           AS average_rating
        FROM listing_comments
        WHERE listing_id = :listing_id
          AND is_approved = 1
        """,
        {"listing_id": listing_id}
    ) or {"total_reviews": 0, "average_rating": 0}

    # ── Star breakdown (returns % weight for the bar chart) ─────
    breakdown_rows = query_all(
        """
        SELECT
            rating,
            COUNT(*) AS count
        FROM listing_comments
        WHERE listing_id = :listing_id
          AND is_approved = 1
          AND rating BETWEEN 1 AND 5
        GROUP BY rating
        """,
        {"listing_id": listing_id}
    )

    total = int(summary["total_reviews"]) or 1  # avoid div-by-zero
    breakdown = {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0}

    for row in breakdown_rows:
        star = str(int(row["rating"]))
        if star in breakdown:
            # Store as percentage (0-100) for the CSS bar widths
            breakdown[star] = round((int(row["count"]) / total) * 100)

    # ── Individual reviews ───────────────────────────────────────
    raw_reviews = query_all(
        """
        SELECT
            author_name,
            rating,
            body,
            created_at
        FROM listing_comments
        WHERE listing_id = :listing_id
          AND is_approved = 1
        ORDER BY id DESC
        LIMIT 20
        """,
        {"listing_id": listing_id}
    )

    reviews = [
        {
            "user_name": r["author_name"] or "Anonymous",
            "rating": int(r["rating"] or 0),
            "body": r["body"] or "",
            "created_at_relative": relative_time(r.get("created_at"))
        }
        for r in raw_reviews
    ]

    return jsonify({
        "average_rating": float(summary["average_rating"]),
        "total_reviews": int(summary["total_reviews"]),
        "breakdown": breakdown,
        "reviews": reviews
    })


# ------------------------------------------------------------------
# GET /api/places/<place_id>/google-reviews
#
# Google's OWN reviews for a place (separate from listing_comments, which
# are reviews written by our own users). Fetched live from the Places API
# every time -- Google's terms only allow caching review content briefly,
# so rather than storing it in Postgres this keeps a short in-memory cache
# just long enough to avoid re-fetching the same popular place on every
# single pageview.
# ------------------------------------------------------------------

_google_reviews_cache = {}  # place_id -> (fetched_at_epoch, reviews_list)
GOOGLE_REVIEWS_CACHE_TTL_SECONDS = 600  # 10 minutes


def get_google_place_reviews(place_id):
    """Up to 5 of Google's own reviews for a place_id, freshly fetched from
    the Places API (New) `reviews` field."""
    if not place_id or not GOOGLE_MAPS_API_KEY:
        return []

    cached = _google_reviews_cache.get(place_id)
    if cached and (time.time() - cached[0]) < GOOGLE_REVIEWS_CACHE_TTL_SECONDS:
        return cached[1]

    try:
        url = f"https://places.googleapis.com/v1/places/{place_id}"
        headers = {
            "X-Goog-Api-Key": GOOGLE_MAPS_API_KEY,
            "X-Goog-FieldMask": "reviews"
        }
        r = requests.get(url, headers=headers, timeout=15)

        if not r.ok:
            print("[GOOGLE_REVIEWS_STATUS]", place_id, r.status_code, r.text, flush=True)
            return []

        data = r.json()

    except Exception as e:
        print("[GOOGLE_REVIEWS_ERROR]", place_id, str(e), flush=True)
        return []

    raw_reviews = data.get("reviews") or []
    reviews = []

    for rv in raw_reviews[:5]:
        author_attribution = rv.get("authorAttribution") or {}
        text_obj = rv.get("text") or {}
        reviews.append({
            "author_name": author_attribution.get("displayName") or "Google user",
            "author_photo_url": author_attribution.get("photoUri") or "",
            "rating": rv.get("rating"),
            "text": text_obj.get("text") or "",
            "relative_time": rv.get("relativePublishTimeDescription") or ""
        })

    _google_reviews_cache[place_id] = (time.time(), reviews)
    return reviews


@app.get("/api/places/<place_identifier>/google-reviews")
def api_place_google_reviews(place_identifier):
    """
    place_identifier resolution matches /api/places/<id>/reviews above:
    numeric listing id, Google place_id, or slug.
    """
    listing = None

    if place_identifier.isdigit():
        listing = query_one(
            "SELECT id, place_id FROM listings WHERE id = :id AND status = 'published'",
            {"id": int(place_identifier)}
        )

    if not listing:
        listing = query_one(
            "SELECT id, place_id FROM listings WHERE place_id = :pid AND status = 'published'",
            {"pid": place_identifier}
        )

    if not listing:
        listing = query_one(
            "SELECT id, place_id FROM listings WHERE slug = :slug AND status = 'published'",
            {"slug": place_identifier}
        )

    if not listing or not listing.get("place_id"):
        return jsonify({"reviews": []})

    reviews = get_google_place_reviews(listing["place_id"])
    return jsonify({"reviews": reviews})


# ------------------------------------------------------------------
# POST /reviews/create
#
# Submits a new review from the popup write-a-review form.
# Accepts both form-encoded and JSON bodies so it works with
# the fetch() call in the popup JS.
#
# Required fields: place_id, rating, body
# Optional: author_name (falls back to logged-in user's name/email)
# ------------------------------------------------------------------

@app.post("/reviews/create")
def create_review():
    # Accept both JSON and form-encoded payloads
    if request.is_json:
        data = request.get_json(silent=True) or {}
    else:
        data = request.form

    place_identifier = (data.get("place_id") or "").strip()
    body             = (data.get("body") or "").strip()

    try:
        rating = int(data.get("rating") or 0)
    except (ValueError, TypeError):
        rating = 0

    # ── Validation ───────────────────────────────────────────────
    if not place_identifier:
        return jsonify({"error": "place_id is required."}), 400
    if not body:
        return jsonify({"error": "Review body is required."}), 400
    if not (1 <= rating <= 5):
        return jsonify({"error": "Rating must be between 1 and 5."}), 400

    # ── Resolve listing id (same order as the GET route) ─────────
    listing = None

    if place_identifier.isdigit():
        listing = query_one(
            "SELECT id FROM listings WHERE id = :id AND status = 'published'",
            {"id": int(place_identifier)}
        )

    if not listing:
        listing = query_one(
            "SELECT id FROM listings WHERE place_id = :pid AND status = 'published'",
            {"pid": place_identifier}
        )

    if not listing:
        listing = query_one(
            "SELECT id FROM listings WHERE slug = :slug AND status = 'published'",
            {"slug": place_identifier}
        )

    # ── If no internal listing exists yet, auto-import it ────────
    # (handles the case where the popup is showing a pure Google result
    #  that hasn't been imported into your listings table yet)
    if not listing and place_identifier.startswith("Ch"):
        # Looks like a Google place_id — redirect to your importer
        try:
            import_url = url_for(
                "import_google_place",
                place_id=place_identifier,
                _external=False
            )
            # Fire-and-forget: import runs synchronously but we
            # don't block the review on it
            with app.test_client() as c:
                c.get(import_url)
        except Exception as import_err:
            print("[REVIEW_AUTO_IMPORT_ERROR]", str(import_err), flush=True)

        # Try again after import attempt
        listing = query_one(
            "SELECT id FROM listings WHERE place_id = :pid AND status = 'published'",
            {"pid": place_identifier}
        )

    if not listing:
        return jsonify({"error": "Place not found."}), 404

    listing_id = listing["id"]

    # ── Author name ───────────────────────────────────────────────
    if current_user.is_authenticated:
        author_name = (
            getattr(current_user, "name", None)
            or current_user.email.split("@")[0]
        ).strip()
        author_email = current_user.email
    else:
        author_name  = (data.get("author_name") or "Anonymous").strip()
        author_email = (data.get("author_email") or "").strip()

    # ── Rate limiting: one review per user per listing ────────────
    if current_user.is_authenticated:
        existing = query_one(
            """
            SELECT id
            FROM listing_comments
            WHERE listing_id  = :listing_id
              AND author_email = :email
            LIMIT 1
            """,
            {"listing_id": listing_id, "email": author_email}
        )
        if existing:
            return jsonify({"error": "You have already reviewed this place."}), 409

    # ── Insert ────────────────────────────────────────────────────
    execute(
        """
        INSERT INTO listing_comments (
            listing_id,
            author_name,
            author_email,
            body,
            rating,
            is_approved,
            created_at
        )
        VALUES (
            :listing_id,
            :author_name,
            :author_email,
            :body,
            :rating,
            1,
            CURRENT_TIMESTAMP
        )
        """,
        {
            "listing_id":   listing_id,
            "author_name":  author_name,
            "author_email": author_email,
            "body":         body,
            "rating":       rating,
        }
    )

    return jsonify({"ok": True, "message": "Review submitted. Thank you!"})


# ------------------------------------------------------------------
# ALSO: update your /ai-chat response to include review data
#
# In google_places_text_search(), the item dict already has:
#   "rating":       p.get("rating"),        <- Google's rating
#   "review_count": p.get("userRatingCount"),
#
# For INTERNAL results in search_internal_listings(), add this
# enrichment step so popup cards show real review counts.
# Call this function after fetching internal results:
# ------------------------------------------------------------------

def enrich_internal_results_with_ratings(results: list) -> list:
    """
    For each internal listing result, attach its average rating
    and review count from listing_comments.
    Call this before returning internal results from /ai-chat.

    Usage in ai_chat():
        internal_results = enrich_internal_results_with_ratings(internal_results)
    """
    if not results:
        return results

    ids = [r["id"] for r in results if r.get("id")]
    if not ids:
        return results

    # Build a parameterized IN clause
    placeholders = ", ".join(f":id_{i}" for i in range(len(ids)))
    params = {f"id_{i}": id_val for i, id_val in enumerate(ids)}

    ratings = query_all(
        f"""
        SELECT
            listing_id,
            COUNT(*)                                    AS review_count,
            COALESCE(
                ROUND(AVG(NULLIF(rating, 0))::numeric, 1),
                0
            )                                           AS avg_rating
        FROM listing_comments
        WHERE listing_id IN ({placeholders})
          AND is_approved = 1
        GROUP BY listing_id
        """,
        params
    )

    rating_map = {
        row["listing_id"]: {
            "rating":       float(row["avg_rating"]),
            "review_count": int(row["review_count"])
        }
        for row in ratings
    }

    for result in results:
        lid = result.get("id")
        if lid and lid in rating_map:
            result["rating"]       = rating_map[lid]["rating"]
            result["review_count"] = rating_map[lid]["review_count"]
        elif result.get("google_rating"):
            # No reviews from our own users yet -- most listings right after
            # import -- so fall back to the rating Google already has for
            # this business rather than showing nothing.
            result["rating"]       = float(result["google_rating"])
            result["review_count"] = int(result.get("google_rating_count") or 0)
        else:
            # Keep None so the popup knows there are no reviews yet
            result.setdefault("rating", None)
            result.setdefault("review_count", 0)

    return results


def enrich_internal_results_with_donations(results: list) -> list:
    """
    For each internal listing result, attach how much it has raised so far
    ("raised_cents"), summed from succeeded Donation rows for that listing.
    Pairs with each listing's own fundraising_goal_cents (already in the
    SELECT from search_internal_listings) so the Discover detail panel can
    render a progress bar without a second round trip.

    Usage in api_discover_nearby():
        results = enrich_internal_results_with_donations(results)
    """
    if not results:
        return results

    ids = [r["id"] for r in results if r.get("id")]
    if not ids:
        return results

    placeholders = ", ".join(f":id_{i}" for i in range(len(ids)))
    params = {f"id_{i}": id_val for i, id_val in enumerate(ids)}

    totals = query_all(
        f"""
        SELECT
            listing_id,
            COALESCE(SUM(amount_cents), 0) AS raised_cents
        FROM donation
        WHERE listing_id IN ({placeholders})
          AND status = 'succeeded'
        GROUP BY listing_id
        """,
        params
    )

    raised_map = {
        row["listing_id"]: int(row["raised_cents"] or 0)
        for row in totals
    }

    for result in results:
        lid = result.get("id")
        result["raised_cents"] = raised_map.get(lid, 0)

    return results


# ─────────────────────────────────────────────
# FRIENDSHIP MODEL
# Add this near your other model definitions
# (wherever User, SavedList, etc. are defined)
# ─────────────────────────────────────────────




class Friendship(db.Model):
    __tablename__ = 'friendships'
 
    id           = db.Column(db.Integer, primary_key=True)
    requester_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    addressee_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    status       = db.Column(db.String(20), default='pending', nullable=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)
 
    requester = db.relationship('User', foreign_keys=[requester_id], backref='sent_requests')
    addressee = db.relationship('User', foreign_keys=[addressee_id], backref='received_requests')
 
    __table_args__ = (
        db.UniqueConstraint('requester_id', 'addressee_id', name='uq_friendship'),
    )
    
  
  
  
@app.route('/check-username')
def check_username():
    username = request.args.get('u', '').strip().lower()
    import re
    if not username:
        return jsonify({'available': False, 'error': 'Enter a username'})
    if len(username) < 3:
        return jsonify({'available': False, 'error': 'At least 3 characters'})
    if len(username) > 30:
        return jsonify({'available': False, 'error': 'Max 30 characters'})
    if not re.match(r'^[a-z0-9_]+$', username):
        return jsonify({'available': False, 'error': 'Letters, numbers, underscores only'})
    taken = User.query.filter(
        db.func.lower(User.username) == username,
        User.id != (current_user.id if current_user.is_authenticated else -1)
    ).first()
    if taken:
        return jsonify({'available': False, 'error': 'Username already taken'})
    return jsonify({'available': True})
  
  
  
  
  
    
  # Search users to add as friends
@app.route('/friends/search')
@login_required
def friends_search():
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
 
    uid = current_user.id
 
    search_filters = [
        db.or_(
            User.name.ilike(f'%{q}%'),
            User.email.ilike(f'%{q}%'),
            *([User.username.ilike(f'%{q}%')] if hasattr(User, 'username') else [])
        ),
        User.id != uid
    ]
 
    results = User.query.filter(*search_filters).limit(10).all()
 
    def get_friendship_info(other_id):
        f = Friendship.query.filter(
            db.or_(
                db.and_(Friendship.requester_id == uid,      Friendship.addressee_id == other_id),
                db.and_(Friendship.requester_id == other_id, Friendship.addressee_id == uid)
            )
        ).first()
        if not f:                      return 'none', None
        if f.status == 'accepted':     return 'friends', f.id
        if f.requester_id == uid:      return 'pending_out', f.id
        return 'pending_in', f.id
 
    output = []
    for u in results:
        status, fid = get_friendship_info(u.id)
        output.append({
            'id':            u.id,
            'name':          u.name or u.email.split('@')[0],
            'username':      getattr(u, 'username', None) or u.email.split('@')[0],
            'email':         u.email,
            'photo':         getattr(u, 'profile_image_url', None),
            'status':        status,
            'friendship_id': fid,
        })
    return jsonify(output)

# Send a friend request
@app.route('/friends/request', methods=['POST'])
@login_required
def friends_request():
    addressee_id = request.json.get('user_id')
    existing = Friendship.query.filter_by(
        requester_id=current_user.id, addressee_id=addressee_id
    ).first()
    if existing:
        return jsonify({'error': 'Already sent'}), 400
    f = Friendship(requester_id=current_user.id, addressee_id=addressee_id)
    db.session.add(f)
    db.session.commit()
    return jsonify({'ok': True})

# Accept or decline
@app.route('/friends/respond', methods=['POST'])
@login_required
def friends_respond():
    friendship_id = request.json.get('friendship_id')
    action = request.json.get('action')  # 'accept' or 'decline'
    f = Friendship.query.get(friendship_id)
    if f.addressee_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    if action == 'accept':
        f.status = 'accepted'
        db.session.commit()
    else:
        db.session.delete(f)
        db.session.commit()
    return jsonify({'ok': True})

# List all accepted friends
@app.route('/friends')
@login_required
def friends_list():
    uid = current_user.id
 
    accepted = Friendship.query.filter(
        db.or_(
            Friendship.requester_id == uid,
            Friendship.addressee_id == uid
        ),
        Friendship.status == 'accepted'
    ).all()
 
    pending_in = Friendship.query.filter_by(
        addressee_id=uid, status='pending'
    ).all()
 
    pending_out = Friendship.query.filter_by(
        requester_id=uid, status='pending'
    ).all()
 
    def serialize(f):
        other = f.addressee if f.requester_id == uid else f.requester
        return {
            'friendship_id':   f.id,
            'status':          f.status,
            'user_id':         other.id,
            'name':            other.name or other.email.split('@')[0],
            'username':        getattr(other, 'username', None) or other.email.split('@')[0],
            'email':           other.email,
            'photo_url':       getattr(other, 'profile_image_url', None),
            'initiated_by_me': f.requester_id == uid,
        }
 
    return jsonify({
        'friends':     [serialize(f) for f in accepted],
        'pending_in':  [serialize(f) for f in pending_in],
        'pending_out': [serialize(f) for f in pending_out],
    })
    
    
  
  
  
@app.route('/profile/<int:user_id>')
@login_required
def view_profile(user_id):
    profile_user = User.query.get_or_404(user_id)
    lists = SavedList.query.filter_by(
        user_id=user_id, is_public=True
    ).order_by(SavedList.created_at.desc()).all()

    # Check friendship status
    uid = current_user.id
    friendship = Friendship.query.filter(
        db.or_(
            db.and_(Friendship.requester_id == uid,      Friendship.addressee_id == user_id),
            db.and_(Friendship.requester_id == user_id,  Friendship.addressee_id == uid)
        )
    ).first()

    is_friend     = friendship and friendship.status == 'accepted'
    pending_out   = friendship and friendship.status == 'pending' and friendship.requester_id == uid
    friendship_id = friendship.id if friendship else None

    return render_template('profile.html',
        profile_user = profile_user,
        lists        = lists,
        is_friend    = is_friend,
        pending_out  = pending_out,
        friendship_id = friendship_id,
    )
  
  
    
    
    

# Get pending incoming requests
@app.route('/friends/requests')
@login_required
def friends_requests():
    uid     = current_user.id
    pending = Friendship.query.filter_by(
        addressee_id=uid, status='pending'
    ).all()
    return jsonify([{
        'friendship_id': f.id,
        'user_id':       f.requester.id,
        'name':          f.requester.name or f.requester.email.split('@')[0],
        'username':      getattr(f.requester, 'username', None) or f.requester.email.split('@')[0],
        'email':         f.requester.email,
        'photo_url':     getattr(f.requester, 'profile_image_url', None),
    } for f in pending])

@app.route('/lists/share/friend', methods=['POST'])
@login_required
def share_list_to_friend():
    data      = request.get_json(silent=True) or {}
    list_id   = data.get('list_id')
    friend_id = data.get('friend_id')
 
    if not list_id or not friend_id:
        return jsonify({'error': 'Missing list_id or friend_id'}), 400
 
    execute("""
        INSERT INTO shared_lists (list_id, sender_id, recipient_id, status)
        VALUES (:list_id, :sender_id, :recipient_id, 'pending')
        ON CONFLICT (list_id, sender_id, recipient_id) DO NOTHING
    """, {
        'list_id':      int(list_id),
        'sender_id':    current_user.id,
        'recipient_id': int(friend_id),
    })
    return jsonify({'ok': True})






@app.route('/friends/remove', methods=['POST'])
@login_required
def friends_remove():
    data    = request.get_json(silent=True) or {}
    user_id = int(data.get('user_id', 0))
    uid     = current_user.id

    f = Friendship.query.filter(
        db.or_(
            db.and_(Friendship.requester_id == uid,     Friendship.addressee_id == user_id),
            db.and_(Friendship.requester_id == user_id, Friendship.addressee_id == uid)
        )
    ).first()

    if not f:
        return jsonify({'error': 'Not found'}), 404

    db.session.delete(f)
    db.session.commit()
    return jsonify({'ok': True}) 
    
    
    
    
    
@app.route("/privacy")
def privacy_policy():
    return render_template("privacy.html")

    
    
    
    
def reverse_geocode_city(lat, lng):
    """Turn a lat/lng pair into a city name using Google's Geocoding API.
    Used to auto-select which city's directory Discover shows."""
    if not GOOGLE_MAPS_API_KEY or lat is None or lng is None:
        return None

    url = "https://maps.googleapis.com/maps/api/geocode/json"
    params = {
        "latlng": f"{lat},{lng}",
        "key": GOOGLE_MAPS_API_KEY,
        "language": "en",
    }

    try:
        r = requests.get(url, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()

        print("[REVERSE_GEOCODE_CITY_RESPONSE_STATUS]", data.get("status"), flush=True)

        if data.get("status") != "OK":
            return None

        results = data.get("results", []) or []

        # Prefer an exact "locality" component (this is what Google calls a
        # city). Some countries don't use "locality" for their cities, so
        # fall back to postal_town / admin_area_level_2 if needed.
        for result in results:
            for comp in result.get("address_components", []) or []:
                if "locality" in (comp.get("types") or []):
                    return comp.get("long_name")

        for result in results:
            for comp in result.get("address_components", []) or []:
                types = comp.get("types") or []
                if "postal_town" in types or "administrative_area_level_2" in types:
                    return comp.get("long_name")

        return None

    except Exception as e:
        print("[REVERSE_GEOCODE_CITY_ERROR]", str(e), flush=True)
        return None


@app.route("/api/reverse-geocode-city")
def api_reverse_geocode_city():
    """Given ?lat=&lng=, return {"city": "..."} so the client can switch
    the Discover directory to wherever the person currently is."""
    try:
        lat = float(request.args.get("lat"))
        lng = float(request.args.get("lng"))
    except (TypeError, ValueError):
        return jsonify({"city": None}), 400

    city = reverse_geocode_city(lat, lng)
    return jsonify({"city": city})


@app.route("/api/listings/search")
def api_listings_search():
    """Lightweight typeahead for the feed compose form: search published
    listings by name/category/city so a post can be linked to a real
    establishment."""
    q = (request.args.get("q") or "").strip()
    if len(q) < 2:
        return jsonify({"results": []})

    results = search_internal_listings(q=q, limit=8)

    return jsonify({
        "results": [
            {
                "id": r.get("id"),
                "name": r.get("name"),
                "slug": r.get("slug"),
                "city": r.get("city"),
                "category": r.get("category"),
                "photo_url": r.get("photo_url"),
            }
            for r in results[:8]
        ]
    })


PAGE_SIZE_FEED_NEARBY = 20


@app.route("/api/feed/nearby")
def api_feed_nearby():
    """Recent public feed posts for a given city — powers the home page's
    "Nearby right now" feed (replaces the old globe hero). Reuses the same
    post shape as /feed so the client can render them the same way.

    Cursor-paginated: pass ?before_id=<id of the oldest post already shown>
    to fetch the next page (older posts). Fetches one extra row to know
    whether there's more without a separate COUNT query."""
    city = (request.args.get("city") or "").strip()
    if not city:
        return jsonify({"posts": [], "city": None, "has_more": False})

    before_id = request.args.get("before_id", type=int)
    viewer_id = current_user.id if current_user.is_authenticated else -1

    posts = query_all("""
        SELECT
            p.*,
            COALESCE(NULLIF(u.name, ''), u.email, 'User') AS user_name,
            u.profile_image_url AS user_photo,
            l.name AS listing_name,
            l.slug AS listing_slug,
            l.category AS listing_category,
            (
                SELECT COUNT(*)
                FROM feed_post_likes
                WHERE post_id = p.id
            ) AS like_count,
            (
                SELECT COUNT(*)
                FROM feed_post_comments
                WHERE post_id = p.id
            ) AS comment_count,
            EXISTS(
                SELECT 1
                FROM feed_post_likes
                WHERE post_id = p.id AND user_id = :viewer_id
            ) AS liked_by_me
        FROM feed_posts p
        LEFT JOIN "user" u
            ON u.id = p.user_id
        LEFT JOIN listings l
            ON l.id = p.listing_id
        WHERE p.is_public = 1
          AND LOWER(COALESCE(p.city, '')) = LOWER(:city)
          AND (:before_id IS NULL OR p.id < :before_id)
        ORDER BY p.id DESC
        LIMIT :limit
    """, {
        "city": city,
        "viewer_id": viewer_id,
        "before_id": before_id,
        "limit": PAGE_SIZE_FEED_NEARBY + 1
    })

    has_more = len(posts) > PAGE_SIZE_FEED_NEARBY
    posts = posts[:PAGE_SIZE_FEED_NEARBY]

    friend_ids = set()
    if current_user.is_authenticated:
        accepted = Friendship.query.filter(
            db.or_(
                Friendship.requester_id == current_user.id,
                Friendship.addressee_id == current_user.id
            ),
            Friendship.status == 'accepted'
        ).all()
        for f in accepted:
            friend_ids.add(
                f.addressee_id if f.requester_id == current_user.id else f.requester_id
            )

    for post in posts:
        post["is_friend"] = post.get("user_id") in friend_ids
        post["time_ago"] = relative_time(post.get("created_at"))
        gallery = query_all(
            "SELECT image_url FROM feed_post_images WHERE post_id = :post_id ORDER BY position ASC",
            {"post_id": post["id"]}
        )
        post["images"] = [row["image_url"] for row in gallery] or (
            [post["image_url"]] if post.get("image_url") else []
        )

    return jsonify({
        "posts": posts,
        "city": city,
        "has_more": has_more,
        "next_before_id": posts[-1]["id"] if posts and has_more else None
    })


def get_user_chat_history_text(user_id, max_messages: int = 40, max_chars: int = 2500) -> str:
    """Pulls a user's recent AI-chat messages (across all their conversations)
    so Discover's personalization step can ground picks in what they've
    actually told the AI chat they want — not just distance."""
    if not user_id:
        return ""

    rows = query_all(
        """
        SELECT cm.role, cm.content
        FROM conversation_messages cm
        JOIN conversations c ON c.id = cm.conversation_id
        WHERE c.user_id = :user_id
        ORDER BY cm.id DESC
        LIMIT :limit
        """,
        {"user_id": user_id, "limit": max_messages}
    )
    rows = rows_to_dicts(rows)
    rows.reverse()

    lines = []
    for row in rows:
        role = row.get("role") or "user"
        content = (row.get("content") or "").strip()
        if not content:
            continue
        lines.append(f"{role}: {content}")

    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[-max_chars:]
    return text


def get_user_profile_text(user) -> str:
    """Builds a short readable summary of a user's ONBOARDING preferences —
    favorite categories, budget style, stated intent, home city — captured
    at signup but (until now) never actually fed into any recommendation
    prompt. This is a stable baseline signal, unlike chat history, which
    rolls off as it ages."""
    if not user or not getattr(user, "is_authenticated", False):
        return ""

    bits = []

    try:
        categories = json.loads(user.favorite_categories) if user.favorite_categories else []
    except (ValueError, TypeError):
        categories = []
    if categories:
        bits.append(f"Favorite categories: {', '.join(categories)}")

    if user.budget_style:
        bits.append(f"Budget style: {user.budget_style}")

    if user.intent_type:
        bits.append(f"Primary use case: {user.intent_type}")

    if user.home_city:
        bits.append(f"Home city: {user.home_city}")

    return "\n".join(bits)


NEARBY_PERSONALIZATION_FORMAT = {
    "type": "json_schema",
    "name": "nearby_personalization",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["picks"],
        "properties": {
            "picks": {
                "type": "array",
                "maxItems": 6,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id", "reason"],
                    "properties": {
                        "id": {"type": "integer"},
                        "reason": {
                            "type": "string",
                            "description": "Short (under 12 words), specific reason grounded in what the user has said, e.g. 'You've mentioned wanting quiet coffee spots'."
                        }
                    }
                }
            }
        }
    }
}


def personalize_nearby_places(history_text: str, candidates: list, profile_text: str = "") -> dict:
    """LLM call: given a user's real AI-chat history, their stated account
    preferences (favorite categories, budget style, intent, home city from
    onboarding), and a list of real nearby places, picks a handful worth
    featuring as 'Picked for you' with a short grounded reason each. Only
    ever chooses ids we hand it — never invents a place. Returns
    {listing_id: reason}."""
    if not history_text and not profile_text:
        return {}
    if not candidates:
        return {}

    candidate_lines = []
    for c in candidates[:30]:
        if c.get("id") is None:
            continue
        bits = [f"id={c['id']}", c.get("name") or "Unnamed"]
        if c.get("category"):
            bits.append(f"category={c['category']}")
        if c.get("distance_miles") is not None:
            bits.append(f"{c['distance_miles']} mi away")
        if c.get("rating"):
            bits.append(f"rating={c['rating']}")
        candidate_lines.append(" | ".join(bits))

    if not candidate_lines:
        return {}

    candidates_block = "\n".join(f"- {c}" for c in candidate_lines)

    signal_sections = []
    if profile_text:
        signal_sections.append(f"Stated preferences from their account (set at signup):\n{profile_text}")
    if history_text:
        signal_sections.append(f"Their real AI chat history:\n{history_text}")
    signal_block = "\n\n".join(signal_sections)

    prompt = f"""
You are the personalization step for Dony' Discover page. Here is
what we actually know about this user — never guess beyond it:

{signal_block}

Here are real nearby places we found (only choose from these — never invent
a place or an id that isn't listed):
{candidates_block}

Pick up to 4 places from the list above that this specific user would most
likely love, based on what they've told us (vibe, dietary needs, favorite
categories, budget, occasion, etc). Account preferences are a reliable
baseline signal; chat history, when present, is more specific and should
take priority where the two point in different directions. For each pick,
give a short reason (under 12 words) that references a real signal, e.g.
"matches your favorite: wine bars" or "you've mentioned wanting quiet
coffee spots". If nothing above gives a real signal, return an empty list
rather than guessing.
""".strip()

    try:
        resp = client.responses.create(
            model="gpt-5-mini",
            input=[
                {
                    "role": "system",
                    "content": "Return JSON only, matching the provided schema. No markdown, no extra text."
                },
                {"role": "user", "content": prompt},
            ],
            max_output_tokens=500,
            reasoning={"effort": "low"},
            text={"format": NEARBY_PERSONALIZATION_FORMAT},
            store=False,
        )
        raw = response_text(resp)
        parsed = safe_json_loads(raw)
        picks = parsed.get("picks") or []
        valid_ids = {c["id"] for c in candidates if c.get("id") is not None}
        reason_map = {}
        for p in picks:
            pid = p.get("id")
            reason = (p.get("reason") or "").strip()
            if pid in valid_ids and reason:
                reason_map[pid] = reason
        return reason_map
    except Exception as e:
        print("[NEARBY_PERSONALIZATION_ERROR]", str(e), flush=True)
        return {}


@app.get("/api/discover/nearby")
def api_discover_nearby():
    """Powers the redesigned Discover page: given the user's precise
    coordinates, returns real nearby listings (distance-sorted) plus, for
    signed-in users with real chat history, a short grounded 'reason' on
    whichever picks the personalization step chose."""
    try:
        lat = request.args.get("lat", type=float)
        lng = request.args.get("lng", type=float)

        if lat is None or lng is None:
            return jsonify({"error": "lat and lng are required."}), 400

        results = search_internal_listings(
            q="",
            lat=lat,
            lng=lng,
            limit=30,
            max_distance_miles=50,
            owner_only=True
        )
        results = enrich_internal_results_with_ratings(results)
        results = enrich_internal_results_with_donations(results)

        reason_map = {}
        if current_user.is_authenticated:
            try:
                history_text = get_user_chat_history_text(current_user.id)
                profile_text = get_user_profile_text(current_user)
                reason_map = personalize_nearby_places(history_text, results, profile_text)
            except Exception as e:
                print("[DISCOVER_NEARBY_PERSONALIZATION_ERROR]", str(e), flush=True)
                reason_map = {}

        # Cause-matching: an organization's listing.category is one of the
        # same cause labels individuals pick during onboarding, so a direct
        # membership check is enough to flag "this org supports a cause you
        # care about" -- no fuzzy matching needed. Only signed-in users with
        # causes saved get any matches; everyone else just sees distance-sorted
        # results like before.
        user_causes = set()
        if current_user.is_authenticated and current_user.causes:
            try:
                user_causes = set(json.loads(current_user.causes))
            except (TypeError, ValueError):
                user_causes = set()

        places = []
        for r in results:
            # The detail panel on the Discover card ("View" button) needs a
            # phone number and a gallery of extra photos beyond the single
            # cover photo_url. Both already come back from
            # search_internal_listings()'s SQL (phone, photo_urls_json) —
            # they just weren't being forwarded to the frontend yet.
            extra_photos = []
            photo_urls_raw = r.get("photo_urls_json")
            if photo_urls_raw:
                try:
                    extra_photos = json.loads(photo_urls_raw) or []
                except (TypeError, ValueError):
                    extra_photos = []

            places.append({
                "id": r.get("id"),
                "name": r.get("name"),
                "slug": r.get("slug"),
                "category": r.get("category"),
                "city": r.get("city"),
                "state": r.get("state"),
                "address": r.get("address"),
                "phone": r.get("phone"),
                "website": r.get("website"),
                "latitude": r.get("latitude"),
                "longitude": r.get("longitude"),
                "place_id": r.get("place_id"),
                "photo_url": r.get("photo_url"),
                "photos": extra_photos,
                "distance_miles": r.get("distance_miles"),
                "rating": r.get("rating"),
                "review_count": r.get("review_count"),
                "reason": reason_map.get(r.get("id"), ""),
                "is_match": bool(user_causes) and (r.get("category") in user_causes),
                "is_org": bool(r.get("owner_user_id")),
                "description": r.get("description"),
                # Both None when the org never set a goal -- the frontend
                # skips the progress bar entirely in that case rather than
                # showing a bar that's "complete" against a goal of $0.
                "goal_cents": r.get("fundraising_goal_cents"),
                "raised_cents": r.get("raised_cents", 0)
            })

        print("[DISCOVER_NEARBY_COUNT]", len(places), flush=True)
        print("[DISCOVER_NEARBY_PERSONALIZED_COUNT]", len(reason_map), flush=True)

        return jsonify({
            "places": places,
            "personalized_count": len(reason_map)
        })

    except Exception as e:
        print("[DISCOVER_NEARBY_ERROR]", str(e), flush=True)
        print(traceback.format_exc(), flush=True)
        return jsonify({"error": str(e)}), 500


@app.get("/api/discover/geocode")
def api_discover_geocode():
    """Powers the Discover page's search bar: turns free text the user
    types (a city, a zip code, a neighborhood) into coordinates, so the
    client can re-center the map and reload nearby places there instead of
    only ever showing the user's own detected location."""
    query = (request.args.get("q") or "").strip()

    if not query:
        return jsonify({"error": "Type a city or zip code to search."}), 400

    lat, lng = geocode_city(query)

    if lat is None or lng is None:
        return jsonify({"error": f"Couldn't find \"{query}\". Try a city or zip code."}), 404

    return jsonify({"lat": lat, "lng": lng, "query": query})


@app.route("/")
@app.route("/discover")
def discover_page():
    default_list_id = None

    # Splash only belongs to the actual app launch (the bare "/" the
    # Capacitor shell opens to), never to in-app navigation -- the bottom
    # tab bar's Discover link always points at the explicit "/discover"
    # path, so this stays False whenever someone taps into this page
    # instead of cold-launching the app.
    show_splash = (request.path == "/")

    if current_user.is_authenticated:
        default_list = SavedList.query.filter_by(user_id=current_user.id) \
            .order_by(SavedList.created_at.asc()) \
            .first()

        if not default_list:
            # slug is NOT NULL + unique on saved_list; the create_list() route
            # below generates one the same way -- this default-list shortcut
            # was missing it entirely, which crashed every first-time visit
            # to / and /listing/<slug> with a NotNullViolation on commit.
            default_slug = f"my-places-{current_user.id}"
            if SavedList.query.filter_by(slug=default_slug).first():
                default_slug = f"{default_slug}-{int(time.time())}"

            default_list = SavedList(
                user_id=current_user.id,
                title="My Places",
                description="Places I saved from Dony",
                slug=default_slug,
                is_public=False
            )
            db.session.add(default_list)
            db.session.commit()

        default_list_id = default_list.id

    return render_template(
        "discover.html",
        page_title="Discover",
        default_list_id=default_list_id,
        mapbox_token=os.environ.get("MAPBOX_TOKEN"),
        mapbox_style_url=os.environ.get(
            "MAPBOX_STYLE_URL",
            "mapbox://styles/mapbox/light-v11"
        ),
        show_splash=show_splash,
    )





@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        import re
        new_username = request.form.get("username", "").strip().lower()
 
        # Validate username if provided
        if new_username:
            if len(new_username) < 3 or len(new_username) > 30:
                flash("Username must be 3–30 characters.")
                return redirect(url_for("settings"))
            if not re.match(r'^[a-z0-9_]+$', new_username):
                flash("Username can only contain letters, numbers, and underscores.")
                return redirect(url_for("settings"))
            taken = User.query.filter(
                db.func.lower(User.username) == new_username,
                User.id != current_user.id
            ).first()
            if taken:
                flash("That username is already taken.")
                return redirect(url_for("settings"))
            current_user.username = new_username
 
        current_user.name      = request.form.get("name", "").strip()
        current_user.home_city = request.form.get("home_city", "").strip()
        current_user.causes    = json.dumps(request.form.getlist("causes"))
        current_user.age_range = request.form.get("age_range", "").strip()
        current_user.sex       = request.form.get("sex", "").strip()
        db.session.commit()
        flash("Settings updated.")
        return redirect(url_for("settings"))
 
    lists = SavedList.query.filter_by(
        user_id=current_user.id
    ).order_by(SavedList.created_at.desc()).all()

    user_causes = json.loads(current_user.causes) if current_user.causes else []

    org_listing = None
    if current_user.is_organization:
        org_listing = query_one(
            "SELECT * FROM listings WHERE owner_user_id = :uid",
            {"uid": current_user.id}
        )

    return render_template(
        "settings.html",
        user=current_user,
        lists=lists,
        user_causes=user_causes,
        org_listing=org_listing
    )


@app.post("/settings/lists/<int:list_id>/delete")
@login_required
def delete_user_list(list_id):
    saved_list = SavedList.query.filter_by(
        id=list_id,
        user_id=current_user.id
    ).first_or_404()

    SavedPlace.query.filter_by(
        saved_list_id=saved_list.id
    ).delete(synchronize_session=False)

    UserSavedList.query.filter_by(
        saved_list_id=saved_list.id
    ).delete(synchronize_session=False)

    db.session.delete(saved_list)
    db.session.commit()

    flash("List deleted.")
    return redirect(url_for("settings"))


@app.post("/settings/contact-support")
@login_required
def contact_support():
    message = request.form.get("message", "").strip()

    print("[SUPPORT_REQUEST]", {
        "user_id": current_user.id,
        "email": current_user.email,
        "message": message
    }, flush=True)

    flash("Support request sent.")
    return redirect(url_for("settings"))


@app.post("/settings/delete-account")
@login_required
def delete_account():
    user = current_user

    logout_user()

    db.session.delete(user)
    db.session.commit()

    flash("Your account has been deleted.")
    return redirect(url_for("home"))



    
    
    
@app.get("/admin/listings")
def admin_listings():
    listings = query_all("""
        SELECT id, name, slug, category, city, state, featured, status, updated_at
        FROM listings
        ORDER BY updated_at DESC, id DESC
    """)
    return render_template("admin_listings.html", listings=listings)





import json
from flask import request, jsonify

def build_map_results(internal_results, external_results):
    map_results = []

    for l in internal_results:
        if l.get("latitude") is not None and l.get("longitude") is not None:
            map_results.append({
                "name": l.get("name"),
                "lat": l.get("latitude"),
                "lng": l.get("longitude"),
                "category": l.get("category"),
                "slug": l.get("slug"),
                "source": "internal",
                "website": l.get("website"),
            })

    for l in external_results:
        if l.get("latitude") is not None and l.get("longitude") is not None:
            map_results.append({
                "name": l.get("name"),
                "lat": l.get("latitude"),
                "lng": l.get("longitude"),
                "category": l.get("category"),
                "slug": None,
                "source": "google",
                "website": l.get("website"),
            })

    return map_results



import re

KNOWN_CITIES = {
    "naperville", "chicago", "boston", "miami", "new york", "nyc",
    "los angeles", "la", "san francisco", "austin", "nashville",
    "denver", "seattle", "orlando", "dallas", "houston", "phoenix",
    "atlanta", "tampa", "fort lauderdale", "west palm beach"
}

CITY_ALIASES = {
    "nyc": "New York",
    "la": "Los Angeles",
}

def detect_location_from_query(query):
    text = (query or "").strip()
    if not text:
        return None

    patterns = [
        r"\bin\s+(.+)$",
        r"\bnear\s+(.+)$",
        r"\baround\s+(.+)$",
        r"\bby\s+(.+)$",
    ]

    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            raw_location = match.group(1).strip()
            return geocode_location_name(raw_location)

    return geocode_location_name(text)









def fallback_intent_from_message(message: str):
    text = (message or "").strip()
    lowered = text.lower()

    query = text
    city = None
    state = None
    use_current_location = True

    keyword_map = {
        "coffee": "coffee shop",
        "coffee shop": "coffee shop",
        "coffee shops": "coffee shop",
        "cafe": "coffee shop",
        "cafes": "coffee shop",
        "bar": "bar",
        "bars": "bar",
        "food": "restaurant",
        "restaurant": "restaurant",
        "restaurants": "restaurant",
        "burger": "burger restaurant",
        "burgers": "burger restaurant",
        "pizza": "pizza restaurant",
        "gym": "gym",
        "shopping": "shopping mall",
        "mall": "shopping mall",
        "dentist": "dentist",
        "plumber": "plumber"
    }

    for keyword, mapped in keyword_map.items():
        if keyword in lowered:
            query = mapped
            break

    if "near me" in lowered or "nearby" in lowered or "around me" in lowered:
        return {
            "query": query,
            "use_current_location": True,
            "city": None,
            "state": None,
            "summary_style": "helpful"
        }

    explicit_patterns = [
        r"\bin\s+([A-Za-z\s]+?)(?:,\s*([A-Za-z]{2}))?$",
        r"\bto\s+([A-Za-z\s]+?)(?:,\s*([A-Za-z]{2}))?$",
        r"\btraveling to\s+([A-Za-z\s]+?)(?:,\s*([A-Za-z]{2}))?$",
        r"\bvisiting\s+([A-Za-z\s]+?)(?:,\s*([A-Za-z]{2}))?$"
    ]

    for pattern in explicit_patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            city = (match.group(1) or "").strip().title()
            state = (match.group(2) or "").strip().upper() if match.group(2) else None

            if city:
                return {
                    "query": query,
                    "use_current_location": False,
                    "city": city,
                    "state": state,
                    "summary_style": "helpful"
                }

    tokens = lowered.split()
    if tokens:
        first_two = " ".join(tokens[:2]) if len(tokens) >= 2 else None
        first_one = tokens[0]

        if first_two and first_two in KNOWN_CITIES:
            return {
                "query": query,
                "use_current_location": False,
                "city": first_two.title(),
                "state": None,
                "summary_style": "helpful"
            }

        if first_one in KNOWN_CITIES:
            return {
                "query": query,
                "use_current_location": False,
                "city": first_one.title(),
                "state": None,
                "summary_style": "helpful"
            }

    return {
        "query": query,
        "use_current_location": True,
        "city": None,
        "state": None,
        "summary_style": "helpful"
    }


def call_llm_for_search_intent(user_message: str):
    return fallback_intent_from_message(user_message)


def geocode_city(city: str, state: str = None):
    if not GOOGLE_MAPS_API_KEY or not city:
        return None, None

    query = city.strip()
    if state:
        query = f"{city}, {state}"

    url = "https://maps.googleapis.com/maps/api/geocode/json"
    params = {
        "address": query,
        "key": GOOGLE_MAPS_API_KEY
    }

    try:
        r = requests.get(url, params=params, timeout=20)
        r.raise_for_status()
        data = r.json()

        print("[GEOCODE_CITY_QUERY]", query, flush=True)
        print("[GEOCODE_CITY_RESPONSE]", data, flush=True)

        status = data.get("status")
        if status != "OK":
            print("[GEOCODE_CITY_STATUS]", status, flush=True)
            return None, None

        results = data.get("results", []) or []
        if not results:
            return None, None

        location = results[0].get("geometry", {}).get("location", {})
        return location.get("lat"), location.get("lng")

    except Exception as e:
        print("[GEOCODE_CITY_ERROR]", str(e), flush=True)
        return None, None


def ai_prompt_for_local_search(user_message: str):
    return f"""
You are a local business search assistant.

Convert the user's request into JSON only.

Return exactly this schema:
{{
  "query": "short business search phrase",
  "use_current_location": true,
  "city": null,
  "state": null,
  "summary_style": "helpful"
}}

Rules:
- Return JSON only.
- "query" should be a short practical business type like:
  "coffee shop", "bar", "restaurant", "shopping mall", "gym", "dentist"
- If the user says "near me", "close to me" or "nearby", set use_current_location to true.
- Use bulletin points in the summary when you name nearby places.
- If the user clearly mentions another city, set use_current_location to false and fill city/state.
- Prefer city-based search when a city is explicitly mentioned.
- Do not include explanation outside the JSON.
- ALWAYS prioritize the city explicitly mentioned by the user.
- If the user says a different city (e.g. "tacos in Boston"), IGNORE their current location.
- Only use the user's current location if NO city is mentioned.
- Extract the city from the query and base all recommendations on that city.

Examples:
- "tacos in Boston" → use Boston
- "coffee near me" → use user's location
- "best bars in Chicago" → use Chicago

User message:
{user_message}
""".strip()


def call_llm_for_search_intent(user_message: str):
    """
    Starter version:
    - uses the fallback parser now
    - easy to replace later with a real LLM call
    """
    return fallback_intent_from_message(user_message)


def summarize_ai_results(user_message, featured_internal, regular_internal, external_results):
    parts = []

    if featured_internal:
        featured_names = ", ".join([r.get("name") for r in featured_internal[:3] if r.get("name")])
        parts.append(f'Featured from our directory: {featured_names}.')

    if not featured_internal and regular_internal:
        regular_names = ", ".join([r.get("name") for r in regular_internal[:3] if r.get("name")])
        parts.append(f'I found some strong matches in your directory: {regular_names}.')

    if external_results:
        external_names = ", ".join([r.get("name") for r in external_results[:3] if r.get("name")])
        parts.append(f'Additional nearby places from Google include {external_names}.')

    if not parts:
        return f'I couldn’t find strong results for "{user_message}" yet. Try a broader phrase like coffee, bars, restaurants, or shopping.'

    return " ".join(parts)



import os
from flask import request, jsonify
from werkzeug.utils import secure_filename

@app.route("/admin/upload-image", methods=["POST"])
def upload_image():

    file = request.files.get("image")

    if not file:
        return jsonify({"error": "No file"}), 400

    filename = secure_filename(file.filename)

    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)

    file.save(filepath)

    image_url = f"/static/uploads/{filename}"

    return jsonify({
        "success": True,
        "url": image_url
    })

@app.route("/admin/listings/new", methods=["GET", "POST"])
def admin_new_listing():
    error = None

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        slug = slugify(request.form.get("slug") or name)
        category = (request.form.get("category") or "").strip()
        city = (request.form.get("city") or "").strip()
        state = (request.form.get("state") or "").strip()
        address = (request.form.get("address") or "").strip()
        phone = (request.form.get("phone") or "").strip()
        website = (request.form.get("website") or "").strip()
        description = (request.form.get("description") or "").strip()
        featured = 1 if request.form.get("featured") == "1" else 0
        status = (request.form.get("status") or "draft").strip()

        if not name or not slug:
            error = "Name and slug are required."
            return render_template("admin_listing_form.html", error=error, listing=None)

        existing = listing = query_one(
    """
    SELECT *
    FROM listings
    WHERE slug = :slug
    """,
    {
        "slug": slug
    }
)
        if existing:
            error = "That slug is already taken."
            return render_template("admin_listing_form.html", error=error, listing=None)

        execute("""
    INSERT INTO listings (
        name, slug, category, city, state, address, phone, website,
        description, latitude, longitude, featured, status, created_at, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
""", (
    name, slug, category, city, state, address, phone, website,
    description, latitude, longitude, featured, status
))
        
        
        latitude = request.form.get("latitude") or None
        longitude = request.form.get("longitude") or None

        if latitude == "":
            latitude = None
        if longitude == "":
            longitude = None

        return redirect(url_for("admin_listings"))

    return render_template("admin_listing_form.html", error=error, listing=None)




@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        name     = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip().lower()
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
 
        import re
 
        # Validate required fields
        if not email or not password:
            flash("Email and password are required.")
            return redirect(url_for("signup"))
 
        if not username:
            flash("Username is required.")
            return redirect(url_for("signup"))
 
        if len(username) < 3 or len(username) > 30:
            flash("Username must be 3–30 characters.")
            return redirect(url_for("signup"))
 
        if not re.match(r'^[a-z0-9_]+$', username):
            flash("Username can only contain letters, numbers, and underscores.")
            return redirect(url_for("signup"))
 
        # Check uniqueness
        if User.query.filter(db.func.lower(User.username) == username).first():
            flash("That username is already taken. Please choose another.")
            return redirect(url_for("signup"))
 
        if User.query.filter_by(email=email).first():
            flash("That email is already registered.")
            return redirect(url_for("signup"))
 
        if request.form.get("privacy_agree") != "on":
            flash("You must agree to the Privacy Policy to create an account.")
            return redirect(url_for("signup"))
 
        user = User(name=name, email=email, username=username)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
 
        session.permanent = True
        login_user(user, remember=True)
        flash("Account created successfully.")
        return redirect(url_for("onboarding"))
 
    return render_template("signup.html")


@app.route("/signup/organization", methods=["GET", "POST"])
def signup_organization():
    """Account signup for organizations -- same shape as individual signup,
    but flagged is_organization so login/onboarding branch differently and
    the org ends up with a self-serve listing instead of a personal profile."""
    if request.method == "POST":
        name     = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip().lower()
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email and password are required.")
            return redirect(url_for("signup_organization"))

        if not name:
            flash("Organization name is required.")
            return redirect(url_for("signup_organization"))

        if not username:
            flash("Username is required.")
            return redirect(url_for("signup_organization"))

        if len(username) < 3 or len(username) > 30:
            flash("Username must be 3–30 characters.")
            return redirect(url_for("signup_organization"))

        if not re.match(r'^[a-z0-9_]+$', username):
            flash("Username can only contain letters, numbers, and underscores.")
            return redirect(url_for("signup_organization"))

        if User.query.filter(db.func.lower(User.username) == username).first():
            flash("That username is already taken. Please choose another.")
            return redirect(url_for("signup_organization"))

        if User.query.filter_by(email=email).first():
            flash("That email is already registered.")
            return redirect(url_for("signup_organization"))

        if request.form.get("privacy_agree") != "on":
            flash("You must agree to the Privacy Policy to create an account.")
            return redirect(url_for("signup_organization"))

        user = User(name=name, email=email, username=username, is_organization=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        session.permanent = True
        login_user(user, remember=True)
        flash("Organization account created.")
        return redirect(url_for("onboarding_organization"))

    return render_template("signup_organization.html")


@app.route("/onboarding/organization", methods=["GET", "POST"])
@login_required
def onboarding_organization():
    """Single-page profile builder for organization accounts. Creates or
    updates a row in `listings` owned by this account, so the org shows up
    in the same Discover feed and search individuals already browse."""
    if not current_user.is_organization:
        return redirect(url_for("account"))

    existing_listing = query_one(
        "SELECT * FROM listings WHERE owner_user_id = :uid",
        {"uid": current_user.id}
    )

    if request.method == "POST":
        category = request.form.get("category", "").strip()
        city_input = request.form.get("city", "").strip()
        address = request.form.get("address", "").strip()
        website = request.form.get("website", "").strip()
        mission = request.form.get("mission", "").strip()
        goal_input = request.form.get("fundraising_goal", "").strip()

        # Optional -- a blank field means "no goal set" (NULL), not $0, so
        # the Discover detail panel knows to skip the progress bar entirely
        # rather than show one that's permanently "complete" against $0.
        fundraising_goal_cents = None
        if goal_input:
            try:
                fundraising_goal_cents = max(0, round(float(goal_input.replace(",", "")) * 100))
            except ValueError:
                flash("Please enter a valid fundraising goal amount.")
                return redirect(url_for("onboarding_organization"))

        if not category:
            flash("Please choose a category.")
            return redirect(url_for("onboarding_organization"))

        if not city_input:
            flash("Please enter your location.")
            return redirect(url_for("onboarding_organization"))

        photo_url = existing_listing["photo_url"] if existing_listing else None
        logo = request.files.get("logo")
        if logo and logo.filename:
            # Cloudinary, not local disk -- Render wipes the app's local
            # filesystem on every deploy, which was silently deleting every
            # org's uploaded logo the next time the app redeployed (the
            # `listings` row still pointed at the old /static/uploads/...
            # path, but the file itself was gone, so the card fell back to
            # its emoji placeholder). update_profile_photo() and the feed's
            # photo upload already use this same Cloudinary pattern for the
            # same reason -- see update_org_cover_photo() just below too.
            logo.stream.seek(0)
            try:
                upload_result = cloudinary.uploader.upload(
                    logo.stream,
                    folder="localai/org_logos",
                    resource_type="image"
                )
                photo_url = upload_result["secure_url"]
            except Exception as e:
                print("[ORG_LOGO_UPLOAD_ERROR]", str(e), flush=True)
                flash("Couldn't upload that photo -- please try again.")
                return redirect(url_for("onboarding_organization"))

        # Best-effort geocode so the listing sorts correctly in Discover's
        # distance-based results; falls back to the typed city text (with
        # no coordinates) if geocoding is unavailable or fails.
        geo = geocode_location_name(city_input)
        city_clean = geo["city"] if geo else city_input
        lat = geo["lat"] if geo else None
        lng = geo["lng"] if geo else None

        # A street address geocodes to a more precise point than the city
        # alone -- when one was given, prefer its coordinates for where the
        # pin actually drops on the map. (Its "formatted address" result is
        # a full street address, not a city name, so it's only used for
        # lat/lng here -- city_clean above still carries the city label.)
        if address:
            geo_address = geocode_location_name(address)
            if geo_address:
                lat = geo_address["lat"]
                lng = geo_address["lng"]

        current_user.org_mission = mission
        current_user.onboarding_complete = True
        db.session.commit()

        if existing_listing:
            execute("""
                UPDATE listings
                SET name = :name, category = :category, city = :city,
                    address = :address, website = :website, description = :description,
                    photo_url = :photo_url, latitude = :lat, longitude = :lng,
                    fundraising_goal_cents = :fundraising_goal_cents,
                    status = 'published', updated_at = CURRENT_TIMESTAMP
                WHERE owner_user_id = :uid
            """, {
                "name": current_user.name, "category": category, "city": city_clean,
                "address": address, "website": website, "description": mission, "photo_url": photo_url,
                "lat": lat, "lng": lng, "fundraising_goal_cents": fundraising_goal_cents, "uid": current_user.id,
            })
        else:
            base_slug = slugify(current_user.name) or f"org-{current_user.id}"
            slug = base_slug
            if query_one("SELECT id FROM listings WHERE slug = :slug", {"slug": slug}):
                slug = f"{base_slug}-{current_user.id}"

            execute("""
                INSERT INTO listings (
                    name, slug, category, city, address, website, description,
                    photo_url, latitude, longitude, fundraising_goal_cents, featured, status,
                    owner_user_id, created_at, updated_at
                ) VALUES (
                    :name, :slug, :category, :city, :address, :website, :description,
                    :photo_url, :lat, :lng, :fundraising_goal_cents, 0, 'published',
                    :uid, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
            """, {
                "name": current_user.name, "slug": slug, "category": category, "address": address,
                "city": city_clean, "website": website, "description": mission,
                "photo_url": photo_url, "lat": lat, "lng": lng,
                "fundraising_goal_cents": fundraising_goal_cents, "uid": current_user.id,
            })

        flash("Your organization profile is live.")
        return redirect(url_for("org_dashboard"))

    return render_template("onboarding_organization.html", listing=existing_listing)


@app.route("/org/dashboard")
@login_required
def org_dashboard():
    if not current_user.is_organization:
        return redirect(url_for("account"))

    listing = query_one(
        "SELECT * FROM listings WHERE owner_user_id = :uid",
        {"uid": current_user.id}
    )

    if not listing:
        return redirect(url_for("onboarding_organization"))

    return render_template("org_dashboard.html", listing=listing)


@app.post("/org/cover-photo")
@login_required
def update_org_cover_photo():
    """Lets an organization update just the hero/cover photo shown at the
    top of their public listing page, without going through the full
    onboarding_organization form. Saves the same way onboarding's logo
    upload does, to the same listings.photo_url field."""
    if not current_user.is_organization:
        return redirect(url_for("account"))

    listing = query_one(
        "SELECT * FROM listings WHERE owner_user_id = :uid",
        {"uid": current_user.id}
    )
    if not listing:
        flash("Set up your organization profile first.")
        return redirect(url_for("onboarding_organization"))

    cover_photo = request.files.get("cover_photo")
    if not cover_photo or not cover_photo.filename:
        flash("Please choose a photo.")
        return redirect(url_for("settings"))

    # Cloudinary, not local disk -- see the matching comment in
    # onboarding_organization() for why (Render wipes local files on every
    # deploy, which was quietly deleting every org's photo on the next push).
    cover_photo.stream.seek(0)
    try:
        upload_result = cloudinary.uploader.upload(
            cover_photo.stream,
            folder="localai/org_logos",
            resource_type="image"
        )
        photo_url = upload_result["secure_url"]
    except Exception as e:
        print("[ORG_COVER_PHOTO_UPLOAD_ERROR]", str(e), flush=True)
        flash("Couldn't upload that photo -- please try again.")
        return redirect(url_for("settings"))

    execute("""
        UPDATE listings
        SET photo_url = :photo_url, updated_at = CURRENT_TIMESTAMP
        WHERE owner_user_id = :uid
    """, {"photo_url": photo_url, "uid": current_user.id})

    flash("Organization photo updated.")
    return redirect(url_for("settings"))


# -----------------------
# Stripe Connect: organizations link their own Stripe account so donations
# can be paid out to them directly, with Dony taking PLATFORM_FEE_PERCENT off
# the top of each payment via Stripe's application_fee mechanism. This is the
# classic "Connect with Stripe" OAuth flow for Standard accounts -- the org
# brings or creates their own full Stripe account, and Stripe (not Dony)
# handles identity verification and payout compliance directly with them.
# -----------------------
@app.route("/org/stripe/connect")
@login_required
def org_stripe_connect():
    if not current_user.is_organization:
        return redirect(url_for("account"))

    if not STRIPE_CONNECT_CLIENT_ID:
        flash("Stripe isn't configured on Dony yet -- check back soon.")
        return redirect(url_for("org_dashboard"))

    state = uuid.uuid4().hex
    session["stripe_oauth_state"] = state

    params = {
        "response_type": "code",
        "client_id": STRIPE_CONNECT_CLIENT_ID,
        "scope": "read_write",
        "redirect_uri": url_for("org_stripe_callback", _external=True),
        "state": state,
    }
    authorize_url = "https://connect.stripe.com/oauth/authorize?" + "&".join(
        f"{k}={requests.utils.quote(str(v))}" for k, v in params.items()
    )
    return redirect(authorize_url)


@app.route("/org/stripe/callback")
@login_required
def org_stripe_callback():
    if not current_user.is_organization:
        return redirect(url_for("account"))

    error = request.args.get("error_description") or request.args.get("error")
    if error:
        flash(f"Stripe connection failed: {error}")
        return redirect(url_for("org_dashboard"))

    state = request.args.get("state")
    expected_state = session.pop("stripe_oauth_state", None)
    if not state or not expected_state or state != expected_state:
        flash("That Stripe connection link had expired or was invalid. Please try again.")
        return redirect(url_for("org_dashboard"))

    code = request.args.get("code")
    if not code:
        flash("Stripe didn't return a connection code. Please try again.")
        return redirect(url_for("org_dashboard"))

    try:
        token_response = stripe.OAuth.token(grant_type="authorization_code", code=code)
    except Exception as e:
        print("[STRIPE_OAUTH_ERROR]", str(e), flush=True)
        flash("Couldn't finish connecting Stripe. Please try again.")
        return redirect(url_for("org_dashboard"))

    connected_account_id = token_response.get("stripe_user_id")
    if not connected_account_id:
        flash("Couldn't finish connecting Stripe. Please try again.")
        return redirect(url_for("org_dashboard"))

    current_user.stripe_account_id = connected_account_id
    current_user.stripe_connected_at = datetime.utcnow()
    db.session.commit()

    flash("Stripe connected -- you're ready to receive donations.")
    return redirect(url_for("org_dashboard"))


# -----------------------
# Donations: a donor picks an organization (from its listing page or a
# matched map card), chooses an amount and one-time/monthly, and is sent to
# Stripe Checkout. The Donation row is created as "pending" right away so we
# have something to match the webhook event back to, then the webhook flips
# it to "succeeded" once Stripe actually confirms the payment -- the
# redirect back to success_url is a UX nicety, never proof a charge cleared.
# -----------------------
@app.route("/donate/<slug>")
@login_required
def donate_page(slug):
    listing = query_one(
        "SELECT * FROM listings WHERE slug = :slug AND status = 'published'",
        {"slug": slug}
    )
    if not listing or not listing.get("owner_user_id"):
        abort(404)

    org = User.query.get(listing["owner_user_id"])
    if not org:
        abort(404)

    return render_template(
        "donate.html",
        listing=listing,
        org=org,
        stripe_ready=bool(org.stripe_account_id),
        platform_fee_percent=PLATFORM_FEE_PERCENT,
    )


@app.route("/donate/<slug>/checkout", methods=["POST"])
@login_required
def donate_checkout(slug):
    listing = query_one(
        "SELECT * FROM listings WHERE slug = :slug AND status = 'published'",
        {"slug": slug}
    )
    if not listing or not listing.get("owner_user_id"):
        abort(404)

    org = User.query.get(listing["owner_user_id"])
    if not org or not org.stripe_account_id:
        flash("This organization hasn't connected Stripe yet, so donations aren't available.")
        return redirect(url_for("listing_page", slug=slug))

    try:
        amount_dollars = float(request.form.get("amount", "0"))
    except (TypeError, ValueError):
        amount_dollars = 0

    if amount_dollars < 1:
        flash("Please enter a donation amount of at least $1.")
        return redirect(url_for("donate_page", slug=slug))

    amount_cents = int(round(amount_dollars * 100))
    is_recurring = request.form.get("frequency") == "monthly"
    fee_cents = int(round(amount_cents * (PLATFORM_FEE_PERCENT / 100)))

    success_url = url_for("donate_success", _external=True) + "?session_id={CHECKOUT_SESSION_ID}"
    cancel_url = url_for("donate_page", slug=slug, _external=True)

    try:
        if is_recurring:
            checkout_session = stripe.checkout.Session.create(
                mode="subscription",
                payment_method_types=["card"],
                line_items=[{
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": f"Monthly donation to {org.name}"},
                        "unit_amount": amount_cents,
                        "recurring": {"interval": "month"},
                    },
                    "quantity": 1,
                }],
                subscription_data={
                    "application_fee_percent": PLATFORM_FEE_PERCENT,
                },
                success_url=success_url,
                cancel_url=cancel_url,
                customer_email=current_user.email,
                client_reference_id=str(current_user.id),
                stripe_account=org.stripe_account_id,
            )
        else:
            checkout_session = stripe.checkout.Session.create(
                mode="payment",
                payment_method_types=["card"],
                line_items=[{
                    "price_data": {
                        "currency": "usd",
                        "product_data": {"name": f"Donation to {org.name}"},
                        "unit_amount": amount_cents,
                    },
                    "quantity": 1,
                }],
                payment_intent_data={
                    "application_fee_amount": fee_cents,
                },
                success_url=success_url,
                cancel_url=cancel_url,
                customer_email=current_user.email,
                client_reference_id=str(current_user.id),
                stripe_account=org.stripe_account_id,
            )
    except Exception as e:
        print("[DONATE_CHECKOUT_ERROR]", str(e), flush=True)
        flash("Something went wrong starting your donation. Please try again.")
        return redirect(url_for("donate_page", slug=slug))

    donation = Donation(
        donor_user_id=current_user.id,
        org_user_id=org.id,
        listing_id=listing["id"],
        amount_cents=amount_cents,
        platform_fee_cents=fee_cents,
        currency="usd",
        is_recurring=is_recurring,
        status="pending",
        stripe_checkout_session_id=checkout_session.id,
    )
    db.session.add(donation)
    db.session.commit()

    return redirect(checkout_session.url, code=303)


@app.get("/donate/success")
@login_required
def donate_success():
    session_id = request.args.get("session_id")
    donation = None
    if session_id:
        donation = Donation.query.filter_by(stripe_checkout_session_id=session_id).first()
    return render_template("donate_success.html", donation=donation)


def create_donation_feed_post(donation):
    """Drop a "<donor> donated to <org>" card into the community feed the
    moment Stripe confirms a donation actually cleared. No dollar amount is
    posted -- just the fact that it happened -- and it reuses the normal
    feed_posts table/post_type so it gets like + comment for free from the
    existing feed template. Called from the webhook only, since that's the
    one place we actually know the charge succeeded (never from the
    checkout-creation step, which is still just "pending")."""
    try:
        execute(
            """
            INSERT INTO feed_posts (
                user_id, post_type, listing_id, is_public
            )
            VALUES (
                :user_id, 'donation', :listing_id, 1
            )
            """,
            {
                "user_id": donation.donor_user_id,
                "listing_id": donation.listing_id,
            }
        )
    except Exception as e:
        print("[DONATION_FEED_POST_ERROR]", str(e), flush=True)


@app.route("/webhooks/stripe", methods=["POST"])
def stripe_webhook():
    """Stripe's source of truth for whether a donation actually went through.
    For direct charges on connected accounts, this endpoint only receives
    events once a webhook destination is added under Connect > Webhooks in
    the Stripe Dashboard (listening to events on connected accounts) --
    that's a one-time setup step in Stripe itself, not something this code
    can turn on."""
    payload = request.get_data()
    sig_header = request.headers.get("Stripe-Signature")

    if not STRIPE_WEBHOOK_SECRET:
        print("[STRIPE_WEBHOOK] received event but STRIPE_WEBHOOK_SECRET is not set -- ignoring", flush=True)
        return jsonify({"error": "webhook not configured"}), 503

    try:
        event = stripe.Webhook.construct_event(payload, sig_header, STRIPE_WEBHOOK_SECRET)
    except Exception as e:
        print("[STRIPE_WEBHOOK_SIGNATURE_ERROR]", str(e), flush=True)
        return jsonify({"error": "invalid signature"}), 400

    event_type = event.get("type")
    data_object = event.get("data", {}).get("object", {})

    try:
        if event_type == "checkout.session.completed":
            donation = Donation.query.filter_by(
                stripe_checkout_session_id=data_object.get("id")
            ).first()
            if donation:
                donation.status = "succeeded"
                donation.stripe_payment_intent_id = data_object.get("payment_intent")
                donation.stripe_subscription_id = data_object.get("subscription")
                db.session.commit()
                create_donation_feed_post(donation)

        elif event_type == "invoice.payment_succeeded":
            # A renewal of an existing monthly donation -- the first invoice
            # on a brand new subscription is already covered by
            # checkout.session.completed above, so only record a NEW row
            # here when this invoice is for a subscription we already know
            # about (i.e. this is at least the second payment).
            subscription_id = data_object.get("subscription")
            if subscription_id:
                existing = Donation.query.filter_by(
                    stripe_subscription_id=subscription_id
                ).order_by(Donation.created_at.desc()).first()

                if existing and data_object.get("billing_reason") == "subscription_cycle":
                    amount_cents = data_object.get("amount_paid") or existing.amount_cents
                    fee_cents = int(round(amount_cents * (PLATFORM_FEE_PERCENT / 100)))
                    renewal = Donation(
                        donor_user_id=existing.donor_user_id,
                        org_user_id=existing.org_user_id,
                        listing_id=existing.listing_id,
                        amount_cents=amount_cents,
                        platform_fee_cents=fee_cents,
                        currency=existing.currency,
                        is_recurring=True,
                        status="succeeded",
                        stripe_subscription_id=subscription_id,
                        stripe_payment_intent_id=data_object.get("payment_intent"),
                    )
                    db.session.add(renewal)
                    db.session.commit()
                    create_donation_feed_post(renewal)

        elif event_type in ("payment_intent.payment_failed", "invoice.payment_failed"):
            subscription_id = data_object.get("subscription")
            session_id = None
            if event_type == "payment_intent.payment_failed":
                donation = Donation.query.filter_by(
                    stripe_payment_intent_id=data_object.get("id")
                ).first()
            else:
                donation = Donation.query.filter_by(
                    stripe_subscription_id=subscription_id
                ).order_by(Donation.created_at.desc()).first() if subscription_id else None

            if donation:
                donation.status = "failed"
                db.session.commit()

        elif event_type == "customer.subscription.deleted":
            subscription_id = data_object.get("id")
            Donation.query.filter_by(stripe_subscription_id=subscription_id).update(
                {"status": "canceled"}, synchronize_session=False
            )
            db.session.commit()

    except Exception as e:
        print("[STRIPE_WEBHOOK_HANDLER_ERROR]", event_type, str(e), flush=True)
        # Still 200 -- Stripe retries on non-2xx, and a bug in our handling
        # shouldn't cause Stripe to hammer this endpoint indefinitely.

    return jsonify({"received": True})


@app.route("/onboarding", methods=["GET", "POST"])
@login_required
def onboarding():
    """Onboarding step 1 of 3: profile photo."""
    if request.method == "POST":
        profile_photo = request.files.get("profile_photo")

        if profile_photo and profile_photo.filename:
            filename = secure_filename(profile_photo.filename)
            ext = os.path.splitext(filename)[1].lower() or ".jpg"
            new_filename = f"profile_{current_user.id}_{uuid.uuid4().hex}{ext}"

            profile_upload_folder = os.path.join(
                app.config["UPLOAD_FOLDER"],
                "profiles"
            )
            os.makedirs(profile_upload_folder, exist_ok=True)

            save_path = os.path.join(profile_upload_folder, new_filename)
            profile_photo.save(save_path)

            current_user.profile_image_url = url_for(
                "static",
                filename=f"uploads/profiles/{new_filename}"
            )
            db.session.commit()

        return redirect(url_for("onboarding_causes"))

    return render_template("onboarding.html")


@app.route("/onboarding/causes", methods=["GET", "POST"])
@login_required
def onboarding_causes():
    """Onboarding step 2 of 3: causes the user supports."""
    if request.method == "POST":
        causes = request.form.getlist("causes")
        current_user.causes = json.dumps(causes)
        db.session.commit()

        return redirect(url_for("onboarding_location"))

    return render_template("onboarding_causes.html")


@app.route("/onboarding/location", methods=["GET", "POST"])
@login_required
def onboarding_location():
    """Onboarding step 3 of 3: home city + demographics, then onboarding is complete."""
    if request.method == "POST":
        home_city = request.form.get("home_city", "").strip()
        current_user.home_city = home_city
        current_user.age_range = request.form.get("age_range", "").strip()
        current_user.sex = request.form.get("sex", "").strip()
        current_user.onboarding_complete = True

        db.session.commit()

        flash("Your profile is ready.")
        return redirect(url_for("account"))

    return render_template("onboarding_location.html")


@app.route("/debug-users")
def debug_users():
    users = User.query.all()
    return {
        "users": [
            {"id": u.id, "name": u.name, "email": u.email}
            for u in users
        ]
    }



@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if not user or not user.check_password(password):
            flash("Invalid email or password.", "login_error")
            return redirect(url_for("login"))

        session.permanent = True
        login_user(user, remember=True)
        flash("Welcome back.")
        nxt = request.args.get("next") or request.form.get("next") or ""
        if nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt:
            return redirect(nxt)   # e.g. back to the /admin page that sent them here
        if user.is_organization:
            return redirect(url_for("org_dashboard"))
        return redirect(url_for("account"))

    return render_template("login.html")



@app.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("home"))




@app.get("/users/search")
@login_required
def search_users():
    q = request.args.get("q", "").strip()

    users = User.query.filter(
        User.email.ilike(f"%{q}%")
    ).limit(10).all() if q else []

    return render_template("user_search.html", users=users, q=q)




@app.get("/admin")
def admin_home():
    counts = safe_query_one("""
        SELECT
          SUM(CASE WHEN status='published' THEN 1 ELSE 0 END) AS published_count,
          SUM(CASE WHEN status='draft' THEN 1 ELSE 0 END) AS draft_count,
          COUNT(*) AS total_count
        FROM pages
    """, fallback={
        "published_count": 0,
        "draft_count": 0,
        "total_count": 0
    }, label="ADMIN_HOME_COUNTS_ERROR")

    pages = safe_query_all("""
        SELECT id, slug, title, status, template, updated_at
        FROM pages
        ORDER BY updated_at DESC, id DESC
    """, label="ADMIN_HOME_PAGES_ERROR")

    return render_template("admin_home.html", counts=counts, pages=pages)





@app.get("/admin/ads")
def admin_ads():
    ads = safe_query_all("""
        SELECT *
        FROM ads
        ORDER BY placement ASC, sort_order ASC, id DESC
    """, label="ADMIN_ADS_ERROR")

    return render_template("admin_ads.html", ads=ads)




    






@app.route("/admin/ads/new", methods=["GET", "POST"])
def admin_new_ad():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        placement = (request.form.get("placement") or "").strip()
        image_url = (request.form.get("image_url") or "").strip()
        headline = (request.form.get("headline") or "").strip()
        body = (request.form.get("body") or "").strip()
        button_text = (request.form.get("button_text") or "").strip()
        target_url = (request.form.get("target_url") or "").strip()
        is_active = 1 if request.form.get("is_active") == "1" else 0

        try:
            sort_order = int(request.form.get("sort_order") or 0)
        except ValueError:
            sort_order = 0

        if not name or not placement:
            return render_template(
                "admin_ad_form.html",
                ad=None,
                error="Name and placement are required."
            )

        execute("""
            INSERT INTO ads (
                name, placement, image_url, headline, body,
                button_text, target_url, is_active, sort_order, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            name, placement, image_url, headline, body,
            button_text, target_url, is_active, sort_order,
            datetime.utcnow().isoformat()
        ))

        return redirect(url_for("admin_ads"))

    return render_template("admin_ad_form.html", ad=None)


@app.route("/admin/ads/<int:ad_id>/edit", methods=["GET", "POST"])
def admin_edit_ad(ad_id):
    ad = query_one("SELECT * FROM ads WHERE id=?", (ad_id,))
    if not ad:
        abort(404)

    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        placement = (request.form.get("placement") or "").strip()
        image_url = (request.form.get("image_url") or "").strip()
        headline = (request.form.get("headline") or "").strip()
        body = (request.form.get("body") or "").strip()
        button_text = (request.form.get("button_text") or "").strip()
        target_url = (request.form.get("target_url") or "").strip()
        is_active = 1 if request.form.get("is_active") == "1" else 0

        try:
            sort_order = int(request.form.get("sort_order") or 0)
        except ValueError:
            sort_order = 0

        if not name or not placement:
            return render_template(
                "admin_ad_form.html",
                ad=ad,
                error="Name and placement are required."
            )

        execute("""
            UPDATE ads
            SET
                name=?,
                placement=?,
                image_url=?,
                headline=?,
                body=?,
                button_text=?,
                target_url=?,
                is_active=?,
                sort_order=?,
                updated_at=?
            WHERE id=?
        """, (
            name, placement, image_url, headline, body,
            button_text, target_url, is_active, sort_order,
            datetime.utcnow().isoformat(), ad_id
        ))

        return redirect(url_for("admin_ads"))

    return render_template("admin_ad_form.html", ad=ad)






def _account_context():
    shared_with_me = []
    users = []
    lists = SavedList.query.filter_by(user_id=current_user.id) \
        .order_by(SavedList.created_at.desc()) \
        .all()
        
        

    account_lists = []
    map_places = []

    for saved_list in lists:
        list_places = []

        for place in saved_list.places:
            listing = None

            if getattr(place, "listing_id", None):
                listing = query_one(
                    """
                    SELECT id, slug, photo_url, photo_urls_json, google_rating
                    FROM listings
                    WHERE id = :listing_id
                    LIMIT 1
                    """,
                    {"listing_id": place.listing_id}
                )

            if not listing and getattr(place, "place_id", None):
                listing = query_one(
                    """
                    SELECT id, slug, photo_url, photo_urls_json, google_rating
                    FROM listings
                    WHERE place_id = :place_id
                    LIMIT 1
                    """,
                    {"place_id": place.place_id}
                )

            if not listing and place.name:
                listing = query_one(
                    """
                    SELECT id, slug, photo_url, photo_urls_json, google_rating
                    FROM listings
                    WHERE LOWER(name) = LOWER(:name)
                    LIMIT 1
                    """,
                    {"name": place.name}
                )
                

            resolved_photo_url = place.photo_url or (listing["photo_url"] if listing else "") or ""

            resolved_photo_urls = []
            if listing and listing.get("photo_urls_json"):
                try:
                    resolved_photo_urls = json.loads(listing["photo_urls_json"]) or []
                except (TypeError, ValueError):
                    resolved_photo_urls = []
            if not resolved_photo_urls and resolved_photo_url:
                resolved_photo_urls = [resolved_photo_url]
            resolved_photo_urls = resolved_photo_urls[:10]

            place_dict = {
                "id": place.id,
                "name": place.name or "",
                "address": place.address or "",
                "website": place.website or "",
                "category": place.category or "",
                "photo_url": resolved_photo_url,
                "notes": place.notes or "",
                "latitude": place.latitude,
                "longitude": place.longitude,
                "city": (getattr(place, "city", None) or "").strip(),
                "cuisine": (getattr(place, "cuisine", None) or place.category or "").strip(),
                "place_id": getattr(place, "place_id", None) or "",
                "listing_id": listing["id"] if listing else "",
                "slug": listing["slug"] if listing else "",
                
            }

            list_places.append(place_dict)
            
            
            users = User.query.order_by(User.name.asc()).limit(50).all()

            if place.latitude is not None and place.longitude is not None:
                try:
                    lat = float(place.latitude)
                    lng = float(place.longitude)

                    map_places.append({
                        "id": place.id,
                        "name": place.name or "",
                        "lat": lat,
                        "lng": lng,
                        "address": place.address or "",
                        "website": place.website or "",
                        "category": place.category or "",
                        "photo_url": resolved_photo_url,
                        "photo_urls": resolved_photo_urls,
                        "rating": (round(float(listing["google_rating"]), 1)
                                   if listing and listing.get("google_rating") else None),
                        "city": place_dict["city"],
                        "cuisine": place_dict["cuisine"],
                        "slug": place_dict["slug"],
                    })
                except (TypeError, ValueError):
                    pass

        account_lists.append({
            "id": saved_list.id,
            "title": saved_list.title,
            "description": saved_list.description,
            "slug": saved_list.slug,
            "is_public": saved_list.is_public,
            "created_at": saved_list.created_at,
            "places": list_places,
        })
        
        
        
        
    shared_with_me = query_all("""
        SELECT
            sl.id,
            sl.status,
            sl.created_at,
            l.title,
            l.slug,
            u.name AS sender_name,
            u.email AS sender_email
        FROM shared_lists sl
        JOIN saved_list l ON l.id = sl.list_id
        JOIN "user" u ON u.id = sl.sender_id
        WHERE sl.recipient_id = :user_id
            AND sl.seen_at IS NULL
        ORDER BY sl.created_at DESC
    """, {"user_id": current_user.id}) or []

    unread_shared_count = len(shared_with_me)

    print("[ACCOUNT_MAPBOX_TOKEN]", bool(os.getenv("MAPBOX_TOKEN")), flush=True)
    print("[ACCOUNT_MAPBOX_STYLE_URL]", os.getenv("MAPBOX_STYLE_URL", ""), flush=True)
    print("[ACCOUNT_MAP_PLACES_COUNT]", len(map_places), flush=True)
    
    

    user_causes = json.loads(current_user.causes) if current_user.causes else []

    return {
        "user": current_user,
        "lists": account_lists,
        "unread_shared_count": unread_shared_count,
        "map_places": map_places,
        "shared_with_me": shared_with_me,
        "users": users,
        "mapbox_token": os.getenv("MAPBOX_TOKEN", ""),
        "mapbox_style_url": os.getenv("MAPBOX_STYLE_URL", ""),
        "user_causes": user_causes,
    }


@app.route("/account")
@login_required
def account():
    return render_template("account.html", **_account_context())


@app.route("/account/profile")
@login_required
def account_profile():
    return render_template("profile.html", **_account_context())


@app.route("/claim-business", methods=["POST"])
@login_required
def claim_business():
    place_id = request.form.get("place_id", "").strip()
    business_name = request.form.get("name", "").strip()
    address = request.form.get("address", "").strip()
    website = request.form.get("website", "").strip()
    category = request.form.get("category", "").strip()

    if not place_id or not business_name:
        flash("Missing business information.")
        return redirect(request.referrer or url_for("home"))

    existing = BusinessClaim.query.filter_by(
        user_id=current_user.id,
        place_id=place_id
    ).first()

    if existing:
        flash("You already submitted a claim for this business.")
        return redirect(request.referrer or url_for("account"))

    claim = BusinessClaim(
        user_id=current_user.id,
        place_id=place_id,
        business_name=business_name,
        address=address,
        website=website,
        category=category,
        status="pending"
    )

    db.session.add(claim)
    db.session.commit()

    flash("Your claim was submitted.")
    return redirect(url_for("account"))



@app.route("/lists/new", methods=["GET", "POST"])
@login_required
def create_list():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        is_public = request.form.get("is_public") == "1"

        if not title:
            flash("Title is required.")
            return redirect(url_for("create_list"))

        base_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        slug = f"{base_slug}-{current_user.id}"

        existing = SavedList.query.filter_by(slug=slug).first()
        if existing:
            slug = f"{slug}-{int(time.time())}"

        saved_list = SavedList(
            user_id=current_user.id,
            title=title,
            description=description,
            slug=slug,
            is_public=is_public
        )

        db.session.add(saved_list)
        db.session.commit()

        flash("List created successfully.")
        return redirect(url_for("account"))

    return render_template("create_list.html")


@app.route("/lists/<slug>")
def view_public_list(slug):
    saved_list = SavedList.query.filter_by(
        slug=slug,
        is_public=True
    ).first_or_404()

    map_places = []

    for place in saved_list.places:
        if place.latitude and place.longitude:
            map_places.append({
                "name": place.name,
                "lat": float(place.latitude),
                "lng": float(place.longitude),
                "category": place.category or "",
                "address": place.address or ""
            })

    is_saved = False

    if current_user.is_authenticated:
        is_saved = UserSavedList.query.filter_by(
            user_id=current_user.id,
            saved_list_id=saved_list.id
        ).first() is not None

    return render_template(
        "public_list.html",
        saved_list=saved_list,
        owner=saved_list.user,
        map_places=map_places,
        mapbox_token=os.environ.get("MAPBOX_TOKEN"),
        mapbox_style_url=os.environ.get(
            "MAPBOX_STYLE_URL",
            "mapbox://styles/mapbox/dark-v11"
        ),
        is_saved=is_saved
    )
    
    
    
    
@app.post("/notifications/mark-seen")
@login_required
def mark_notifications_seen():
    execute("""
        UPDATE shared_lists
        SET seen_at = CURRENT_TIMESTAMP
        WHERE recipient_id = :user_id
          AND seen_at IS NULL
    """, {"user_id": current_user.id})

    return {"ok": True}
    


@app.post("/lists/invite")
@login_required
def send_list_invite():
    list_id = request.form.get("list_id")
    recipient = request.form.get("recipient", "").strip()

    saved_list = SavedList.query.filter_by(
        id=list_id,
        user_id=current_user.id
    ).first_or_404()

    share_url = url_for("view_public_list", slug=saved_list.slug, _external=True)

    print("[LIST_INVITE]", recipient, share_url, flush=True)

    flash("Invite ready to send.")
    return redirect(url_for("account"))


@app.post("/listing/<slug>/comments")
def add_listing_comment(slug):
    # NOTE: this used to build its SQL with "?" placeholders and a
    # positional tuple, which query_one()/execute() haven't accepted since
    # the switch to named (:param) SQLAlchemy params -- normalize_params()
    # raises on anything that isn't a dict, so every submission of this
    # form was hitting a 500 instead of actually saving. Fixed in passing
    # while wiring up the Discover panel's own "Messages of support".
    listing = query_one("""
        SELECT *
        FROM listings
        WHERE slug = :slug AND status = 'published'
    """, {"slug": slug})

    if not listing:
        abort(404)

    author_name = (request.form.get("author_name") or "").strip()
    author_email = (request.form.get("author_email") or "").strip()
    body = (request.form.get("body") or "").strip()

    try:
        rating = int(request.form.get("rating") or 5)
    except ValueError:
        rating = 5

    if rating < 1:
        rating = 1
    if rating > 5:
        rating = 5

    if not author_name or not body:
        return redirect(url_for("listing_page", slug=slug))

    execute("""
        INSERT INTO listing_comments (
            listing_id, author_name, author_email, body, rating, is_approved, created_at
        )
        VALUES (
            :listing_id, :author_name, :author_email, :body, :rating, 1, CURRENT_TIMESTAMP
        )
    """, {
        "listing_id": listing["id"],
        "author_name": author_name,
        "author_email": author_email or None,
        "body": body,
        "rating": rating,
    })

    return redirect(url_for("listing_page", slug=slug))


@app.post("/api/listing/<slug>/messages")
def add_listing_message_api(slug):
    """AJAX twin of add_listing_comment() above, for the Discover map
    panel's inline "Messages of support" section -- posts a message and
    returns it as JSON instead of redirecting, so the panel never has to
    navigate away from the map to let someone leave a note."""
    listing = query_one(
        "SELECT * FROM listings WHERE slug = :slug AND status = 'published'",
        {"slug": slug}
    )
    if not listing:
        return jsonify({"error": "Not found"}), 404

    data = request.get_json(silent=True) or {}
    author_name = (data.get("author_name") or "").strip()[:80]
    body = (data.get("body") or "").strip()[:2000]

    if not author_name or not body:
        return jsonify({"error": "Please add your name and a short message."}), 400

    execute(
        """
        INSERT INTO listing_comments (
            listing_id, author_name, body, rating, is_approved, created_at
        )
        VALUES (
            :listing_id, :author_name, :body, 5, 1, CURRENT_TIMESTAMP
        )
        """,
        {
            "listing_id": listing["id"],
            "author_name": author_name,
            "body": body,
        }
    )

    return jsonify({
        "ok": True,
        "message": {
            "author_name": author_name,
            "body": body,
            "created_at": datetime.utcnow().isoformat()
        }
    })



@app.post("/admin/ads/<int:ad_id>/delete")
def admin_delete_ad(ad_id):
    execute("DELETE FROM ads WHERE id=?", (ad_id,))
    return redirect(url_for("admin_ads"))


from models import db, User, SavedList, SavedPlace, BusinessClaim


@app.route("/lists/<int:list_id>/save-place", methods=["POST"])
@login_required
def save_place_to_list(list_id):
    saved_list = SavedList.query.filter_by(
        id=list_id,
        user_id=current_user.id
    ).first_or_404()

    name = request.form.get("name", "").strip()
    address = request.form.get("address", "").strip()
    website = request.form.get("website", "").strip()
    category = request.form.get("category", "").strip()
    photo_url = request.form.get("photo_url", "").strip()
    notes = request.form.get("notes", "").strip()
    city = request.form.get("city", "").strip()
    cuisine = request.form.get("cuisine", "").strip()

    listing_id = request.form.get("listing_id")
    place_id = request.form.get("place_id")

    latitude = request.form.get("latitude")
    longitude = request.form.get("longitude")

    print("[SAVE_PLACE_FORM]", {
        "name": name,
        "address": address,
        "listing_id": listing_id,
        "place_id": place_id,
        "latitude": latitude,
        "longitude": longitude,
    }, flush=True)

    if not name:
        flash("Place name is required.")
        return redirect(url_for("account"))

    saved_place = SavedPlace(
        saved_list_id=saved_list.id,
        listing_id=int(listing_id) if listing_id else None,
        place_id=place_id or None,
        name=name,
        address=address,
        website=website,
        category=category,
        photo_url=photo_url,
        notes=notes,
        city=city or None,
        cuisine=cuisine or category or None,
        latitude=float(latitude) if latitude else None,
        longitude=float(longitude) if longitude else None,
    )

    try:
        db.session.add(saved_place)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        print("[SAVE_PLACE_ERROR]", name, str(e), flush=True)
        return "Could not save this place.", 500

    print("[SAVED_PLACE_ROW]", {
        "id": saved_place.id,
        "name": saved_place.name,
        "latitude": saved_place.latitude,
        "longitude": saved_place.longitude,
    }, flush=True)

    flash("Place saved to your list.")
    return redirect(url_for("account"))





@app.route("/admin/pages/new", methods=["GET", "POST"])
def admin_new_page():
    if request.method == "POST":
        slug = (request.form.get("slug") or "").strip()
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        card_image_url = (request.form.get("card_image_url") or "").strip()
        template = (request.form.get("template") or "landing_default").strip()
        status = (request.form.get("status") or "draft").strip()
        tag_title = (request.form.get("tag_title") or "").strip()
        hero_title = (request.form.get("hero_title") or "").strip()

        if not slug or not title:
            return render_template("admin_page_form.html", error="Slug and Title are required.", page=None, sections=[])

        try:
            execute("""
                INSERT INTO pages (
                slug, title, description, card_image_url, template, status, tag_title, hero_title, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                slug, title, description, card_image_url, template, status,
                tag_title, hero_title, datetime.utcnow().isoformat()
            ))
        except sqlite3.IntegrityError:
            return render_template("admin_page_form.html", error="That slug is already taken.", page=None, sections=[])

        return redirect(url_for("admin_home"))

    return render_template("admin_page_form.html", page=None, sections=[])


@app.route("/admin/pages/<int:page_id>/edit", methods=["GET", "POST"])
def admin_edit_page(page_id):
    slug = slugify(request.form.get("slug"))
    page = query_one("SELECT * FROM pages WHERE id=?", (page_id,))
    if not page:
        abort(404)

    if request.method == "POST":
        slug = (request.form.get("slug") or "").strip()
        title = (request.form.get("title") or "").strip()
        description = (request.form.get("description") or "").strip()
        template = (request.form.get("template") or "landing_default").strip()
        card_image_url = (request.form.get("card_image_url") or "").strip()
        status = (request.form.get("status") or "draft").strip()
        tag_title = (request.form.get("tag_title") or "").strip()
        hero_title = (request.form.get("hero_title") or "").strip()

        if not slug or not title:
            sections = query_all("""
                SELECT id, sort_order, section_type, heading, body, media_path, media_alt, media_caption
                FROM sections
                WHERE page_id=?
                ORDER BY sort_order ASC, id ASC
            """, (page_id,))
            return render_template("admin_page_form.html", error="Slug and Title are required.", page=page, sections=sections)

        try:
            execute("""
                UPDATE pages
                SET slug=?, title=?, description=?, card_image_url=?, template=?, status=?,
                    tag_title=?, hero_title=?, updated_at=?
                WHERE id=?
            """, (
                slug, title, description, card_image_url, template, status,
                tag_title, hero_title, datetime.utcnow().isoformat(), page_id
            ))
        except sqlite3.IntegrityError:
            sections = query_all("""
                SELECT id, sort_order, section_type, heading, body, media_path, media_alt, media_caption
                FROM sections
                WHERE page_id=?
                ORDER BY sort_order ASC, id ASC
            """, (page_id,))
            return render_template("admin_page_form.html", error="That slug is already taken.", page=page, sections=sections)

        return redirect(url_for("admin_home"))

    sections = query_all("""
        SELECT id, sort_order, section_type, heading, body, media_path, media_alt, media_caption
        FROM sections
        WHERE page_id=?
        ORDER BY sort_order ASC, id ASC
    """, (page_id,))

    return render_template("admin_page_form.html", page=page, sections=sections)


@app.route('/admin/listings/<int:id>/delete', methods=['POST'])
def delete_listing(id):
    try:
        execute("DELETE FROM listings WHERE id = ?", (id,))
        return redirect('/admin/listings')
    except Exception as e:
        print("[DELETE_LISTING_ERROR]", str(e), flush=True)
        return "Error deleting listing", 500


@app.route('/admin/listings/<int:id>/make-featured', methods=['POST'])
def make_featured(id):
    try:
        execute("UPDATE listings SET featured = 1 WHERE id = ?", (id,))
        return redirect('/admin/listings')
    except Exception as e:
        print("[MAKE_FEATURED_ERROR]", str(e), flush=True)
        return "Error making listing featured", 500


@app.route('/admin/listings/<int:id>/remove-featured', methods=['POST'])
def remove_featured(id):
    try:
        execute("UPDATE listings SET featured = 0 WHERE id = ?", (id,))
        return redirect('/admin/listings')
    except Exception as e:
        print("[REMOVE_FEATURED_ERROR]", str(e), flush=True)
        return "Error removing featured status", 500
    
    
    
    
    












@app.route("/my-lists/<int:list_id>")
@login_required
def my_list_detail(list_id):
    saved_list = SavedList.query.filter_by(
        id=list_id,
        user_id=current_user.id
    ).first_or_404()

    map_places = []

    for place in saved_list.places:
        if place.latitude is None or place.longitude is None:
            continue

        try:
            lat = float(place.latitude)
            lng = float(place.longitude)
        except (TypeError, ValueError):
            continue

        map_places.append({
            "name": place.name or "",
            "lat": lat,
            "lng": lng,
            "address": place.address or "",
            "website": place.website or "",
            "category": place.category or "",
            "photo_url": place.photo_url or ""
        })

    return render_template(
        "my_list_detail.html",
        saved_list=saved_list,
        map_places=map_places,
        mapbox_token=os.getenv("MAPBOX_TOKEN", ""),
        mapbox_style_url=os.getenv("MAPBOX_STYLE_URL", "")
    )


@app.post("/admin/pages/<int:page_id>/hero/update")
def admin_update_hero(page_id):
    page = query_one("SELECT id FROM pages WHERE id=?", (page_id,))
    if not page:
        abort(404)

    tag_title = (request.form.get("tag_title") or "").strip()
    hero_title = (request.form.get("hero_title") or "").strip()

    execute("""
        UPDATE pages
        SET tag_title = ?, hero_title = ?, updated_at = ?
        WHERE id = ?
    """, (tag_title, hero_title, datetime.utcnow().isoformat(), page_id))

    return redirect(url_for("admin_edit_page", page_id=page_id))



    
    



@app.post("/admin/pages/<int:page_id>/sections/add")
def admin_add_section(page_id):
    page = query_one("SELECT id FROM pages WHERE id=?", (page_id,))
    if not page:
        abort(404)

    section_type = (request.form.get("section_type") or "paragraph").strip()
    heading = (request.form.get("heading") or "").strip()
    body = (request.form.get("body") or "").strip()
    custom_html = (request.form.get("custom_html") or "").strip()
    submit_kind = (request.form.get("submit_kind") or "section").strip()

    media_path = None
    media_alt = (request.form.get("media_alt") or "").strip()
    media_caption = (request.form.get("media_caption") or "").strip()
    file = request.files.get("media_file")

    if submit_kind == "image_only":
        section_type = "image"

    if section_type == "html":
        body = custom_html

    if file and file.filename:
        if not allowed_file(file.filename):
            return redirect(url_for("admin_edit_page", page_id=page_id))

        filename = secure_filename(file.filename)
        name, ext = os.path.splitext(filename)
        final_name = f"{name}_{int(datetime.utcnow().timestamp())}{ext}"
        save_path = os.path.join(UPLOAD_FOLDER, final_name)
        file.save(save_path)
        media_path = f"/static/uploads/{final_name}"

    if section_type in ("paragraph", "heading_paragraph") and not body:
        return redirect(url_for("admin_edit_page", page_id=page_id))
    if section_type == "html" and not body:
        return redirect(url_for("admin_edit_page", page_id=page_id))
    if section_type == "image" and not media_path:
        return redirect(url_for("admin_edit_page", page_id=page_id))

    sort_order = next_sort_order(page_id)

    execute("""
        INSERT INTO sections (
            page_id, sort_order, section_type, heading, body,
            media_path, media_alt, media_caption, updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        page_id, sort_order, section_type,
        heading, body,
        media_path, media_alt, media_caption,
        datetime.utcnow().isoformat()
    ))

    return redirect(url_for("admin_edit_page", page_id=page_id))


@app.post("/admin/pages/<int:page_id>/sections/<int:section_id>/update")
def admin_update_section(page_id, section_id):
    heading = (request.form.get("heading") or "").strip()
    body = (request.form.get("body") or "").strip()
    section_type = (request.form.get("section_type") or "paragraph").strip()

    if not body:
        return redirect(url_for("admin_edit_page", page_id=page_id))

    execute("""
        UPDATE sections
        SET section_type=?, heading=?, body=?, updated_at=?
        WHERE id=? AND page_id=?
    """, (section_type, heading, body, datetime.utcnow().isoformat(), section_id, page_id))

    return redirect(url_for("admin_edit_page", page_id=page_id))


@app.post("/admin/pages/<int:page_id>/sections/<int:section_id>/delete")
def admin_delete_section(page_id, section_id):
    execute("DELETE FROM sections WHERE id=? AND page_id=?", (section_id, page_id))
    return redirect(url_for("admin_edit_page", page_id=page_id))


@app.post("/admin/pages/<int:page_id>/sections/<int:section_id>/move")
def admin_move_section(page_id, section_id):
    direction = request.form.get("direction")  # "up" or "down"

    current = query_one("SELECT id, sort_order FROM sections WHERE id=? AND page_id=?", (section_id, page_id))
    if not current:
        abort(404)

    if direction == "up":
        neighbor = query_one("""
            SELECT id, sort_order FROM sections
            WHERE page_id=? AND sort_order < ?
            ORDER BY sort_order DESC
            LIMIT 1
        """, (page_id, current["sort_order"]))
    else:
        neighbor = query_one("""
            SELECT id, sort_order FROM sections
            WHERE page_id=? AND sort_order > ?
            ORDER BY sort_order ASC
            LIMIT 1
        """, (page_id, current["sort_order"]))

    if not neighbor:
        return redirect(url_for("admin_edit_page", page_id=page_id))

    execute("UPDATE sections SET sort_order=?, updated_at=? WHERE id=?",
            (neighbor["sort_order"], datetime.utcnow().isoformat(), current["id"]))
    execute("UPDATE sections SET sort_order=?, updated_at=? WHERE id=?",
            (current["sort_order"], datetime.utcnow().isoformat(), neighbor["id"]))

    return redirect(url_for("admin_edit_page", page_id=page_id))


@app.post("/admin/pages/<int:page_id>/delete")
def admin_delete_page(page_id):
    execute("DELETE FROM pages WHERE id=?", (page_id,))
    return redirect(url_for("admin_home"))



import urllib.parse

@app.get("/p/<slug>")
def public_page(slug):
    page = safe_query_one("""
        SELECT *
        FROM pages
        WHERE slug = ? AND status = 'published'
    """, (slug,), label="PUBLIC_PAGE_ERROR")

    if not page:
        abort(404)

    sections = safe_query_all("""
        SELECT *
        FROM sections
        WHERE page_id = ?
        ORDER BY sort_order ASC, id ASC
    """, (page["id"],), label="PUBLIC_PAGE_SECTIONS_ERROR")

    directory_meta = safe_query_one("""
        SELECT *
        FROM directory_page_meta
        WHERE page_id = ?
    """, (page["id"],), label="PUBLIC_PAGE_META_ERROR")

    directory_listings = []
    directory_intro = None

    if directory_meta:
        directory_intro = directory_meta["intro_text"]

        directory_listings = safe_query_all("""
            SELECT *
            FROM listings
            WHERE status = 'published'
              AND LOWER(city) = LOWER(?)
              AND LOWER(state) = LOWER(?)
              AND LOWER(category) LIKE LOWER(?)
            ORDER BY featured DESC, name ASC
            LIMIT 50
        """, (
            directory_meta["city"],
            directory_meta["state"],
            f"%{directory_meta['category']}%"
        ), label="PUBLIC_PAGE_LISTINGS_ERROR")

    template_name = page["template"] or "landing_default"
    if not template_name.endswith(".html"):
        template_name = f"{template_name}.html"

    return render_template(
        template_name,
        page=page,
        sections=sections,
        directory_meta=directory_meta,
        directory_intro=directory_intro,
        directory_listings=directory_listings
    )
    
    
    
    



# -----------------------
# World map API
# -----------------------
@app.get("/api/world-map")
def api_world_map():
    data = {
        "City": ["New York", "London", "Tokyo", "Paris", "Sydney", "Cairo", "Moscow", "Rio de Janeiro", "Beijing", "Los Angeles", "Vienna"],
        "Country": ["USA", "UK", "Japan", "France", "Australia", "Egypt", "Russia", "Brazil", "China", "USA", "Austria"],
        "Latitude": [40.7128, 51.5074, 35.6762, 48.8566, -33.8688, 30.0444, 55.7558, -22.9068, 39.9042, 34.0522, 48.2081],
        "Longitude": [-74.0060, -0.1278, 139.6503, 2.3522, 151.2093, 31.2357, 37.6173, -43.1729, 116.4074, -118.2437, 16.3713]
    }
    df = pd.DataFrame(data)

    fig = px.scatter_mapbox(
        df,
        lat="Latitude",
        lon="Longitude",
        hover_name="City",
        hover_data=["Country"],
        zoom=1,
        height=600
    )

    routes = [
        ["New York", "Moscow"],
        ["Sydney", "Los Angeles"],
        ["Sydney", "Moscow"],
        ["New York", "Los Angeles"],
    ]
    colors = ['blue', 'green', 'purple', 'orange', 'yellow']

    for i, route in enumerate(routes):
        line_df = df[df["City"].isin(route)].copy()
        line_df["order"] = line_df["City"].apply(lambda x: route.index(x))
        line_df = line_df.sort_values("order")

        fig.add_trace(go.Scattermapbox(
            lat=line_df["Latitude"],
            lon=line_df["Longitude"],
            mode="lines+markers",
            marker=go.scattermapbox.Marker(size=10, color="red"),
            line=go.scattermapbox.Line(width=2, color=colors[i]),
            name=f"Route {i+1}"
        ))

    fig.update_layout(showlegend=False, mapbox_style="carto-darkmatter")
    fig.update_layout(margin={"r": 0, "t": 0, "l": 0, "b": 0})

    return jsonify(fig.to_dict())


# -----------------------
# AI Generate Route (drop-in, fixed control flow)
# -----------------------



@app.post("/admin/pages/<int:page_id>/ai-generate")
def admin_ai_generate(page_id):
    page = query_one("SELECT * FROM pages WHERE id=?", (page_id,))
    if not page:
        abort(404)

    topic = (request.form.get("topic") or page["title"] or "").strip()
    audience = (request.form.get("audience") or "general readers").strip()
    tone = (request.form.get("tone") or "clear, practical, confident").strip()

    if not topic:
        return jsonify({"error": "Please provide a topic."}), 400

    job_id = str(uuid.uuid4())
    AI_JOBS[job_id] = {
        "status": "queued",
        "result": None,
        "error": None,
        "created_at": time.time(),
    }

    AI_EXECUTOR.submit(_run_ai_job, job_id, page_id, topic, audience, tone)

    # include poll_url so the frontend doesn't have to guess
    return jsonify({"job_id": job_id, "poll_url": f"/admin/ai-jobs/{job_id}"}), 202



# -----------------------
# Map-only pages other sites can embed (the media site's Interactive map block)
# -----------------------
from embed_maps import register_embed_routes
register_embed_routes(app, SavedList, query_one)

# One shopping plaza on its own page, every store pinned: /plaza/<slug> (plaza_maps.py; plazas are in plazas.py)
from plaza_maps import register_plaza_routes
register_plaza_routes(app)


# -----------------------
# Run
# -----------------------
# "Add my place": your own listings from your phone (my_place.py, /admin/my-place)
from my_place import register_my_place
register_my_place(app, engine, cloudinary.uploader)


# Every /admin page and action is for the owner only -- the same rule as "Add my place" (my_place.is_owner):
# a signed-in account whose role is "admin" or whose email is in ADMIN_EMAILS. Signed out -> the login page
# (and back here afterwards); signed in as anyone else -> 403. One check here covers every /admin route,
# including ones added later, so none can be left open by a missing decorator.
@app.before_request
def _owner_only_admin():
    path = request.path or ""
    if path != "/admin" and not path.startswith("/admin/"):
        return None
    from my_place import is_owner
    if not getattr(current_user, "is_authenticated", False):
        return redirect(url_for("login", next=request.full_path.rstrip("?")))
    if not is_owner():
        abort(403)
    return None


if __name__ == "__main__":
    init_db()
    create_admin_if_missing("you@example.com", "ChangeMe123!")
    app.run(debug=True, use_reloader=False, port=8525)