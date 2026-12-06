import os
import re
import csv
import io
import sqlite3
import secrets
import json
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import quote

from flask import (
    Flask, abort, flash, g, make_response, redirect,
    render_template_string, request, session, url_for
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

# ============================================================
# BIASHARA BUDDY MAX
# ============================================================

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
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 7,
)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

CATEGORIES = [
    "Food",
    "Beauty",
    "Fashion",
    "Electronics",
    "Services",
    "Other"
]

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
    description TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    whatsapp TEXT NOT NULL,
    mpesa_till TEXT NOT NULL DEFAULT '',
    image TEXT NOT NULL DEFAULT '',
    views INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    price INTEGER NOT NULL CHECK(price >= 0),
    stock INTEGER NOT NULL DEFAULT 0 CHECK(stock >= 0),
    image TEXT NOT NULL DEFAULT '',
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
    customer_name TEXT NOT NULL,
    customer_phone TEXT NOT NULL,
    delivery_location TEXT NOT NULL DEFAULT '',
    items_json TEXT NOT NULL,
    total INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending',
    payment_status TEXT NOT NULL DEFAULT 'Not verified',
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


# ============================================================
# DATABASE
# ============================================================

def now():
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


# ============================================================
# SECURITY AND AUTHENTICATION
# ============================================================

@app.before_request
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)


@app.before_request
def enforce_csrf():
    if request.method == "POST":
        sent = request.form.get("_csrf", "")
        expected = session.get("_csrf", "")

        if not sent or not secrets.compare_digest(sent, expected):
            abort(400, "Security token expired. Refresh the page and try again.")


def current_user():
    uid = session.get("user_id")

    if not uid:
        return None

    return db().execute(
        "SELECT id,name,email FROM users WHERE id=?",
        (uid,)
    ).fetchone()


@app.context_processor
def inject_globals():
    return {
        "csrf": session.get("_csrf", ""),
        "current_user": current_user(),
        "money": money,
        "categories": CATEGORIES
    }


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login", next=request.path))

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


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def allowed_file(filename):
    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def save_image(field="image"):
    f = request.files.get(field)

    if not f or not f.filename:
        return ""

    if not allowed_file(f.filename):
        raise ValueError("Use a PNG, JPG, JPEG or WEBP image.")

    ext = f.filename.rsplit(".", 1)[1].lower()
    filename = secure_filename(f"{secrets.token_hex(12)}.{ext}")

    f.save(UPLOAD_DIR / filename)

    return f"/static/uploads/{filename}"


def clean_phone(value):
    digits = re.sub(r"\D", "", value or "")

    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]

    if digits.startswith("7") and len(digits) == 9:
        digits = "254" + digits

    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise ValueError(
            "Enter a valid Kenyan mobile number, e.g. 254712345678."
        )

    return digits


def money(value):
    return f"KSh {int(value):,}"


def page(body, title="Biashara Buddy MAX"):
    return render_template_string(BASE, body=body, title=title)


# ============================================================
# WEBSITE DESIGN
# ============================================================

BASE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#087443">

<title>{{ title or 'Biashara Buddy MAX' }}</title>

<link rel="manifest" href="{{ url_for('manifest') }}">
<link rel="preconnect" href="https://fonts.googleapis.com">

<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">

<style>
:root {
    --green:#087443;
    --mint:#e9f8ef;
    --ink:#12251c;
    --muted:#687970;
    --line:#e2ebe5;
    --bg:#f5f8f6;
}

* {
    box-sizing:border-box;
}

body {
    margin:0;
    background:var(--bg);
    color:var(--ink);
    font-family:Inter,Arial,sans-serif;
}

a {
    color:var(--green);
    text-decoration:none;
}

header {
    background:#fff;
    border-bottom:1px solid var(--line);
    position:sticky;
    top:0;
    z-index:9;
}

.nav {
    max-width:1120px;
    margin:auto;
    padding:13px 18px;
    display:flex;
    align-items:center;
    justify-content:space-between;
    gap:12px;
    flex-wrap:wrap;
}

.brand {
    font-size:20px;
    font-weight:900;
    color:var(--ink);
}

.brand span {
    color:var(--green);
}

nav {
    display:flex;
    gap:7px;
    flex-wrap:wrap;
    align-items:center;
}

nav a {
    padding:9px 12px;
    border-radius:999px;
    color:#33483c;
    font-size:13px;
    font-weight:700;
}

nav a:hover {
    background:var(--mint);
}

.wrap {
    max-width:1120px;
    margin:28px auto;
    padding:0 18px;
}

