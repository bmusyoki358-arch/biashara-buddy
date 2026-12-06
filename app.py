import os
import re
import csv
import io
import sqlite3
import json
import secrets
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import quote
from flask import (
    Flask, abort, flash, g, make_response, redirect, render_template_string,
    request, session, url_for
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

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
CATEGORIES = ["Food", "Beauty", "Fashion", "Electronics", "Services", "Other"]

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
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)

    demo_email = "demo@biasharabuddy.demo"
    existing = conn.execute("SELECT id FROM users WHERE email=?", (demo_email,)).fetchone()
    if not existing:
        conn.execute(
            "INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
            ("Biashara Buddy Demo", demo_email,
             generate_password_hash("Demo12345!"), now())
        )
        demo_user_id = conn.execute(
            "SELECT id FROM users WHERE email=?", (demo_email,)
        ).fetchone()["id"]

        sample_shops = [
            ("Mama Njeri Fresh Kitchen", "Food",
             "Fresh Kenyan meals, lunch plates, snacks and family platters.",
             "Ruiru Town, Kiambu", "254712345678", "DEMO-TILL-001",
             "https://images.unsplash.com/photo-1547592180-85f173990554?w=1000",
             [("Beef Pilau","Aromatic pilau with kachumbari.",350,18,"https://images.unsplash.com/photo-1512058564366-18510be2db19?w=900"),
              ("Chicken Chapati Wrap","Fresh chapati wrap with chicken.",280,14,"https://images.unsplash.com/photo-1565299624946-b28f40a0ae38?w=900"),
              ("Fresh Passion Juice","Fresh passion fruit juice.",120,25,"https://images.unsplash.com/photo-1546173159-315724a31696?w=900")]),
            ("Ruiru Glow Beauty Studio", "Beauty",
             "Neighbourhood beauty studio for nails, hair styling and facials.",
             "Ruiru, Kiambu", "254723456789", "DEMO-TILL-002",
             "https://images.unsplash.com/photo-1560066984-138dadb4c035?w=1000",
             [("Gel Manicure","Neat gel manicure with colour choices.",1200,8,"https://images.unsplash.com/photo-1604654894610-df63bc536371?w=900"),
              ("Knotless Braids","Protective knotless braids.",3500,5,"https://images.unsplash.com/photo-1595476108010-b4d1f102b1b1?w=900"),
              ("Glow Facial","Refreshing facial treatment.",1800,6,"https://images.unsplash.com/photo-1570172619644-dfd03ed5d881?w=900")]),
            ("Mtaa Fresh Fashion", "Fashion",
             "Everyday streetwear and smart-casual looks for Kenyan shoppers.",
             "Juja, Kiambu", "254734567890", "DEMO-TILL-003",
             "https://images.unsplash.com/photo-1483985988355-763728e1935b?w=1000",
             [("Classic Hoodie","Comfortable fleece hoodie.",1800,12,"https://images.unsplash.com/photo-1556821840-3a63f95609a7?w=900"),
              ("Canvas Sneakers","Versatile casual sneakers.",2400,9,"https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=900"),
              ("Everyday Tote Bag","Reusable canvas tote bag.",650,20,"https://images.unsplash.com/photo-1590874103328-eac38a683ce7?w=900")]),
            ("TechPoint Accessories", "Electronics",
             "Useful phone and laptop accessories with friendly local support.",
             "Thika Road, Kenya", "254745678901", "DEMO-TILL-004",
             "https://images.unsplash.com/photo-1498049794561-7780e7231661?w=1000",
             [("Fast USB-C Charger","Compact USB-C wall charger.",950,15,"https://images.unsplash.com/photo-1583394838336-acd977736f90?w=900"),
              ("Wireless Earbuds","Bluetooth earbuds for daily listening.",1600,10,"https://images.unsplash.com/photo-1606220945770-b5b6c2c55bf1?w=900"),
              ("Laptop Sleeve","Protective sleeve for a 14-inch laptop.",1100,7,"https://images.unsplash.com/photo-1525547719571-a2d4ac8945e2?w=900")]),
            ("Kibanda Digital Services", "Services",
             "Affordable CV typing, document formatting and printing services.",
             "Juja, Kiambu", "254756789012", "DEMO-TILL-005",
             "https://images.unsplash.com/photo-1455390582262-044cdead277a?w=1000",
             [("CV Formatting","Professional CV formatting.",500,20,"https://images.unsplash.com/photo-1586281380349-632531db7ed4?w=900"),
              ("Document Typing","Typing and formatting service.",150,50,"https://images.unsplash.com/photo-1455390582262-044cdead277a?w=900"),
              ("Colour Printing","A4 colour printing per page.",30,100,"https://images.unsplash.com/photo-1568667256549-0943456f8bcf?w=900")])
        ]

        shop_ids = []
        for index, item in enumerate(sample_shops):
            name, category, description, location, whatsapp, till, image, products = item
            cur = conn.execute(
                """INSERT INTO shops(user_id,name,category,description,location,whatsapp,mpesa_till,image,views,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (demo_user_id,name,category,description,location,whatsapp,till,image,120+index*47,now())
            )
            sid = cur.lastrowid
            shop_ids.append(sid)
            for product in products:
                conn.execute(
                    "INSERT INTO products(shop_id,name,description,price,stock,image) VALUES(?,?,?,?,?,?)",
                    (sid,*product)
                )
            conn.execute(
                "INSERT INTO reviews(shop_id,customer_name,stars,comment,created_at) VALUES(?,?,?,?,?)",
                (sid,"Demo Customer",5,"Sample review for demonstration purposes.",now())
            )

        sample_orders = [
            (shop_ids[0],"Amina W.","254700111222","Ruiru",[{"name":"Beef Pilau","quantity":2}],700,"Confirmed","Not verified"),
            (shop_ids[1],"Brian K.","254700333444","Membley",[{"name":"Gel Manicure","quantity":1}],1200,"Pending","Not verified"),
            (shop_ids[2],"Faith M.","254700555666","Juja",[{"name":"Classic Hoodie","quantity":1}],1800,"Completed","Paid (seller verified)"),
            (shop_ids[3],"Kevin O.","254700777888","Kahawa Sukari",[{"name":"Wireless Earbuds","quantity":1}],1600,"Pending","Not verified")
        ]
        for sid, customer, phone, location, items, total, status, payment in sample_orders:
            conn.execute(
                """INSERT INTO orders(shop_id,customer_name,customer_phone,delivery_location,
                   items_json,total,status,payment_status,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (sid,customer,phone,location,json.dumps(items),total,status,payment,now())
            )

    conn.commit()
    conn.close()

@app.before_request
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)

