
import os
import re
import csv
import io
import json
import secrets
import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from functools import wraps
from urllib.parse import quote

from flask import (
    Flask, abort, flash, g, make_response, redirect,
    render_template_string, request, session, url_for
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# =========================================================
# CONFIGURATION
# =========================================================

ROOT = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("DATABASE_PATH", ROOT / "biashara_buddy.db"))
UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", ROOT / "static" / "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)

app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=604800
)

CATEGORIES = [
    "Food", "Beauty", "Fashion",
    "Electronics", "Services", "Other"
]

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

# =========================================================
# DATABASE
# =========================================================

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shops (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT DEFAULT '',
    location TEXT DEFAULT '',
    whatsapp TEXT NOT NULL,
    mpesa_till TEXT DEFAULT '',
    image TEXT DEFAULT '',
    views INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    price INTEGER NOT NULL CHECK(price >= 0),
    stock INTEGER DEFAULT 0 CHECK(stock >= 0),
    image TEXT DEFAULT '',
    active INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL,
    delivery_location TEXT DEFAULT '',
    items_json TEXT NOT NULL,
    total INTEGER NOT NULL,
    status TEXT DEFAULT 'Pending',
    payment_status TEXT DEFAULT 'Not verified',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    customer_name TEXT NOT NULL,
    stars INTEGER NOT NULL CHECK(stars BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_shops_user ON shops(user_id);
CREATE INDEX IF NOT EXISTS idx_products_shop ON products(shop_id);
CREATE INDEX IF NOT EXISTS idx_orders_shop ON orders(shop_id);
"""

def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(error=None):
    conn = g.pop("db", None)
    if conn:
        conn.close()

def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA)
    conn.close()

init_db()

# =========================================================
# SECURITY AND HELPERS
# =========================================================

@app.before_request
def csrf_setup():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)

@app.before_request
def csrf_check():
    if request.method == "POST":
        sent = request.form.get("_csrf", "")
        expected = session.get("_csrf", "")
        if not sent or not secrets.compare_digest(sent, expected):
            abort(400, "Your security token expired. Refresh and try again.")

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None

    return db().execute(
        "SELECT id,name,email FROM users WHERE id=?",
        (uid,)
    ).fetchone()

@app.context_processor
def globals_context():
    return {
        "csrf": session.get("_csrf", ""),
        "current_user": current_user(),
        "categories": CATEGORIES,
        "money": money
    }

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def owned_shop(shop_id):
    shop = db().execute(
        "SELECT * FROM shops WHERE id=? AND user_id=?",
        (shop_id, session.get("user_id"))
    ).fetchone()

    if not shop:
        abort(404)

    return shop

def money(value):
    return f"KSh {int(value):,}"

def clean_phone(value):
    digits = re.sub(r"\D", "", value or "")

    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]

    if digits.startswith("7") and len(digits) == 9:
        digits = "254" + digits

    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise ValueError("Enter a valid Kenyan mobile number.")

    return digits

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )

def save_image(field="image"):
    file = request.files.get(field)

    if not file or not file.filename:
        return ""

    if not allowed_file(file.filename):
        raise ValueError("Upload PNG, JPG, JPEG or WEBP images only.")

    ext = file.filename.rsplit(".", 1)[1].lower()
    filename = secure_filename(f"{secrets.token_hex(16)}.{ext}")

    file.save(UPLOAD_DIR / filename)

    return f"/static/uploads/{filename}"

# =========================================================
# DESIGN SYSTEM
# =========================================================

BASE = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">

<meta name="theme-color" content="#087443">
<meta name="description" content="Discover Kenyan businesses, products and services with Biashara Buddy.">

<title>{{ title or 'Biashara Buddy' }}</title>

<link rel="manifest" href="{{ url_for('manifest') }}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css">

<style>
:root {
    --green:#087443;
    --dark:#073d29;
    --lime:#c9f27c;
    --mint:#eaf8ef;
    --ink:#15251c;
    --muted:#748178;
    --line:#e5ece7;
    --bg:#f6f9f7;
    --white:#ffffff;
    --shadow:0 12px 35px rgba(10,55,30,.07);
}

* {box-sizing:border-box}

body {
    margin:0;
    background:var(--bg);
    color:var(--ink);
    font-family:Inter,Arial,sans-serif;
}

a {text-decoration:none;color:inherit}

button,input,textarea,select {font:inherit}

.topbar {
    background:white;
    border-bottom:1px solid var(--line);
    position:sticky;
    top:0;
    z-index:100;
}

.nav {
    max-width:1200px;
    margin:auto;
    min-height:75px;
    padding:12px 20px;
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:18px;
}

.logo {
    font-size:23px;
    font-weight:900;
    color:var(--dark);
    letter-spacing:-1px;
    white-space:nowrap;
}

.logo span {color:var(--green)}

.navlinks {
    display:flex;
    align-items:center;
    gap:5px;
    flex-wrap:wrap;
}

.navlinks a {
    padding:10px 12px;
    border-radius:10px;
    color:#42544a;
    font-size:13px;
    font-weight:700;
}

.navlinks a:hover {
    background:var(--mint);
    color:var(--green);
}

.navlinks .nav-cta {
    background:var(--green);
    color:white;
}

.menu-toggle {
    display:none;
    background:var(--mint);
    color:var(--green);
    border:0;
    padding:10px 13px;
    border-radius:10px;
    cursor:pointer;
}

.wrap {
    max-width:1200px;
    padding:25px 20px;
    margin:auto;
}

.hero {
    background:linear-gradient(120deg,#073d29,#087443 70%,#16a66a);
    color:white;
    border-radius:27px;
    padding:55px 45px;
    position:relative;
    overflow:hidden;
}

.hero:after {
    content:"";
    position:absolute;
    width:320px;
    height:320px;
    border-radius:50%;
    border:55px solid rgba(