.hero {
    background:linear-gradient(125deg,#102a20,#087443 72%,#1db56b);
    color:white;
    padding:34px;
    border-radius:26px;
}

.hero h1 {
    font-size:clamp(30px,5vw,48px);
    line-height:1.06;
    margin:0 0 12px;
    letter-spacing:-1.5px;
}

.hero p {
    color:#e2f8ea;
    max-width:700px;
    line-height:1.65;
}

.grid {
    display:grid;
    grid-template-columns:repeat(3,minmax(0,1fr));
    gap:17px;
    margin:20px 0;
}

.grid.two {
    grid-template-columns:repeat(2,minmax(0,1fr));
}

.card {
    background:#fff;
    border:1px solid var(--line);
    border-radius:20px;
    overflow:hidden;
    box-shadow:0 8px 24px #173b2510;
}

.pad {
    padding:20px;
}

.card img {
    width:100%;
    height:190px;
    object-fit:cover;
    background:#e7efe9;
}

.muted {
    color:var(--muted);
}

.small {
    font-size:13px;
}

.price {
    font-size:22px;
    font-weight:900;
    color:var(--green);
}

.btn {
    display:inline-flex;
    align-items:center;
    justify-content:center;
    gap:8px;
    background:var(--green);
    color:white;
    padding:12px 17px;
    border:0;
    border-radius:12px;
    font-weight:800;
    cursor:pointer;
    font-size:14px;
}

.btn:hover {
    filter:brightness(.94);
}

.btn.dark {
    background:#14291e;
}

.btn.light {
    background:var(--mint);
    color:var(--green);
}

.btn.red {
    background:#b42318;
}

.btn.block {
    width:100%;
    margin-top:9px;
}

.actions {
    display:flex;
    gap:9px;
    flex-wrap:wrap;
    margin-top:15px;
}

input,textarea,select {
    width:100%;
    padding:13px 14px;
    border:1px solid #d8e4dc;
    border-radius:11px;
    background:white;
    font:inherit;
    margin:6px 0 14px;
}

textarea {
    min-height:100px;
    resize:vertical;
}

label {
    font-weight:700;
    font-size:13px;
}

.form-card {
    max-width:680px;
    margin:22px auto;
    background:#fff;
    padding:25px;
    border:1px solid var(--line);
    border-radius:22px;
}

.flash {
    padding:12px 15px;
    border-radius:12px;
    margin:10px 0;
    background:#e9f8ef;
}

.flash.error {
    background:#fff0ed;
    color:#a12618;
}

.flash.warning {
    background:#fff6dc;
    color:#775300;
}

.stats {
    display:grid;
    grid-template-columns:repeat(4,1fr);
    gap:12px;
    margin:18px 0;
}

.stat {
    background:#fff;
    padding:18px;
    border:1px solid var(--line);
    border-radius:16px;
}

.stat b {
    display:block;
    font-size:25px;
    margin-bottom:5px;
}

table {
    width:100%;
    border-collapse:collapse;
    background:white;
    border-radius:14px;
    overflow:hidden;
}

th,td {
    text-align:left;
    padding:12px;
    border-bottom:1px solid var(--line);
    font-size:13px;
}

th {
    background:#f0f7f2;
}

.tag {
    display:inline-block;
    background:var(--mint);
    color:var(--green);
    border-radius:999px;
    padding:5px 9px;
    font-size:11px;
    font-weight:800;
}

footer {
    text-align:center;
    padding:35px 15px;
    color:var(--muted);
    font-size:13px;
}

.notice {
    padding:14px;
    border-radius:14px;
    background:#eff6ff;
    color:#194b79;
    margin:14px 0;
}

@media(max-width:850px) {
    .grid {
        grid-template-columns:repeat(2,minmax(0,1fr));
    }

    .stats {
        grid-template-columns:repeat(2,1fr);
    }
}

@media(max-width:560px) {
    .grid,.grid.two {
        grid-template-columns:1fr;
    }

    .hero {
        padding:25px;
    }

    .wrap {
        margin:18px auto;
        padding:0 13px;
    }

    .stats {
        grid-template-columns:1fr 1fr;
    }

    .nav {
        align-items:flex-start;
    }
}
</style>
</head>

<body>

<header>
<div class="nav">

<a class="brand" href="{{ url_for('home') }}">
🛍️ Biashara <span>Buddy MAX</span>
</a>

<nav>
<a href="{{ url_for('home') }}">Explore</a>
<a href="{{ url_for('create_shop') }}">Create shop</a>

{% if current_user %}
<a href="{{ url_for('dashboard') }}">Dashboard</a>
<a href="{{ url_for('logout') }}">Logout</a>
{% else %}
<a href="{{ url_for('login') }}">Login</a>
<a href="{{ url_for('register') }}">Sign up</a>
{% endif %}

<a href="{{ url_for('assistant') }}">Business assistant</a>
</nav>

</div>
</header>

<main class="wrap">

{% with messages=get_flashed_messages(with_categories=true) %}
{% for category,message in messages %}
<div class="flash {{ category }}">{{ message }}</div>
{% endfor %}
{% endwith %}

{{ body|safe }}

</main>

<footer>
Biashara Buddy MAX · Built for Kenyan businesses 🇰🇪
<br>
<span class="small">WhatsApp orders · Business tools · Local discovery</span>
</footer>

</body>
</html>
"""


# ============================================================
# HOME PAGE AND BUSINESS SEARCH
# ============================================================

@app.route("/")
def home():
    q = (request.args.get("q") or "").strip()
    cat = request.args.get("cat", "All")

    sql = """
        SELECT s.*,
        (SELECT COUNT(*) FROM products p
         WHERE p.shop_id=s.id AND p.active=1) product_count,
        (SELECT ROUND(AVG(stars),1) FROM reviews r
         WHERE r.shop_id=s.id) rating
        FROM shops s WHERE 1=1
    """

    args = []

    if cat in CATEGORIES:
        sql += " AND s.category=?"
        args.append(cat)

    if q:
        like = f"%{q}%"

        sql += """
            AND (
                s.name LIKE ?
                OR s.description LIKE ?
                OR s.location LIKE ?
                OR EXISTS(
                    SELECT 1 FROM products p
                    WHERE p.shop_id=s.id AND p.name LIKE ?
                )
            )
        """

        args += [like, like, like, like]

    sql += " ORDER BY s.created_at DESC"

    shops = db().execute(sql, args).fetchall()

    body = render_template_string("""
    <section class="hero">
        <span class="tag">KENYA'S SMALL BUSINESS PLATFORM</span>

        <h1>Take your biashara<br>to the next level.</h1>

        <p>
        Create your online shop, showcase products,
        receive WhatsApp orders and manage your business
        from one simple dashboard.
        </p>

        <div class="actions">
            <a class="btn" href="{{ url_for('create_shop') }}">
                Create your free shop →
            </a>

            <a class="btn light" href="#shops">
                Explore shops
            </a>
        </div>
    </section>

    <form method="get" class="card pad" style="margin-top:18px">

        <input name="q" value="{{ q }}"
        placeholder="Search shops, products or locations..."
        style="margin:0 0 10px">

        <div class="actions" style="margin:0">

        {% for c in ['All']+categories %}
        <a class="btn {{ 'dark' if cat==c else 'light' }}"
        href="{{ url_for('home',cat=c,q=q) }}">
        {{ c }}
        </a>
        {% endfor %}

        <button class="btn" type="submit">Search</button>
        </div>
    </form>

    <div id="shops">

        <h2>Discover local businesses</h2>
        <p class="muted">{{ shops|length }} shop(s) found</p>

        {% if shops %}

        <div class="grid">

        {% for s in shops %}

        <article class="card">

            {% if s.image %}
            <img src="{{ s.image }}" alt="{{ s.name }}">
            {% else %}
            <div style="height:190px;background:#e5f4e9;
            display:grid;place-items:center;font-size:48px">
            🏪
            </div>
            {% endif %}

            <div class="pad">

                <span class="tag">{{ s.category }}</span>

                <h3>{{ s.name }}</h3>

                <p class="muted">{{ s.description[:115] }}</p>

                <p class="small">
                📍 {{ s.location or 'Kenya' }}
                · {{ s.product_count }} products
                </p>

                <p class="small">
                ⭐ {{ s.rating or 'New shop' }}
                </p>

                <a class="btn block"
                href="{{ url_for('public_shop',shop_id=s.id) }}">
                Visit shop →
                </a>

            </div>
        </article>

        {% endfor %}

        </div>

        {% else %}

        <div class="card pad">
            <h3>No shops found yet</h3>
            <p>Be among the first businesses to join Biashara Buddy.</p>
            <a class="btn" href="{{ url_for('create_shop') }}">
            Create a shop
            </a>
        </div>

        {% endif %}

    </div>
    """, shops=shops, q=q, cat=cat, categories=CATEGORIES)

    return page(body, "Explore Kenyan Shops | Biashara Buddy MAX")


# ============================================================
# REGISTRATION
# ============================================================

@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        if len(name) < 2 or "@" not in email or len(password) < 8:

            flash(
                "Enter your name, a valid email and a password of at least 8 characters.",
                "error"
            )

        else:

            try:

                db().execute(
                    """
                    INSERT INTO users(name,email,password_hash,created_at)
                    VALUES(?,?,?,?)
                    """,
                    (
                        name,
                        email,
                        generate_password_hash(password),
                        now()
                    )
                )

                db().commit()

                user = db().execute(
                    "SELECT id FROM users WHERE email=?",
                    (email,)
                ).fetchone()

                session.clear()
                session["user_id"] = user["id"]
                session.permanent = True

                flash(
                    "Account created. Welcome to Biashara Buddy MAX!",
                    "success"
                )

                return redirect(url_for("create_shop"))

            except sqlite3.IntegrityError:

                flash(
                    "That email already has an account. Please log in.",
                    "error"
                )

    body = render_template_string("""
    <div class="form-card">

        <h1>Create your account</h1>

        <p class="muted">
        Start managing your business online.
        </p>

        <form method="post">

            <input type="hidden" name="_csrf" value="{{ csrf }}">

            <label>Your name</label>
            <input name="name" required maxlength="80">

            <label>Email address</label>
            <input type="email" name="email" required>

            <label>Password (minimum 8 characters)</label>
            <input type="password" name="password"
            minlength="8" required>

            <button class="btn block">Create account</button>

        </form>

        <p>
        Already registered?
        <a href="{{ url_for('login') }}">Log in</a>
        </p>

    </div>
    """)

    return page(body, "Sign up")


# ============================================================
# LOGIN
# ============================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""

        user = db().execute(
            "SELECT * FROM users WHERE email=?",
            (email,)
        ).fetchone()

        if user and check_password_hash(user["password_hash"], password):

            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True

            flash("You are signed in.", "success")

            return redirect(url_for("dashboard"))

        flash("Incorrect email or password.", "error")

    body = render_template_string("""
    <div class="form-card">

        <h1>Welcome back</h1>

        <form method="post">

            <input type="hidden" name="_csrf" value="{{ csrf }}">

            <label>Email</label>
            <input type="email" name="email" required>

            <label>Password</label>
            <input type="password" name="password" required>

            <button class="btn block">Log in</button>

        </form>

        <p>
        New here?
        <a href="{{ url_for('register') }}">Create an account</a>
        </p>

    </div>
    """)

    return page(body, "Login")


# ============================================================
# LOGOUT
# ============================================================

@app.route("/logout")
def logout():

    session.clear()

    flash("You have logged out.", "success")

    return redirect(url_for("home"))


# ============================================================
# CREATE BUSINESS PAGE
# ============================================================

@app.route("/shop/create", methods=["GET", "POST"])
@login_required
def create_shop():

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()
        category = request.form.get("category", "Other")
        description = (request.form.get("description") or "").strip()
        location = (request.form.get("location") or "").strip()

        try:

            whatsapp = clean_phone(request.form.get("whatsapp"))
            image = save_image()

            if not name or category not in CATEGORIES:
                raise ValueError(
                    "Enter a shop name and select a valid category."
                )

            cur = db().execute(
                """
                INSERT INTO shops(
                    user_id,name,category,description,location,
                    whatsapp,mpesa_till,image,created_at
                )
                VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    session["user_id"],
                    name,
                    category,
                    description,
                    location,
                    whatsapp,
                    (request.form.get("mpesa_till") or "").strip(),
                    image,
                    now()
                )
            )

            shop_id = cur.lastrowid

            db().commit()

            flash(
                "Your shop is live. Add your first products!",
                "success"
            )

            return redirect(
                url_for("manage_shop", shop_id=shop_id)
            )

        except ValueError as e:

            flash(str(e), "error")

    body = render_template_string("""
    <div class="form-card">

        <h1>Create your business page</h1>

        <p class="muted">
        Your shop will get a public link you can share with customers.
        </p>

        <form method="post" enctype="multipart/form-data">

            <input type="hidden" name="_csrf" value="{{ csrf }}">

            <label>Business name</label>
            <input name="name" required maxlength="100"
            placeholder="e.g. Neema Salon">

            <label>Category</label>
            <select name="category">
                {% for c in categories %}
                <option>{{ c }}</option>
                {% endfor %}
            </select>

            <label>Business description</label>
            <textarea name="description" maxlength="1000"
            placeholder="What do you offer?"></textarea>

            <label>Location</label>
            <input name="location" placeholder="e.g. Ruiru Town, Kiambu">

            <label>Owner WhatsApp number</label>
            <input name="whatsapp" required placeholder="254712345678">

            <label>M-Pesa Till / Paybill (optional)</label>
            <input name="mpesa_till" placeholder="Till number">

            <label>Business photo</label>
            <input type="file" name="image"
            accept=".png,.jpg,.jpeg,.webp">

            <button class="btn block">Publish my shop</button>

        </form>

    </div>
    """, categories=CATEGORIES)

    return page(body, "Create your shop")