@app.context_processor
def inject_globals():
    return {"csrf": session.get("_csrf", ""), "current_user": current_user()}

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
    return db().execute("SELECT id,name,email FROM users WHERE id=?", (uid,)).fetchone()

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

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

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
        raise ValueError("Enter a valid Kenyan mobile number, e.g. 254712345678.")
    return digits

def money(value):
    return f"KSh {int(value):,}"

BASE = r"""
<!doctype html><html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#087443">
<title>{{ title or 'Biashara Buddy MAX' }}</title>
<link rel="manifest" href="{{ url_for('manifest') }}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800;900&display=swap" rel="stylesheet">
<style>
:root{--green:#087443;--mint:#e9f8ef;--ink:#12251c;--muted:#687970;--line:#e2ebe5;--bg:#f5f8f6}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font-family:Inter,Arial,sans-serif}
a{color:var(--green);text-decoration:none}header{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:9}
.nav{max-width:1120px;margin:auto;padding:13px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.brand{font-size:20px;font-weight:900;color:var(--ink)}.brand span{color:var(--green)}
nav{display:flex;gap:7px;flex-wrap:wrap;align-items:center}nav a{padding:9px 12px;border-radius:999px;color:#33483c;font-size:13px;font-weight:700}
nav a:hover{background:var(--mint)}.wrap{max-width:1120px;margin:28px auto;padding:0 18px}
.hero{background:linear-gradient(125deg,#102a20,#087443 72%,#1db56b);color:white;padding:34px;border-radius:26px}
.hero h1{font-size:clamp(30px,5vw,48px);line-height:1.06;margin:0 0 12px;letter-spacing:-1.5px}.hero p{color:#e2f8ea;max-width:700px;line-height:1.65}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:17px;margin:20px 0}
.grid.two{grid-template-columns:repeat(2,minmax(0,1fr))}
.card{background:#fff;border:1px solid var(--line);border-radius:20px;overflow:hidden;box-shadow:0 8px 24px #173b2510}
.pad{padding:20px}.card img{width:100%;height:190px;object-fit:cover;background:#e7efe9}.muted{color:var(--muted)}.small{font-size:13px}.price{font-size:22px;font-weight:900;color:var(--green)}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;background:var(--green);color:white;padding:12px 17px;border:0;border-radius:12px;font-weight:800;cursor:pointer;font-size:14px}
.btn:hover{filter:brightness(.94)}.btn.dark{background:#14291e}.btn.light{background:var(--mint);color:var(--green)}.btn.red{background:#b42318}
.btn.block{width:100%;margin-top:9px}.actions{display:flex;gap:9px;flex-wrap:wrap;margin-top:15px}
input,textarea,select{width:100%;padding:13px 14px;border:1px solid #d8e4dc;border-radius:11px;background:white;font:inherit;margin:6px 0 14px}
textarea{min-height:100px;resize:vertical}label{font-weight:700;font-size:13px}
.form-card{max-width:680px;margin:22px auto;background:#fff;padding:25px;border:1px solid var(--line);border-radius:22px}
.flash{padding:12px 15px;border-radius:12px;margin:10px 0;background:#e9f8ef}.flash.error{background:#fff0ed;color:#a12618}.flash.warning{background:#fff6dc;color:#775300}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:18px 0}.stat{background:#fff;padding:18px;border:1px solid var(--line);border-radius:16px}.stat b{display:block;font-size:25px;margin-bottom:5px}
table{width:100%;border-collapse:collapse;background:white;border-radius:14px;overflow:hidden}th,td{text-align:left;padding:12px;border-bottom:1px solid var(--line);font-size:13px}th{background:#f0f7f2}
.tag{display:inline-block;background:var(--mint);color:var(--green);border-radius:999px;padding:5px 9px;font-size:11px;font-weight:800}
footer{text-align:center;padding:35px 15px;color:var(--muted);font-size:13px}
.notice{padding:14px;border-radius:14px;background:#eff6ff;color:#194b79;margin:14px 0}
.demo-banner{background:#fff7dc;border:1px solid #f0d98b;color:#70510b;padding:12px 16px;border-radius:14px;margin:14px 0;font-size:13px}
.feature-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:22px 0}
.feature{background:#fff;border:1px solid var(--line);border-radius:18px;padding:19px}
.feature .emoji{font-size:26px}.feature h3{margin:8px 0}
.pill-demo{display:inline-block;background:#fff0c2;color:#775400;border-radius:999px;padding:5px 9px;font-size:10px;font-weight:900}

@media(max-width:850px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.stats{grid-template-columns:repeat(2,1fr)}}
@media(max-width:560px){.feature-grid{grid-template-columns:1fr}.grid,.grid.two{grid-template-columns:1fr}.hero{padding:25px}.wrap{margin:18px auto;padding:0 13px}.stats{grid-template-columns:1fr 1fr}.nav{align-items:flex-start}}
</style></head><body>
<header><div class="nav"><a class="brand" href="{{ url_for('home') }}">🛍️ Biashara <span>Buddy MAX</span></a>
<nav><a href="{{ url_for('home') }}">Explore</a><a href="{{ url_for('create_shop') }}">Create shop</a><a href="{{ url_for('hackathon_pitch') }}">Why Biashara Buddy</a><a href="{{ url_for('demo_login') }}">Judge demo</a>
{% if current_user %}<a href="{{ url_for('dashboard') }}">Dashboard</a><a href="{{ url_for('logout') }}">Logout</a>{% else %}<a href="{{ url_for('login') }}">Login</a><a href="{{ url_for('register') }}">Sign up</a>{% endif %}</nav></div></header>
<main class="wrap">
{% with messages=get_flashed_messages(with_categories=true) %}{% for category,message in messages %}<div class="flash {{ category }}">{{ message }}</div>{% endfor %}{% endwith %}
{{ body|safe }}
</main><footer>Biashara Buddy MAX · Built for Kenyan businesses 🇰🇪<br><span class="small">WhatsApp orders · Business tools · Local discovery</span></footer>
</body></html>
"""