# ============================================================
# PUBLIC BUSINESS SHOP
# ============================================================

@app.route("/shop/<int:shop_id>")
def public_shop(shop_id):

    shop = db().execute(
        """
        SELECT s.*,u.name owner_name
        FROM shops s
        JOIN users u ON u.id=s.user_id
        WHERE s.id=?
        """,
        (shop_id,)
    ).fetchone()

    if not shop:
        abort(404)

    db().execute(
        "UPDATE shops SET views=views+1 WHERE id=?",
        (shop_id,)
    )

    db().commit()

    products = db().execute(
        """
        SELECT * FROM products
        WHERE shop_id=? AND active=1
        ORDER BY id DESC
        """,
        (shop_id,)
    ).fetchall()

    reviews = db().execute(
        """
        SELECT * FROM reviews
        WHERE shop_id=?
        ORDER BY id DESC LIMIT 20
        """,
        (shop_id,)
    ).fetchall()

    rating = db().execute(
        """
        SELECT ROUND(AVG(stars),1) rating,COUNT(*) count
        FROM reviews WHERE shop_id=?
        """,
        (shop_id,)
    ).fetchone()

    body = render_template_string("""
    <section class="hero">

        {% if shop.image %}
        <img src="{{ shop.image }}"
        style="width:100%;max-height:240px;object-fit:cover;
        border-radius:15px;margin-bottom:15px">
        {% endif %}

        <span class="tag">{{ shop.category }}</span>

        <h1>{{ shop.name }}</h1>

        <p>{{ shop.description }}</p>

        <p>
        📍 {{ shop.location or 'Kenya' }}
        · ⭐ {{ rating.rating or 'New' }}
        ({{ rating.count }} reviews)
        </p>

        <div class="actions">

            <a class="btn" target="_blank" rel="noopener"
            href="https://wa.me/{{ shop.whatsapp }}?text={{ ('Hello '+shop.name+', I found your shop on Biashara Buddy.')|urlencode }}">
            Chat on WhatsApp
            </a>

            {% if shop.mpesa_till %}
            <span class="btn light">
            M-Pesa Till: {{ shop.mpesa_till }}
            </span>
            {% endif %}

        </div>

    </section>

    <h2>Products & services</h2>

    {% if products %}

    <div class="grid">

    {% for p in products %}

    <article class="card">

        {% if p.image %}
        <img src="{{ p.image }}" alt="{{ p.name }}">
        {% else %}
        <div style="height:150px;background:#e5f4e9;
        display:grid;place-items:center;font-size:42px">
        🛍️
        </div>
        {% endif %}

        <div class="pad">

            <h3>{{ p.name }}</h3>

            <p class="muted">{{ p.description }}</p>

            <div class="price">{{ money(p.price) }}</div>

            <p class="small">
            {{ 'In stock: '+p.stock|string if p.stock>0
            else 'Contact shop to confirm availability' }}
            </p>

            <a class="btn block"
            href="{{ url_for('checkout',product_id=p.id) }}">
            Order on WhatsApp →
            </a>

        </div>

    </article>

    {% endfor %}

    </div>

    {% else %}

    <div class="card pad">
    Products coming soon. Contact the business on WhatsApp.
    </div>

    {% endif %}

    <div class="card pad">

        <h2>Customer reviews</h2>

        {% for r in reviews %}

        <p>
        <b>{{ r.customer_name }}</b>
        · {{ '⭐'*r.stars }}
        <br>
        {{ r.comment }}
        </p>

        {% else %}

        <p class="muted">No reviews yet.</p>

        {% endfor %}

        <form method="post"
        action="{{ url_for('review',shop_id=shop.id) }}">

            <input type="hidden" name="_csrf" value="{{ csrf }}">

            <label>Your name</label>
            <input name="name" required maxlength="60">

            <label>Rating</label>
            <select name="stars">
                {% for n in [5,4,3,2,1] %}
                <option value="{{ n }}">{{ n }} star(s)</option>
                {% endfor %}
            </select>

            <label>Comment</label>
            <textarea name="comment" required maxlength="500"></textarea>

            <button class="btn">Submit review</button>

        </form>

    </div>
    """, shop=shop, products=products, reviews=reviews,
         rating=rating, money=money)

    return page(body, shop["name"])


# ============================================================
# CUSTOMER REVIEWS
# ============================================================

@app.route("/review/<int:shop_id>", methods=["POST"])
def review(shop_id):

    if not db().execute(
        "SELECT id FROM shops WHERE id=?",
        (shop_id,)
    ).fetchone():
        abort(404)

    name = (request.form.get("name") or "Customer").strip()[:60]
    comment = (request.form.get("comment") or "").strip()[:500]

    try:
        stars = max(1, min(5, int(request.form.get("stars", "5"))))
    except ValueError:
        stars = 5

    if comment:

        db().execute(
            """
            INSERT INTO reviews(
                shop_id,customer_name,stars,comment,created_at
            )
            VALUES(?,?,?,?,?)
            """,
            (shop_id, name, stars, comment, now())
        )

        db().commit()

        flash("Thank you for reviewing this business.", "success")

    return redirect(url_for("public_shop", shop_id=shop_id))


# ============================================================
# CUSTOMER CHECKOUT AND WHATSAPP ORDERS
# ============================================================

@app.route("/order/<int:product_id>", methods=["GET", "POST"])
def checkout(product_id):

    product = db().execute(
        """
        SELECT p.*,s.id sid,s.name shop_name,s.whatsapp,s.mpesa_till
        FROM products p
        JOIN shops s ON s.id=p.shop_id
        WHERE p.id=? AND p.active=1
        """,
        (product_id,)
    ).fetchone()

    if not product:
        abort(404)

    if request.method == "POST":

        name = (request.form.get("name") or "").strip()[:80]
        location = (request.form.get("location") or "").strip()[:160]

        try:

            phone = clean_phone(request.form.get("phone"))

            qty = max(
                1,
                min(100, int(request.form.get("quantity", "1")))
            )

            if product["stock"] > 0 and qty > product["stock"]:
                raise ValueError(
                    "The requested quantity is more than the available stock."
                )

            total = product["price"] * qty

            items = [{
                "product_id": product_id,
                "name": product["name"],
                "quantity": qty,
                "unit_price": product["price"]
            }]

            cur = db().execute(
                """
                INSERT INTO orders(
                    shop_id,customer_name,customer_phone,
                    delivery_location,items_json,total,
                    status,payment_status,created_at
                )
                VALUES(?,?,?,?,?,?, 'Pending','Not verified',?)
                """,
                (
                    product["sid"],
                    name,
                    phone,
                    location,
                    json.dumps(items),
                    total,
                    now()
                )
            )

            db().commit()

            order_id = cur.lastrowid

            message = (
                f"Hello {product['shop_name']}, "
                f"I placed order #{order_id}: "
                f"{qty} x {product['name']} = KSh {total}. "
                f"Name: {name}. Phone: {phone}. "
                f"Location: {location}. "
                f"Please confirm availability and payment details."
            )

            return redirect(
                "https://wa.me/" +
                product["whatsapp"] +
                "?text=" + quote(message)
            )

        except (ValueError, TypeError) as e:

            flash(str(e), "error")

    body = render_template_string("""
    <div class="form-card">

        <h1>Place an order</h1>

        <p>
        <b>{{ product.name }}</b>
        from {{ product.shop_name }}
        </p>

        <div class="price">{{ money(product.price) }}</div>

        <div class="notice">
        Your order is recorded as Pending.
        Payment is not verified by Biashara Buddy.
        Confirm payment directly with the seller.
        </div>

        <form method="post">

            <input type="hidden" name="_csrf" value="{{ csrf }}">

            <label>Your name</label>
            <input name="name" required>

            <label>Your phone number</label>
            <input name="phone"
            placeholder="0712345678 or 254712345678" required>

            <label>Quantity</label>
            <input type="number" name="quantity"
            min="1" max="100" value="1" required>

            <label>Delivery / pickup location</label>
            <input name="location"
            placeholder="Estate, stage or pickup point">

            <button class="btn block">
            Continue to WhatsApp →
            </button>

        </form>

    </div>
    """, product=product, money=money)

    return page(body, "Order")