def page(body, title="Biashara Buddy MAX"):
    return render_template_string(BASE, body=body, title=title)

@app.route("/manifest.json")
def manifest():
    return {
        "name": "Biashara Buddy MAX", "short_name": "Biashara Buddy",
        "start_url": "/", "display": "standalone",
        "background_color": "#f5f8f6", "theme_color": "#087443"
    }

@app.route("/")
def home():
    q = (request.args.get("q") or "").strip()
    cat = request.args.get("cat", "All")
    sql = """SELECT s.*, (SELECT COUNT(*) FROM products p WHERE p.shop_id=s.id AND p.active=1) product_count,
             (SELECT ROUND(AVG(stars),1) FROM reviews r WHERE r.shop_id=s.id) rating
             FROM shops s WHERE 1=1"""
    args = []
    if cat in CATEGORIES:
        sql += " AND s.category=?"
        args.append(cat)
    if q:
        like = f"%{q}%"
        sql += """ AND (s.name LIKE ? OR s.description LIKE ? OR s.location LIKE ?
                  OR EXISTS(SELECT 1 FROM products p WHERE p.shop_id=s.id AND p.name LIKE ?))"""
        args += [like, like, like, like]
    sql += " ORDER BY s.id DESC"
    shops = db().execute(sql, args).fetchall()
    stats = db().execute("""SELECT COUNT(*) shops,
        (SELECT COUNT(*) FROM products WHERE active=1) products,
        (SELECT COUNT(*) FROM orders) orders FROM shops""").fetchone()
    body = render_template_string("""
    <section class="hero">
      <span class="tag">KENYA-FIRST · BUILT FOR MSMEs</span>
      <h1>Every small business<br>deserves a big digital future.</h1>
      <p>Biashara Buddy gives local entrepreneurs a ready-to-share online shop, product catalogue, WhatsApp ordering and simple business insights — without needing to code.</p>
      <div class="actions">
        <a class="btn" href="{{ url_for('create_shop') }}">Launch my free shop →</a>
        <a class="btn light" href="{{ url_for('demo_login') }}">Explore judge demo</a>
      </div>
      <p class="small">A working prototype with sample Kenyan businesses. Demo data is labelled clearly.</p>
    </section>
    <div class="stats">
      <div class="stat"><b>{{ stats.shops }}</b><span class="muted">Demo & live shops</span></div>
      <div class="stat"><b>{{ stats.products }}</b><span class="muted">Products listed</span></div>
      <div class="stat"><b>{{ stats.orders }}</b><span class="muted">Sample & live orders</span></div>
      <div class="stat"><b>1 min</b><span class="muted">Target setup time</span></div>
    </div>
    <div class="feature-grid">
      <div class="feature"><div class="emoji">🛍️</div><h3>Instant storefront</h3><p class="muted">Publish products, prices, location and contact details in one simple page.</p></div>
      <div class="feature"><div class="emoji">💬</div><h3>WhatsApp commerce</h3><p class="muted">Customers can send order details directly to the business owner.</p></div>
      <div class="feature"><div class="emoji">📊</div><h3>Business control centre</h3><p class="muted">Track recorded orders, update order status and export order data.</p></div>
    </div>
    <form method="get" class="card pad" style="margin-top:18px">
      <input name="q" value="{{ q }}" placeholder="Search shops, products or locations..." style="margin:0 0 10px">
      <div class="actions" style="margin:0">
      {% for c in ['All']+categories %}
      <a class="btn {{ 'dark' if cat==c else 'light' }}" href="{{ url_for('home',cat=c,q=q) }}">{{ c }}</a>
      {% endfor %}
      <button class="btn" type="submit">Search</button>
      </div>
    </form>
    <div id="shops"><h2>Explore the marketplace</h2>
    <p class="muted">{{ shops|length }} businesses found · sample listings are marked</p>
    {% if shops %}<div class="grid">{% for s in shops %}<article class="card">
      {% if s.image %}<img src="{{ s.image }}" alt="{{ s.name }}">{% else %}<div style="height:190px;background:#e5f4e9;display:grid;place-items:center;font-size:48px">🏪</div>{% endif %}
      <div class="pad"><span class="tag">{{ s.category }}</span><h3>{{ s.name }}</h3><p class="muted">{{ s.description[:115] }}</p>
      <p class="small">📍 {{ s.location or 'Kenya' }} · {{ s.product_count }} products</p><p class="small">⭐ {{ s.rating or 'New' }} · {{ s.views }} views</p>
      <a class="btn block" href="{{ url_for('public_shop',shop_id=s.id) }}">Visit business →</a></div></article>{% endfor %}</div>
    {% else %}<div class="card pad"><h3>No businesses found</h3><p>Try another search or create your own business page.</p><a class="btn" href="{{ url_for('create_shop') }}">Create a shop</a></div>{% endif %}</div>
    """, shops=shops, q=q, cat=cat, categories=CATEGORIES, stats=stats)
    return page(body, "Biashara Buddy MAX | Digital tools for Kenyan businesses")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        if len(name) < 2 or "@" not in email or len(password) < 8:
            flash("Enter your name, a valid email and a password of at least 8 characters.", "error")
        else:
            try:
                db().execute("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                             (name,email,generate_password_hash(password),now()))
                db().commit()
                user = db().execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
                session.clear(); session["user_id"] = user["id"]; session.permanent = True
                flash("Account created. Welcome to Biashara Buddy MAX!", "success")
                return redirect(url_for("create_shop"))
            except sqlite3.IntegrityError:
                flash("That email already has an account. Please log in.", "error")
    body = render_template_string("""
    <div class="form-card"><h1>Create your account</h1><p class="muted">Start managing your business online.</p>
    <form method="post"><input type="hidden" name="_csrf" value="{{ csrf }}">
    <label>Your name</label><input name="name" required maxlength="80" autocomplete="name">
    <label>Email address</label><input type="email" name="email" required autocomplete="email">
    <label>Password (minimum 8 characters)</label><input type="password" name="password" minlength="8" required autocomplete="new-password">
    <button class="btn block">Create account</button></form><p>Already registered? <a href="{{ url_for('login') }}">Log in</a></p></div>""")
    return page(body, "Sign up")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear(); session["user_id"] = user["id"]; session.permanent = True
            flash("You are signed in.", "success")
            return redirect(url_for("dashboard"))
        flash("Incorrect email or password.", "error")
    body = render_template_string("""
    <div class="form-card"><h1>Welcome back</h1><form method="post"><input type="hidden" name="_csrf" value="{{ csrf }}">
    <label>Email</label><input type="email" name="email" required autocomplete="email">
    <label>Password</label><input type="password" name="password" required autocomplete="current-password">
    <button class="btn block">Log in</button></form><p>New here? <a href="{{ url_for('register') }}">Create an account</a></p></div>""")
    return page(body, "Login")

@app.route("/logout")
def logout():
    session.clear()
    flash("You have logged out.", "success")
    return redirect(url_for("home"))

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
                raise ValueError("Enter a shop name and select a valid category.")
            cur = db().execute("""INSERT INTO shops(user_id,name,category,description,location,whatsapp,mpesa_till,image,created_at)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (session["user_id"],name,category,description,location,whatsapp,
                 (request.form.get("mpesa_till") or "").strip(),image,now()))
            shop_id = cur.lastrowid
            db().commit()
            flash("Your shop is live. Add your first products!", "success")
            return redirect(url_for("manage_shop",shop_id=shop_id))
        except ValueError as e:
            flash(str(e), "error")
    body = render_template_string("""
    <div class="form-card"><h1>Create your business page</h1><p class="muted">Your shop will get a public link you can share with customers.</p>
    <form method="post" enctype="multipart/form-data"><input type="hidden" name="_csrf" value="{{ csrf }}">
    <label>Business name</label><input name="name" required maxlength="100" placeholder="e.g. Neema Salon">
    <label>Category</label><select name="category">{% for c in categories %}<option>{{ c }}</option>{% endfor %}</select>
    <label>Business description</label><textarea name="description" maxlength="1000" placeholder="What do you offer?"></textarea>
    <label>Location</label><input name="location" placeholder="e.g. Ruiru Town, Kiambu">
    <label>Owner WhatsApp number</label><input name="whatsapp" required placeholder="254712345678">
    <label>M-Pesa Till / Paybill (optional)</label><input name="mpesa_till" placeholder="Till number">
    <label>Business photo (PNG, JPG or WEBP; max 5MB)</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp">
    <button class="btn block">Publish my shop</button></form></div>""",categories=CATEGORIES)
    return page(body,"Create your shop")

@app.route("/shop/<int:shop_id>")
def public_shop(shop_id):
    shop = db().execute("SELECT s.*,u.name owner_name,u.email owner_email FROM shops s JOIN users u ON u.id=s.user_id WHERE s.id=?",(shop_id,)).fetchone()
    if not shop: abort(404)
    db().execute("UPDATE shops SET views=views+1 WHERE id=?",(shop_id,)); db().commit()
    products = db().execute("SELECT * FROM products WHERE shop_id=? AND active=1 ORDER BY id DESC",(shop_id,)).fetchall()
    reviews = db().execute("SELECT * FROM reviews WHERE shop_id=? ORDER BY id DESC LIMIT 20",(shop_id,)).fetchall()
    rating = db().execute("SELECT ROUND(AVG(stars),1) rating,COUNT(*) count FROM reviews WHERE shop_id=?",(shop_id,)).fetchone()
    body = render_template_string("""
    <section class="hero">{% if shop.image %}<img src="{{ shop.image }}" style="width:100%;max-height:240px;object-fit:cover;border-radius:15px;margin-bottom:15px">{% endif %}
    <span class="tag">{{ shop.category }}</span> {% if shop.owner_email == "demo@biasharabuddy.demo" %}<span class="pill-demo">SAMPLE DEMO BUSINESS</span>{% endif %}<h1>{{ shop.name }}</h1><p>{{ shop.description }}</p>
    <p>📍 {{ shop.location or 'Kenya' }} · ⭐ {{ rating.rating or 'New' }} ({{ rating.count }} reviews)</p>
    <div class="actions"><a class="btn" target="_blank" rel="noopener" href="https://wa.me/{{ shop.whatsapp }}?text={{ ('Hello '+shop.name+', I found your shop on Biashara Buddy.')|urlencode }}">Chat on WhatsApp</a>
    {% if shop.mpesa_till %}<span class="btn light">M-Pesa Till: {{ shop.mpesa_till }}</span>{% endif %}</div></section>
    <h2>Products & services</h2>{% if products %}<div class="grid">{% for p in products %}<article class="card">
    {% if p.image %}<img src="{{ p.image }}" alt="{{ p.name }}">{% else %}<div style="height:150px;background:#e5f4e9;display:grid;place-items:center;font-size:42px">🛍️</div>{% endif %}
    <div class="pad"><h3>{{ p.name }}</h3><p class="muted">{{ p.description }}</p><div class="price">{{ money(p.price) }}</div>
    <p class="small">{{ 'In stock: '+p.stock|string if p.stock>0 else 'Contact shop to confirm availability' }}</p>
    <a class="btn block" href="{{ url_for('checkout',product_id=p.id) }}">Order on WhatsApp →</a></div></article>{% endfor %}</div>
    {% else %}<div class="card pad">Products coming soon. Contact the business on WhatsApp.</div>{% endif %}
    <div class="card pad"><h2>Customer reviews</h2>{% for r in reviews %}<p><b>{{ r.customer_name }}</b> · {{ '⭐'*r.stars }}<br>{{ r.comment }}</p>{% else %}<p class="muted">No reviews yet.</p>{% endfor %}
    <form method="post" action="{{ url_for('review',shop_id=shop.id) }}"><input type="hidden" name="_csrf" value="{{ csrf }}">
    <label>Your name</label><input name="name" required maxlength="60"><label>Rating</label><select name="stars">{% for n in [5,4,3,2,1] %}<option value="{{ n }}">{{ n }} star(s)</option>{% endfor %}</select>
    <label>Comment</label><textarea name="comment" required maxlength="500"></textarea><button class="btn">Submit review</button></form></div>
    """,shop=shop,products=products,reviews=reviews,rating=rating,money=money)
    return page(body,shop["name"])

@app.route("/review/<int:shop_id>",methods=["POST"])
def review(shop_id):
    if not db().execute("SELECT id FROM shops WHERE id=?",(shop_id,)).fetchone(): abort(404)
    name=(request.form.get("name") or "Customer").strip()[:60]
    comment=(request.form.get("comment") or "").strip()[:500]
    try: stars=max(1,min(5,int(request.form.get("stars","5"))))
    except ValueError: stars=5
    if comment:
        db().execute("INSERT INTO reviews(shop_id,customer_name,stars,comment,created_at) VALUES(?,?,?,?,?)",
                     (shop_id,name,stars,comment,now())); db().commit()
        flash("Thank you for reviewing this business.","success")
    return redirect(url_for("public_shop",shop_id=shop_id))

@app.route("/order/<int:product_id>",methods=["GET","POST"])
def checkout(product_id):
    product=db().execute("""SELECT p.*,s.id sid,s.name shop_name,s.whatsapp,s.mpesa_till
        FROM products p JOIN shops s ON s.id=p.shop_id WHERE p.id=? AND p.active=1""",(product_id,)).fetchone()
    if not product: abort(404)
    if request.method=="POST":
        name=(request.form.get("name") or "").strip()[:80]
        location=(request.form.get("location") or "").strip()[:160]
        try:
            phone=clean_phone(request.form.get("phone"))
            qty=max(1,min(100,int(request.form.get("quantity","1"))))
            if product["stock"]>0 and qty>product["stock"]:
                raise ValueError("The requested quantity is more than the available stock.")
            total=product["price"]*qty
            items=[{"product_id":product_id,"name":product["name"],"quantity":qty,"unit_price":product["price"]}]
            cur=db().execute("""INSERT INTO orders(shop_id,customer_name,customer_phone,delivery_location,items_json,total,status,payment_status,created_at)
                VALUES(?,?,?,?,?,?, 'Pending','Not verified',?)""",
                (product["sid"],name,phone,location,__import__("json").dumps(items),total,now()))
            db().commit()
            order_id=cur.lastrowid
            message=f"Hello {product['shop_name']}, I placed order #{order_id}: {qty} x {product['name']} = KSh {total}. Name: {name}. Phone: {phone}. Location: {location}. Please confirm availability and payment details."
            return redirect("https://wa.me/"+product["whatsapp"]+"?text="+quote(message))
        except (ValueError,TypeError) as e:
            flash(str(e),"error")
    body=render_template_string("""
    <div class="form-card"><h1>Place an order</h1><p><b>{{ product.name }}</b> from {{ product.shop_name }}</p><div class="price">{{ money(product.price) }}</div>
    <div class="notice">Your order is recorded as <b>Pending</b>. Payment is not verified by Biashara Buddy. Confirm payment directly with the seller.</div>
    <form method="post"><input type="hidden" name="_csrf" value="{{ csrf }}">
    <label>Your name</label><input name="name" required><label>Your phone number</label><input name="phone" placeholder="0712345678 or 254712345678" required>
    <label>Quantity</label><input type="number" name="quantity" min="1" max="100" value="1" required>
    <label>Delivery / pickup location</label><input name="location" placeholder="Estate, stage or pickup point">
    <button class="btn block">Continue to WhatsApp →</button></form></div>
    """,product=product,money=money)
    return page(body,"Order")

@app.route("/dashboard")
@login_required
def dashboard():
    user_id=session["user_id"]
    shops=db().execute("SELECT * FROM shops WHERE user_id=? ORDER BY id DESC",(user_id,)).fetchall()
    stats=db().execute("""SELECT COUNT(*) orders,COALESCE(SUM(total),0) revenue,
        SUM(CASE WHEN status='Pending' THEN 1 ELSE 0 END) pending
        FROM orders WHERE shop_id IN (SELECT id FROM shops WHERE user_id=?)""",(user_id,)).fetchone()
    body=render_template_string("""
    <section class="hero"><h1>Business dashboard</h1><p>Welcome, {{ current_user.name }}. Manage your shops, products and customer orders.</p>
    <a class="btn" href="{{ url_for('create_shop') }}">＋ Create another shop</a></section>
    <div class="stats"><div class="stat"><b>{{ shops|length }}</b><span class="muted">Your shops</span></div>
    <div class="stat"><b>{{ stats.orders or 0 }}</b><span class="muted">Orders recorded</span></div>
    <div class="stat"><b>{{ money(stats.revenue or 0) }}</b><span class="muted">Order value (not verified payments)</span></div>
    <div class="stat"><b>{{ stats.pending or 0 }}</b><span class="muted">Pending orders</span></div></div>
    <h2>Your businesses</h2>{% if shops %}<div class="grid">{% for s in shops %}<div class="card pad"><span class="tag">{{ s.category }}</span><h3>{{ s.name }}</h3><p class="muted">{{ s.location }}</p><p>👀 {{ s.views }} views</p>
    <div class="actions"><a class="btn" href="{{ url_for('manage_shop',shop_id=s.id) }}">Manage</a><a class="btn light" href="{{ url_for('public_shop',shop_id=s.id) }}">View public page</a></div></div>{% endfor %}</div>
    {% else %}<div class="card pad"><h3>You have not created a shop yet.</h3><a class="btn" href="{{ url_for('create_shop') }}">Create your first shop</a></div>{% endif %}
    """,shops=shops,stats=stats,money=money)
    return page(body,"Dashboard")

@app.route("/manage/<int:shop_id>",methods=["GET","POST"])
@login_required
def manage_shop(shop_id):
    shop=owned_shop(shop_id)
    if request.method=="POST":
        action=request.form.get("action")
        if action=="add_product":
            name=(request.form.get("name") or "").strip()
            try:
                price=int(request.form.get("price","0")); stock=max(0,int(request.form.get("stock","0")))
                image=save_image()
                if not name or price<0: raise ValueError("Enter a product name and a valid price.")
                db().execute("INSERT INTO products(shop_id,name,description,price,stock,image) VALUES(?,?,?,?,?,?)",
                             (shop_id,name,(request.form.get("description") or "").strip(),price,stock,image))
                db().commit(); flash("Product added.","success")
            except (ValueError,TypeError) as e: flash(str(e),"error")
        elif action=="update_shop":
            try:
                whatsapp=clean_phone(request.form.get("whatsapp"))
                image=save_image()
                db().execute("""UPDATE shops SET name=?,category=?,description=?,location=?,whatsapp=?,mpesa_till=?,
                    image=CASE WHEN ?='' THEN image ELSE ? END WHERE id=? AND user_id=?""",
                    ((request.form.get("name") or "").strip(),request.form.get("category","Other"),
                     (request.form.get("description") or "").strip(),(request.form.get("location") or "").strip(),
                     whatsapp,(request.form.get("mpesa_till") or "").strip(),image,image,shop_id,session["user_id"]))
                db().commit(); flash("Shop details updated.","success")
            except ValueError as e: flash(str(e),"error")
        elif action=="delete_product":
            db().execute("DELETE FROM products WHERE id=? AND shop_id=?",(request.form.get("product_id"),shop_id)); db().commit()
            flash("Product deleted.","success")
        return redirect(url_for("manage_shop",shop_id=shop_id))
    shop=owned_shop(shop_id)
    products=db().execute("SELECT * FROM products WHERE shop_id=? ORDER BY id DESC",(shop_id,)).fetchall()
    body=render_template_string("""
    <section class="hero"><span class="tag">OWNER TOOLS</span><h1>{{ shop.name }}</h1><p>Manage your shop details, products and incoming orders.</p>
    <div class="actions"><a class="btn" href="{{ url_for('orders',shop_id=shop.id) }}">View orders</a><a class="btn light" href="{{ url_for('public_shop',shop_id=shop.id) }}">Open public page</a><a class="btn light" href="{{ url_for('export_orders',shop_id=shop.id) }}">Export orders CSV</a></div></section>
    <div class="grid two"><div class="card pad"><h2>Add a product</h2><form method="post" enctype="multipart/form-data"><input type="hidden" name="_csrf" value="{{ csrf }}"><input type="hidden" name="action" value="add_product">
    <label>Product name</label><input name="name" required><label>Description</label><textarea name="description"></textarea>
    <label>Price (KSh)</label><input type="number" name="price" min="0" required><label>Stock quantity (0 means not tracked)</label><input type="number" name="stock" min="0" value="0">
    <label>Product photo</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp"><button class="btn block">Add product</button></form></div>
    <div class="card pad"><h2>Edit shop details</h2><form method="post" enctype="multipart/form-data"><input type="hidden" name="_csrf" value="{{ csrf }}"><input type="hidden" name="action" value="update_shop">
    <label>Business name</label><input name="name" value="{{ shop.name }}" required><label>Category</label><select name="category">{% for c in categories %}<option {{ 'selected' if c==shop.category }}>{{ c }}</option>{% endfor %}</select>
    <label>Description</label><textarea name="description">{{ shop.description }}</textarea><label>Location</label><input name="location" value="{{ shop.location }}">
    <label>WhatsApp</label><input name="whatsapp" value="{{ shop.whatsapp }}" required><label>M-Pesa Till</label><input name="mpesa_till" value="{{ shop.mpesa_till }}">
    <label>Replace shop photo</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp"><button class="btn block">Save shop details</button></form></div></div>
    <h2>Products</h2><div class="card pad">{% for p in products %}<div style="display:flex;justify-content:space-between;gap:12px;align-items:center;border-bottom:1px solid #e2ebe5;padding:10px 0">
    <div><b>{{ p.name }}</b><div class="small muted">{{ money(p.price) }} · Stock {{ p.stock }}</div></div>
    <form method="post"><input type="hidden" name="_csrf" value="{{ csrf }}"><input type="hidden" name="action" value="delete_product"><input type="hidden" name="product_id" value="{{ p.id }}"><button class="btn red">Delete</button></form></div>{% else %}<p class="muted">No products yet. Add your first product above.</p>{% endfor %}</div>
    """,shop=shop,products=products,categories=CATEGORIES,money=money)
    return page(body,"Manage shop")

@app.route("/manage/<int:shop_id>/orders")
@login_required
def orders(shop_id):
    shop=owned_shop(shop_id)
    rows=db().execute("SELECT * FROM orders WHERE shop_id=? ORDER BY id DESC",(shop_id,)).fetchall()
    import json
    parsed=[]
    for row in rows:
        d=dict(row); d["items"]=json.loads(d["items_json"]); parsed.append(d)
    body=render_template_string("""
    <section class="hero"><h1>Orders · {{ shop.name }}</h1><p>Orders are recorded when a customer submits the order form. WhatsApp handoff does not mean payment is complete.</p>
    <a class="btn light" href="{{ url_for('manage_shop',shop_id=shop.id) }}">← Back to manage shop</a></section>
    <div class="card pad" style="overflow-x:auto"><table><tr><th>Order</th><th>Customer</th><th>Items</th><th>Total</th><th>Status</th><th>Payment</th><th>Update</th></tr>
    {% for o in orders %}<tr><td>#{{ o.id }}<br><span class="small muted">{{ o.created_at }}</span></td><td>{{ o.customer_name }}<br>{{ o.customer_phone }}<br>{{ o.delivery_location }}</td>
    <td>{% for item in o.items %}{{ item.quantity }} × {{ item.name }}<br>{% endfor %}</td><td>{{ money(o.total) }}</td><td>{{ o.status }}</td><td>{{ o.payment_status }}</td><td>
    <form method="post" action="{{ url_for('update_order',order_id=o.id) }}"><input type="hidden" name="_csrf" value="{{ csrf }}">
    <select name="status"><option>Pending</option><option>Confirmed</option><option>Completed</option><option>Cancelled</option></select>
    <select name="payment_status"><option>Not verified</option><option>Paid (seller verified)</option><option>Unpaid</option></select><button class="btn">Save</button></form></td></tr>{% else %}<tr><td colspan="7">No orders yet.</td></tr>{% endfor %}</table></div>
    """,shop=shop,orders=parsed,money=money)
    return page(body,"Orders")

@app.route("/order/update/<int:order_id>",methods=["POST"])
@login_required
def update_order(order_id):
    row=db().execute("""SELECT o.id,o.shop_id FROM orders o JOIN shops s ON s.id=o.shop_id
        WHERE o.id=? AND s.user_id=?""",(order_id,session["user_id"])).fetchone()
    if not row: abort(404)
    status=request.form.get("status")
    payment=request.form.get("payment_status")
    if status not in {"Pending","Confirmed","Completed","Cancelled"}: abort(400)
    if payment not in {"Not verified","Paid (seller verified)","Unpaid"}: abort(400)
    db().execute("UPDATE orders SET status=?,payment_status=? WHERE id=?",(status,payment,order_id)); db().commit()
    flash("Order updated. Payment status is a seller-entered record, not an M-Pesa API verification.","success")
    return redirect(url_for("orders",shop_id=row["shop_id"]))

@app.route("/manage/<int:shop_id>/orders.csv")
@login_required
def export_orders(shop_id):
    owned_shop(shop_id)
    rows=db().execute("SELECT id,customer_name,customer_phone,delivery_location,items_json,total,status,payment_status,created_at FROM orders WHERE shop_id=? ORDER BY id DESC",(shop_id,)).fetchall()
    output=io.StringIO(); writer=csv.writer(output)
    writer.writerow(["Order ID","Customer","Phone","Location","Items JSON","Total KES","Status","Payment status","Created"])
    writer.writerows([tuple(r) for r in rows])
    response=make_response("\\ufeff"+output.getvalue())
    response.headers["Content-Type"]="text/csv; charset=utf-8"
    response.headers["Content-Disposition"]=f'attachment; filename="biashara-orders-{shop_id}.csv"'
    return response

@app.route("/tools/assistant",methods=["GET","POST"])
def assistant():
    answer=""
    if request.method=="POST":
        q=(request.form.get("question") or "").lower()
        if any(w in q for w in ["marketing","customers","sell","sales"]):
            answer="Try these actions: post one clear product photo on WhatsApp Status, ask existing customers for referrals, reply quickly, display prices clearly and request honest reviews."
        elif any(w in q for w in ["profit","price","cost"]):
            answer="To estimate gross profit: selling price minus product cost. Track transport, packaging, rent and other expenses separately before calling the remainder net profit."
        elif any(w in q for w in ["name","idea","start"]):
            answer="Start with a product or service people nearby already need. Test demand with a small batch, calculate all costs and collect feedback before investing more."
        else:
            answer="I can help with simple marketing, pricing and business planning. Ask: 'How can I get more customers?' or 'How do I calculate profit?'"
    body=render_template_string("""
    <div class="form-card"><h1>🤖 Business Buddy Assistant</h1><p class="muted">A built-in rule-based helper for basic business questions.</p>
    <form method="post"><input type="hidden" name="_csrf" value="{{ csrf }}"><label>Your question</label><textarea name="question" required placeholder="How can I get more customers?"></textarea><button class="btn">Ask assistant</button></form>
    {% if answer %}<div class="notice"><b>Suggestion</b><p>{{ answer }}</p></div>{% endif %}
    <p class="small muted">This is not a live generative AI service. Connect an AI API and configure its key securely to enable generated answers.</p></div>
    """,answer=answer)
    return page(body,"Business assistant")


@app.route("/judge-demo")
def demo_login():
    user = db().execute(
        "SELECT id FROM users WHERE email=?",
        ("demo@biasharabuddy.demo",)
    ).fetchone()
    if not user:
        flash("Demo account has not been initialized. Restart the application.", "error")
        return redirect(url_for("home"))
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    flash("Judge demo opened. All sample data is labelled.", "success")
    return redirect(url_for("dashboard"))


@app.route("/why-biashara-buddy")
def hackathon_pitch():
    body = render_template_string("""
    <section class="hero">
      <span class="tag">THE HACKATHON STORY</span>
      <h1>Digitising the biashara, not complicating it.</h1>
      <p>Many micro and small businesses rely on social posts and chat messages to sell. Biashara Buddy brings their storefront, product list and order workflow into one shareable experience.</p>
      <a class="btn" href="{{ url_for('demo_login') }}">Open the working demo →</a>
    </section>
    <h2>The problem</h2>
    <div class="feature-grid">
      <div class="feature"><div class="emoji">📱</div><h3>Scattered information</h3><p class="muted">Customers struggle to find current products, prices and locations in long chat threads.</p></div>
      <div class="feature"><div class="emoji">🧾</div><h3>Manual order tracking</h3><p class="muted">Small sellers can lose order details when requests arrive through several channels.</p></div>
      <div class="feature"><div class="emoji">💻</div><h3>Digital barriers</h3><p class="muted">A traditional website can be too expensive or technical for a microbusiness to maintain.</p></div>
    </div>
    <h2>Our solution</h2>
    <div class="card pad"><ol>
      <li>Create a business account.</li><li>Publish a shareable storefront and product catalogue.</li>
      <li>Customers browse products and submit order details.</li>
      <li>Orders are recorded for the owner, with WhatsApp used to continue the conversation.</li>
      <li>The owner manages order status and exports records.</li>
    </ol></div>
    <h2>What makes the prototype different?</h2>
    <div class="grid two">
      <div class="card pad"><h3>🇰🇪 Designed around local workflows</h3><p class="muted">Kenyan shillings, Kenyan mobile numbers, local business categories, M-Pesa Till display and WhatsApp handoff.</p></div>
      <div class="card pad"><h3>🚀 Lightweight onboarding</h3><p class="muted">A seller can create a shop without writing code or commissioning a full website.</p></div>
      <div class="card pad"><h3>📈 Operational visibility</h3><p class="muted">A basic dashboard, order status updates and CSV export help owners organise incoming demand.</p></div>
      <div class="card pad"><h3>🧪 Demo-ready experience</h3><p class="muted">Sample businesses, products, reviews and orders let judges test the workflow immediately.</p></div>
    </div>
    <h2>Roadmap beyond the prototype</h2>
    <div class="card pad"><ul>
      <li>Safaricom Daraja STK Push with secure callbacks and payment reconciliation.</li>
      <li>Merchant verification, customer accounts and delivery integrations.</li>
      <li>Inventory alerts, sales trends and downloadable business reports.</li>
      <li>AI-assisted product descriptions and customer support with an approved API.</li>
      <li>Production deployment with persistent hosting, backups, monitoring and privacy controls.</li>
    </ul></div>
    <div class="notice"><b>Prototype honesty:</b> M-Pesa Till details are displayed for manual payment. This version does not initiate or verify M-Pesa payments. The assistant is rule-based, and demo shops use fictional/sample information.</div>
    """)
    return page(body, "Why Biashara Buddy | Hackathon pitch")


@app.errorhandler(400)
def bad_request(error):
    return page(f'<div class="card pad"><h1>Request could not be processed</h1><p>{error.description}</p><a class="btn" href="{url_for("home")}">Return home</a></div>',"Request error"),400

@app.errorhandler(404)
def not_found(_error):
    return page('<div class="card pad"><h1>Page not found</h1><p>The page or shop may have been removed.</p><a class="btn" href="/">Return home</a></div>',"Not found"),404

@app.context_processor
def inject_helpers():
    return {"money": money, "categories": CATEGORIES}

init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT",5000)), debug=False)