# ============================================================
# BUSINESS DASHBOARD
# ============================================================

@app.route("/dashboard")
@login_required
def dashboard():

    user_id = session["user_id"]

    shops = db().execute(
        "SELECT * FROM shops WHERE user_id=? ORDER BY id DESC",
        (user_id,)
    ).fetchall()

    stats = db().execute(
        """
        SELECT COUNT(*) orders,
        COALESCE(SUM(total),0) revenue,
        SUM(CASE WHEN status='Pending' THEN 1 ELSE 0 END) pending
        FROM orders
        WHERE shop_id IN (
            SELECT id FROM shops WHERE user_id=?
        )
        """,
        (user_id,)
    ).fetchone()

    body = render_template_string("""
    <section class="hero">

        <h1>Business dashboard</h1>

        <p>
        Welcome, {{ current_user.name }}.
        Manage your shops, products and customer orders.
        </p>

        <a class="btn" href="{{ url_for('create_shop') }}">
        ＋ Create another shop
        </a>

    </section>

    <div class="stats">

        <div class="stat">
        <b>{{ shops|length }}</b>
        <span class="muted">Your shops</span>
        </div>

        <div class="stat">
        <b>{{ stats.orders or 0 }}</b>
        <span class="muted">Orders recorded</span>
        </div>

        <div class="stat">
        <b>{{ money(stats.revenue or 0) }}</b>
        <span class="muted">Order value (not verified payments)</span>
        </div>

        <div class="stat">
        <b>{{ stats.pending or 0 }}</b>
        <span class="muted">Pending orders</span>
        </div>

    </div>

    <h2>Your businesses</h2>

    {% if shops %}

    <div class="grid">

    {% for s in shops %}

    <div class="card pad">

        <span class="tag">{{ s.category }}</span>

        <h3>{{ s.name }}</h3>

        <p class="muted">{{ s.location }}</p>

        <p>👀 {{ s.views }} views</p>

        <div class="actions">

            <a class="btn"
            href="{{ url_for('manage_shop',shop_id=s.id) }}">
            Manage
            </a>

            <a class="btn light"
            href="{{ url_for('public_shop',shop_id=s.id) }}">
            View public page
            </a>

        </div>

    </div>

    {% endfor %}

    </div>

    {% else %}

    <div class="card pad">

        <h3>You have not created a shop yet.</h3>

        <a class="btn" href="{{ url_for('create_shop') }}">
        Create your first shop
        </a>

    </div>

    {% endif %}
    """, shops=shops, stats=stats, money=money)

    return page(body, "Dashboard")


# ============================================================
# MANAGE SHOP AND PRODUCTS
# ============================================================

@app.route("/manage/<int:shop_id>", methods=["GET", "POST"])
@login_required
def manage_shop(shop_id):

    shop = owned_shop(shop_id)

    if request.method == "POST":

        action = request.form.get("action")

        if action == "add_product":

            name = (request.form.get("name") or "").strip()

            try:

                price = int(request.form.get("price", "0"))
                stock = max(0, int(request.form.get("stock", "0")))
                image = save_image()

                if not name or price < 0:
                    raise ValueError(
                        "Enter a product name and a valid price."
                    )

                db().execute(
                    """
                    INSERT INTO products(
                        shop_id,name,description,price,stock,image
                    )
                    VALUES(?,?,?,?,?,?)
                    """,
                    (
                        shop_id,
                        name,
                        (request.form.get("description") or "").strip(),
                        price,
                        stock,
                        image
                    )
                )

                db().commit()

                flash("Product added.", "success")

            except (ValueError, TypeError) as e:

                flash(str(e), "error")

        elif action == "update_shop":

            try:

                whatsapp = clean_phone(request.form.get("whatsapp"))
                image = save_image()

                db().execute(
                    """
                    UPDATE shops
                    SET name=?,category=?,description=?,location=?,
                    whatsapp=?,mpesa_till=?,
                    image=CASE WHEN ?='' THEN image ELSE ? END
                    WHERE id=? AND user_id=?
                    """,
                    (
                        (request.form.get("name") or "").strip(),
                        request.form.get("category", "Other"),
                        (request.form.get("description") or "").strip(),
                        (request.form.get("location") or "").strip(),
                        whatsapp,
                        (request.form.get("mpesa_till") or "").strip(),
                        image,
                        image,
                        shop_id,
                        session["user_id"]
                    )
                )

                db().commit()

                flash("Shop details updated.", "success")

            except ValueError as e:

                flash(str(e), "error")

        elif action == "delete_product":

            db().execute(
                "DELETE FROM products WHERE id=? AND shop_id=?",
                (request.form.get("product_id"), shop_id)
            )

            db().commit()

            flash("Product deleted.", "success")

        return redirect(url_for("manage_shop", shop_id=shop_id))

    shop = owned_shop(shop_id)

    products = db().execute(
        "SELECT * FROM products WHERE shop_id=? ORDER BY id DESC",
        (shop_id,)
    ).fetchall()

    body = render_template_string("""
    <section class="hero">

        <span class="tag">OWNER TOOLS</span>

        <h1>{{ shop.name }}</h1>

        <p>
        Manage your shop details, products and incoming orders.
        </p>

        <div class="actions">

            <a class="btn"
            href="{{ url_for('orders',shop_id=shop.id) }}">
            View orders
            </a>

            <a class="btn light"
            href="{{ url_for('public_shop',shop_id=shop.id) }}">
            Open public page
            </a>

            <a class="btn light"
            href="{{ url_for('export_orders',shop_id=shop.id) }}">
            Export orders CSV
            </a>

        </div>

    </section>

    <div class="grid two">

        <div class="card pad">

            <h2>Add a product</h2>

            <form method="post" enctype="multipart/form-data">

                <input type="hidden" name="_csrf" value="{{ csrf }}">
                <input type="hidden" name="action" value="add_product">

                <label>Product name</label>
                <input name="name" required>

                <label>Description</label>
                <textarea name="description"></textarea>

                <label>Price (KSh)</label>
                <input type="number" name="price" min="0" required>

                <label>Stock quantity (0 means not tracked)</label>
                <input type="number" name="stock" min="0" value="0">

                <label>Product photo</label>
                <input type="file" name="image"
                accept=".png,.jpg,.jpeg,.webp">

                <button class="btn block">Add product</button>

            </form>

        </div>

        <div class="card pad">

            <h2>Edit shop details</h2>

            <form method="post" enctype="multipart/form-data">

                <input type="hidden" name="_csrf" value="{{ csrf }}">
                <input type="hidden" name="action" value="update_shop">

                <label>Business name</label>
                <input name="name" value="{{ shop.name }}" required>

                <label>Category</label>
                <select name="category">
                    {% for c in categories %}
                    <option {{ 'selected' if c==shop.category }}>
                    {{ c }}
                    </option>
                    {% endfor %}
                </select>

                <label>Description</label>
                <textarea name="description">{{ shop.description }}</textarea>

                <label>Location</label>
                <input name="location" value="{{ shop.location }}">

                <label>WhatsApp</label>
                <input name="whatsapp" value="{{ shop.whatsapp }}" required>

                <label>M-Pesa Till</label>
                <input name="mpesa_till" value="{{ shop.mpesa_till }}">

                <label>Replace shop photo</label>
                <input type="file" name="image"
                accept=".png,.jpg,.jpeg,.webp">

                <button class="btn block">Save shop details</button>

            </form>

        </div>

    </div>

    <h2>Products</h2>

    <div class="card pad">

        {% for p in products %}

        <div style="display:flex;justify-content:space-between;
        gap:12px;align-items:center;border-bottom:1px solid #e2ebe5;
        padding:10px 0">

            <div>
                <b>{{ p.name }}</b>
                <div class="small muted">
                {{ money(p.price) }} · Stock {{ p.stock }}
                </div>
            </div>

            <form method="post">

                <input type="hidden" name="_csrf" value="{{ csrf }}">
                <input type="hidden" name="action" value="delete_product">
                <input type="hidden" name="product_id" value="{{ p.id }}">

                <button class="btn red">Delete</button>

            </form>

        </div>

        {% else %}

        <p class="muted">
        No products yet. Add your first product above.
        </p>

        {% endfor %}

    </div>
    """, shop=shop, products=products,
         categories=CATEGORIES, money=money)

    return page(body, "Manage shop")


# ============================================================
# VIEW AND MANAGE ORDERS
# ============================================================

@app.route("/manage/<int:shop_id>/orders")
@login_required
def orders(shop_id):

    shop = owned_shop(shop_id)

    rows = db().execute(
        "SELECT * FROM orders WHERE shop_id=? ORDER BY id DESC",
        (shop_id,)
    ).fetchall()

    parsed = []

    for row in rows:

        d = dict(row)
        d["items"] = json.loads(d["items_json"])
        parsed.append(d)

    body = render_template_string("""
    <section class="hero">

        <h1>Orders · {{ shop.name }}</h1>

        <p>
        Orders are recorded when a customer submits the order form.
        WhatsApp handoff does not mean payment is complete.
        </p>

        <a class="btn light"
        href="{{ url_for('manage_shop',shop_id=shop.id) }}">
        ← Back to manage shop
        </a>

    </section>

    <div class="card pad" style="overflow-x:auto">

        <table>

            <tr>
                <th>Order</th>
                <th>Customer</th>
                <th>Items</th>
                <th>Total</th>
                <th>Status</th>
                <th>Payment</th>
                <th>Update</th>
            </tr>

            {% for o in orders %}

            <tr>

                <td>
                #{{ o.id }}
                <br>
                <span class="small muted">{{ o.created_at }}</span>
                </td>

                <td>
                {{ o.customer_name }}
                <br>
                {{ o.customer_phone }}
                <br>
                {{ o.delivery_location }}
                </td>

                <td>
                {% for item in o.items %}
                {{ item.quantity }} × {{ item.name }}<br>
                {% endfor %}
                </td>

                <td>{{ money(o.total) }}</td>

                <td>{{ o.status }}</td>

                <td>{{ o.payment_status }}</td>

                <td>

                    <form method="post"
                    action="{{ url_for('update_order',order_id=o.id) }}">

                        <input type="hidden" name="_csrf" value="{{ csrf }}">

                        <select name="status">
                            <option>Pending</option>
                            <option>Confirmed</option>
                            <option>Completed</option>
                            <option>Cancelled</option>
                        </select>

                        <select name="payment_status">
                            <option>Not verified</option>
                            <option>Paid (seller verified)</option>
                            <option>Unpaid</option>
                        </select>

                        <button class="btn">Save</button>

                    </form>

                </td>

            </tr>

            {% else %}

            <tr>
                <td colspan="7">No orders yet.</td>
            </tr>

            {% endfor %}

        </table>

    </div>
    """, shop=shop, orders=parsed, money=money)

    return page(body, "Orders")


@app.route("/order/update/<int:order_id>", methods=["POST"])
@login_required
def update_order(order_id):

    row = db().execute(
        """
        SELECT o.id,o.shop_id
        FROM orders o
        JOIN shops s ON s.id=o.shop_id
        WHERE o.id=? AND s.user_id=?
        """,
        (order_id, session["user_id"])
    ).fetchone()

    if not row:
        abort(404)

    status = request.form.get("status")
    payment = request.form.get("payment_status")

    if status not in {
        "Pending", "Confirmed", "Completed", "Cancelled"
    }:
        abort(400)

    if payment not in {
        "Not verified", "Paid (seller verified)", "Unpaid"
    }:
        abort(400)

    db().execute(
        "UPDATE orders SET status=?,payment_status=? WHERE id=?",
        (status, payment, order_id)
    )

    db().commit()

    flash(
        "Order updated. Payment status is a seller-entered record, "
        "not an M-Pesa API verification.",
        "success"
    )

    return redirect(url_for("orders", shop_id=row["shop_id"]))


# ============================================================
# EXPORT ORDERS TO CSV
# ============================================================

@app.route("/manage/<int:shop_id>/orders.csv")
@login_required
def export_orders(shop_id):

    owned_shop(shop_id)

    rows = db().execute(
        """
        SELECT id,customer_name,customer_phone,delivery_location,
        items_json,total,status,payment_status,created_at
        FROM orders WHERE shop_id=?
        ORDER BY id DESC
        """,
        (shop_id,)
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "Order ID",
        "Customer",
        "Phone",
        "Location",
        "Items JSON",
        "Total KES",
        "Status",
        "Payment status",
        "Created"
    ])

    writer.writerows([tuple(r) for r in rows])

    response = make_response("\ufeff" + output.getvalue())

    response.headers["Content-Type"] = "text/csv; charset=utf-8"

    response.headers["Content-Disposition"] = (
        f'attachment; filename="biashara-orders-{shop_id}.csv"'
    )

    return response


# ============================================================
# BUSINESS ASSISTANT
# ============================================================

@app.route("/tools/assistant", methods=["GET", "POST"])
def assistant():

    answer = ""

    if request.method == "POST":

        q = (request.form.get("question") or "").lower()

        if any(w in q for w in [
            "marketing", "customers", "sell", "sales"
        ]):

            answer = (
                "Try these actions: post one clear product photo "
                "on WhatsApp Status, ask existing customers for "
                "referrals, reply quickly, display prices clearly "
                "and request honest reviews."
            )

        elif any(w in q for w in [
            "profit", "price", "cost"
        ]):

            answer = (
                "To estimate gross profit: selling price minus "
                "product cost. Track transport, packaging, rent "
                "and other expenses separately before calling "
                "the remainder net profit."
            )

        elif any(w in q for w in [
            "name", "idea", "start"
        ]):

            answer = (
                "Start with a product or service people nearby "
                "already need. Test demand with a small batch, "
                "calculate all costs and collect feedback before "
                "investing more."
            )

        else:

            answer = (
                "I can help with simple marketing, pricing and "
                "business planning. Ask: 'How can I get more "
                "customers?' or 'How do I calculate profit?'"
            )

    body = render_template_string("""
    <div class="form-card">

        <h1>🤖 Business Buddy Assistant</h1>

        <p class="muted">
        A built-in helper for basic business questions.
        </p>

        <form method="post">

            <input type="hidden" name="_csrf" value="{{ csrf }}">

            <label>Your question</label>

            <textarea name="question" required
            placeholder="How can I get more customers?"></textarea>

            <button class="btn">Ask assistant</button>

        </form>

        {% if answer %}

        <div class="notice">
            <b>Suggestion</b>
            <p>{{ answer }}</p>
        </div>

        {% endif %}

        <p class="small muted">
        This is not a live generative AI service.
        Connect an AI API and configure its key securely
        to enable generated answers.
        </p>

    </div>
    """, answer=answer)

    return page(body, "Business assistant")


# ============================================================
# ERROR PAGES
# ============================================================

@app.errorhandler(400)
def bad_request(error):

    return page(
        f"""
        <div class="card pad">
            <h1>Request could not be processed</h1>
            <p>{error.description}</p>
            <a class="btn" href="{url_for('home')}">
            Return home
            </a>
        </div>
        """,
        "Request error"
    ), 400


@app.errorhandler(404)
def not_found(_error):

    return page(
        """
        <div class="card pad">
            <h1>Page not found</h1>
            <p>The page or shop may have been removed.</p>
            <a class="btn" href="/">Return home</a>
        </div>
        """,
        "Not found"
    ), 404


# ============================================================
# PWA MANIFEST
# ============================================================

@app.route("/manifest.json")
def manifest():

    return {
        "name": "Biashara Buddy MAX",
        "short_name": "Biashara Buddy",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#f5f8f6",
        "theme_color": "#087443"
    }


# ============================================================
# START APPLICATION
# ============================================================

init_db()

if __name__ == "__main__":

    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
