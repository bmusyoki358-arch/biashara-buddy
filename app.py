BIASHARA BUDDY PLUS — COMPLETE SOURCE CODE
Copy each section into a file with the exact path shown.
==============================================================================


==============================================================================
FILE: app.py
==============================================================================
import os
import re
import hmac
import secrets
import sqlite3
import json
import time
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone
from functools import wraps
from urllib.parse import quote_plus

from flask import (
    Flask, abort, flash, g, redirect, render_template,
    request, session, url_for
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.getenv("DATABASE_PATH", BASE_DIR / "instance" / "biashara_buddy.db"))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", BASE_DIR / "static" / "uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DATABASE.parent.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 7,
)

CATEGORIES = ["Food", "Beauty", "Fashion", "Electronics", "Services", "Other"]
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL,
 email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL,
 role TEXT NOT NULL DEFAULT 'seller' CHECK(role IN ('seller','admin')),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shops (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
 name TEXT NOT NULL,
 category TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '',
 location TEXT NOT NULL DEFAULT '',
 whatsapp TEXT NOT NULL,
 mpesa_till TEXT NOT NULL DEFAULT '',
 image TEXT NOT NULL DEFAULT '',
 views INTEGER NOT NULL DEFAULT 0,
 active INTEGER NOT NULL DEFAULT 1,
 is_demo INTEGER NOT NULL DEFAULT 0,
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
 active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
 customer_name TEXT NOT NULL,
 customer_phone TEXT NOT NULL,
 delivery_location TEXT NOT NULL DEFAULT '',
 items_json TEXT NOT NULL,
 total INTEGER NOT NULL CHECK(total >= 0),
 status TEXT NOT NULL DEFAULT 'Pending',
 payment_method TEXT NOT NULL DEFAULT 'Pay on collection',
 payment_status TEXT NOT NULL DEFAULT 'Not verified',
 sms_opt_in INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS customers (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
 name TEXT NOT NULL,
 phone TEXT NOT NULL,
 points INTEGER NOT NULL DEFAULT 0,
 sms_opt_in INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL,
 UNIQUE(shop_id, phone)
);
CREATE TABLE IF NOT EXISTS loyalty_transactions (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
 order_id INTEGER UNIQUE REFERENCES orders(id) ON DELETE SET NULL,
 points INTEGER NOT NULL,
 note TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory_movements (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
 product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
 quantity_change INTEGER NOT NULL,
 reason TEXT NOT NULL,
 note TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notification_logs (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shop_id INTEGER REFERENCES shops(id) ON DELETE SET NULL,
 recipient TEXT NOT NULL,
 channel TEXT NOT NULL DEFAULT 'SMS',
 category TEXT NOT NULL,
 message TEXT NOT NULL,
 status TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS subscriptions (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
 plan TEXT NOT NULL,
 amount INTEGER NOT NULL,
 status TEXT NOT NULL DEFAULT 'Pending payment',
 payment_reference TEXT NOT NULL DEFAULT '',
 starts_at TEXT NOT NULL DEFAULT '',
 ends_at TEXT NOT NULL DEFAULT '',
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
CREATE INDEX IF NOT EXISTS idx_shops_category ON shops(category, active);
CREATE INDEX IF NOT EXISTS idx_products_shop ON products(shop_id, active);
CREATE INDEX IF NOT EXISTS idx_orders_shop ON orders(shop_id, created_at);
"""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def get_db():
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
    # Safe additive migration for databases created by earlier Biashara Buddy versions.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(shops)")}
    if "is_demo" not in columns:
        conn.execute("ALTER TABLE shops ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
    product_columns = {row[1] for row in conn.execute("PRAGMA table_info(products)")}
    if "created_at" not in product_columns:
        conn.execute("ALTER TABLE products ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")
    order_columns = {row[1] for row in conn.execute("PRAGMA table_info(orders)")}
    if "sms_opt_in" not in order_columns:
        conn.execute("ALTER TABLE orders ADD COLUMN sms_opt_in INTEGER NOT NULL DEFAULT 0")
    for column, declaration in [("sku", "TEXT NOT NULL DEFAULT ''"), ("cost_price", "INTEGER NOT NULL DEFAULT 0"), ("reorder_level", "INTEGER NOT NULL DEFAULT 5")]:
        if column not in product_columns:
            conn.execute(f"ALTER TABLE products ADD COLUMN {column} {declaration}")
    conn.commit()
    conn.close()


def seed_demo_data():
    """Create clearly labelled, repeat-safe demo storefronts and sample products."""
    demo_shops = [
        {
            "slug": "fresh-basket-juja", "owner": "Demo Fresh Basket", "name": "Fresh Basket Grocers",
            "category": "Food", "location": "Juja, Kiambu County", "phone": "0712345678",
            "description": "A sample neighbourhood grocery shop for fresh produce, pantry basics and convenient household shopping.",
            "products": [("Tomatoes (1 kg)", 120, 40, "Fresh market tomatoes, sold by the kilogram."),
                         ("Potatoes (2 kg)", 180, 25, "A handy family-size pack of potatoes."),
                         ("Farm eggs (tray)", 480, 18, "Sample listing for a tray of eggs.")]
        },
        {
            "slug": "nairobi-glow-studio", "owner": "Demo Glow Studio", "name": "Glow Beauty Studio",
            "category": "Beauty", "location": "Ruiru, Kiambu County", "phone": "0722345678",
            "description": "A demo beauty business offering appointment-based services and selected beauty essentials.",
            "products": [("Basic manicure", 700, 12, "Example service listing. Confirm appointment availability."),
                         ("Braiding consultation", 300, 10, "Consultation fee example; final service quote agreed with customer."),
                         ("Beauty care bundle", 950, 8, "A sample bundle listing; contents should be confirmed before purchase.")]
        },
        {
            "slug": "urban-thread-kiambu", "owner": "Demo Urban Threads", "name": "Urban Threads Kenya",
            "category": "Fashion", "location": "Kiambu Town, Kiambu County", "phone": "0732345678",
            "description": "A sample fashion storefront for everyday clothing and accessories.",
            "products": [("Classic T-shirt", 650, 20, "Everyday sample T-shirt listing. Confirm size and colour."),
                         ("Canvas tote bag", 500, 15, "Reusable everyday carry bag."),
                         ("Casual shirt", 1200, 9, "Sample shirt listing; sizes subject to confirmation.")]
        },
        {
            "slug": "smart-tech-thika", "owner": "Demo Smart Tech", "name": "Smart Tech Corner",
            "category": "Electronics", "location": "Thika, Kiambu County", "phone": "0742345678",
            "description": "A demo electronics shop showcasing common accessories. Customers should confirm compatibility before ordering.",
            "products": [("USB-C cable", 350, 30, "Sample charging/data cable listing."),
                         ("Wireless mouse", 850, 14, "Sample computer accessory listing."),
                         ("Phone stand", 400, 22, "Adjustable desk phone stand example.")]
        },
        {
            "slug": "sparkle-laundry-ruiru", "owner": "Demo Sparkle Laundry", "name": "Sparkle Laundry Services",
            "category": "Services", "location": "Ruiru, Kiambu County", "phone": "0752345678",
            "description": "A sample laundry service page with clear service descriptions and booking examples.",
            "products": [("Wash and fold (5 kg)", 600, 50, "Illustrative service price. Confirm turnaround and collection options."),
                         ("Duvet cleaning", 900, 20, "Illustrative service listing; confirm size and fabric requirements."),
                         ("Ironing bundle", 450, 30, "Sample ironing service bundle.")]
        },
        {
            "slug": "craft-corner-nairobi", "owner": "Demo Craft Corner", "name": "Craft Corner Kenya",
            "category": "Other", "location": "Kasarani, Nairobi County", "phone": "0762345678",
            "description": "A demo handmade-gifts storefront showing how creative microbusinesses can list products online.",
            "products": [("Beaded key holder", 250, 35, "Handmade sample accessory listing."),
                         ("Gift card set", 300, 25, "A sample set of greeting cards."),
                         ("Decorative basket", 1100, 7, "Handwoven-style sample home decor listing.")]
        },
    ]
    conn = sqlite3.connect(DATABASE)
    conn.execute("PRAGMA foreign_keys = ON")
    for item in demo_shops:
        email = f"demo+{item['slug']}@biasharabuddy.local"
        row = conn.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if row:
            user_id = row[0]
        else:
            cur = conn.execute(
                "INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                (item["owner"], email, generate_password_hash(secrets.token_urlsafe(40)), "seller", now())
            )
            user_id = cur.lastrowid
        shop = conn.execute("SELECT id FROM shops WHERE user_id=?", (user_id,)).fetchone()
        if shop:
            shop_id = shop[0]
            conn.execute("UPDATE shops SET is_demo=1,active=1 WHERE id=?", (shop_id,))
        else:
            cur = conn.execute(
                """INSERT INTO shops(user_id,name,category,description,location,whatsapp,mpesa_till,
                   image,created_at,is_demo) VALUES(?,?,?,?,?,?,?,?,?,1)""",
                (user_id, item["name"], item["category"], item["description"], item["location"],
                 item["phone"], "", "", now())
            )
            shop_id = cur.lastrowid
        product_count = conn.execute("SELECT COUNT(*) FROM products WHERE shop_id=?", (shop_id,)).fetchone()[0]
        if product_count == 0:
            for product_name, price, stock, description in item["products"]:
                conn.execute(
                    """INSERT INTO products(shop_id,name,description,price,stock,image,active,created_at)
                       VALUES(?,?,?,?,?,'',1,?)""",
                    (shop_id, product_name, description, price, stock, now())
                )
    conn.commit()
    conn.close()

init_db()
seed_demo_data()

def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]

@app.before_request
def protect_posts():
    csrf_token()
    if request.method == "POST":
        sent = (request.headers.get("X-CSRF-Token", "") if request.is_json
                else request.form.get("_csrf", ""))
        expected = session.get("_csrf", "")
        if not sent or not hmac.compare_digest(sent, expected):
            abort(400, "Your form security token expired. Refresh and try again.")

@app.context_processor
def inject_globals():
    return {"csrf": csrf_token, "categories": CATEGORIES, "money": money,
            "current_user": current_user()}

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute(
        "SELECT id,name,email,role FROM users WHERE id=?", (uid,)
    ).fetchone()

def login_required(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapped

def admin_required(fn):
    @wraps(fn)
    @login_required
    def wrapped(*args, **kwargs):
        if current_user()["role"] != "admin":
            abort(403)
        return fn(*args, **kwargs)
    return wrapped

def owned_shop(shop_id=None):
    user = current_user()
    if not user:
        abort(401)
    shop = get_db().execute("SELECT * FROM shops WHERE user_id=?", (user["id"],)).fetchone()
    if not shop or (shop_id is not None and shop["id"] != shop_id):
        abort(404)
    return shop

def money(value):
    return f"KSh {int(value):,}"

def clean_phone(value):
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") and len(digits) == 9:
        digits = "254" + digits
    if not re.fullmatch(r"254[17]\d{8}", digits):
        raise ValueError("Enter a valid Kenyan mobile number, e.g. 0712345678.")
    return digits

def send_sms(phone, message, shop_id=None):
    """Send SMS via Africa's Talking when configured; never fail an order if SMS is down."""
    username = os.getenv("AT_USERNAME", "").strip()
    api_key = os.getenv("AT_API_KEY", "").strip()
    if not username or not api_key or not phone:
        return False
    payload = urllib.parse.urlencode({"username": username, "to": phone, "message": message,
                                      **({"from": os.getenv("AT_SENDER_ID", "").strip()} if os.getenv("AT_SENDER_ID", "").strip() else {})}).encode()
    req = urllib.request.Request("https://api.africastalking.com/version1/messaging", data=payload,
                                 headers={"apiKey": api_key, "Accept": "application/json",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    status = "Failed"
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            status = "Sent" if 200 <= response.status < 300 else "Failed"
    except Exception as exc:
        app.logger.warning("SMS provider request failed: %s", exc)
    try:
        db = get_db()
        db.execute("INSERT INTO notification_logs(shop_id,recipient,channel,category,message,status,created_at) VALUES(?,?,?,?,?,?,?)",
                   (shop_id, phone, "SMS", "Transactional", message[:500], status, now()))
        db.commit()
    except Exception:
        app.logger.exception("Could not record SMS notification result")
    return status == "Sent"


def send_order_sms(product, customer_name, customer_phone, total, order_id, opted_in):
    if opted_in:
        send_sms(customer_phone, f"Biashara Buddy: Thanks {customer_name}. Order #{order_id} received at {product['shop_name']}. Total KSh {total:,}. Seller will confirm.", product["shop_id"])
    if os.getenv("SMS_NOTIFY_SELLERS", "0") == "1":
        send_sms(product["whatsapp"], f"New Biashara Buddy order #{order_id}: {product['name']}; KSh {total:,}. Log in to manage it.", product["shop_id"])


def send_status_sms(order, status):
    if order["sms_opt_in"]:
        send_sms(order["customer_phone"], f"Biashara Buddy: Order #{order['id']} status updated to {status}.", order["shop_id"])


def save_upload(field):
    f = request.files.get(field)
    if not f or not f.filename:
        return ""
    original = secure_filename(f.filename)
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Images must be PNG, JPG, JPEG or WEBP.")
    filename = f"{secrets.token_hex(16)}.{ext}"
    f.save(UPLOAD_DIR / filename)
    return f"/static/uploads/{filename}"

def shop_rating(shop_id):
    row = get_db().execute(
        "SELECT AVG(stars) AS avg_stars, COUNT(*) AS total FROM reviews WHERE shop_id=?",
        (shop_id,)
    ).fetchone()
    return (round(row["avg_stars"], 1) if row["avg_stars"] else None, row["total"])

@app.template_filter("phone_display")
def phone_display(value):
    return value or ""

@app.route("/")
def home():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "All")
    sql = """SELECT s.*, u.name AS owner_name,
             (SELECT COUNT(*) FROM products p WHERE p.shop_id=s.id AND p.active=1) product_count
             FROM shops s JOIN users u ON u.id=s.user_id WHERE s.active=1"""
    args = []
    if category in CATEGORIES:
        sql += " AND s.category=?"
        args.append(category)
    if q:
        sql += """ AND (s.name LIKE ? OR s.description LIKE ? OR s.location LIKE ?
                  OR EXISTS (SELECT 1 FROM products p WHERE p.shop_id=s.id AND p.name LIKE ? AND p.active=1))"""
        args.extend([f"%{q}%"] * 4)
    sql += " ORDER BY s.created_at DESC"
    shops = get_db().execute(sql, args).fetchall()
    return render_template("home.html", shops=shops, q=q, selected_category=category)

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(name) < 2 or len(name) > 80:
            flash("Enter a name between 2 and 80 characters.", "danger")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            flash("Enter a valid email address.", "danger")
        elif len(password) < 10:
            flash("Use a password with at least 10 characters.", "danger")
        else:
            role = "admin" if email == os.getenv("ADMIN_EMAIL", "").strip().lower() and os.getenv("ADMIN_EMAIL") else "seller"
            try:
                db = get_db()
                cur = db.execute(
                    "INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)",
                    (name, email, generate_password_hash(password), role, now())
                )
                db.commit()
                session.clear()
                session["user_id"] = cur.lastrowid
                session.permanent = True
                flash("Account created. Now set up your shop.", "success")
                return redirect(url_for("shop_setup"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.", "danger")
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True
            return redirect(request.args.get("next") or url_for("seller_dashboard"))
        flash("Email or password is incorrect.", "danger")
    return render_template("auth.html", mode="login")

@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("home"))

@app.route("/shop/setup", methods=["GET", "POST"])
@login_required
def shop_setup():
    user = current_user()
    existing = get_db().execute("SELECT id FROM shops WHERE user_id=?", (user["id"],)).fetchone()
    if existing:
        return redirect(url_for("seller_dashboard"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        location = request.form.get("location", "").strip()
        description = request.form.get("description", "").strip()
        try:
            whatsapp = clean_phone(request.form.get("whatsapp", ""))
            image = save_upload("image")
            if len(name) < 2 or category not in CATEGORIES or not location:
                raise ValueError("Complete the shop name, category and location.")
            db = get_db()
            db.execute("""INSERT INTO shops(user_id,name,category,description,location,whatsapp,mpesa_till,image,created_at)
                          VALUES(?,?,?,?,?,?,?,?,?)""",
                       (user["id"], name, category, description, location, whatsapp,
                        request.form.get("mpesa_till", "").strip(), image, now()))
            db.commit()
            flash("Your shop is live. Add your first products.", "success")
            return redirect(url_for("seller_dashboard"))
        except ValueError as e:
            flash(str(e), "danger")
    return render_template("shop_form.html", shop=None)

@app.route("/shop/<int:shop_id>")
def shop_detail(shop_id):
    db = get_db()
    shop = db.execute("""SELECT s.*,u.name owner_name FROM shops s JOIN users u ON u.id=s.user_id
                         WHERE s.id=? AND s.active=1""", (shop_id,)).fetchone()
    if not shop:
        abort(404)
    db.execute("UPDATE shops SET views=views+1 WHERE id=?", (shop_id,))
    db.commit()
    products = db.execute("SELECT * FROM products WHERE shop_id=? AND active=1 ORDER BY id DESC", (shop_id,)).fetchall()
    reviews = db.execute("SELECT * FROM reviews WHERE shop_id=? ORDER BY id DESC LIMIT 30", (shop_id,)).fetchall()
    rating = shop_rating(shop_id)
    return render_template("shop.html", shop=shop, products=products, reviews=reviews, rating=rating)

@app.route("/shop/<int:shop_id>/review", methods=["POST"])
def add_review(shop_id):
    name = request.form.get("customer_name", "").strip()
    comment = request.form.get("comment", "").strip()
    try:
        stars = int(request.form.get("stars", "5"))
    except ValueError:
        stars = 0
    if not get_db().execute("SELECT id FROM shops WHERE id=? AND active=1", (shop_id,)).fetchone():
        abort(404)
    if not name or len(name) > 80 or not comment or len(comment) > 1000 or stars not in range(1, 6):
        flash("Please provide a name, a 1–5 star rating and a short comment.", "danger")
    else:
        db = get_db()
        db.execute("INSERT INTO reviews(shop_id,customer_name,stars,comment,created_at) VALUES(?,?,?,?,?)",
                   (shop_id, name, stars, comment, now()))
        db.commit()
        flash("Thank you for your review.", "success")
    return redirect(url_for("shop_detail", shop_id=shop_id) + "#reviews")

@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = get_db().execute("""SELECT p.*,s.name shop_name,s.id shop_id,s.mpesa_till
                                  FROM products p JOIN shops s ON s.id=p.shop_id
                                  WHERE p.id=? AND p.active=1 AND s.active=1""", (product_id,)).fetchone()
    if not product:
        abort(404)
    return render_template("product.html", product=product)

@app.route("/order/<int:product_id>", methods=["GET", "POST"])
def checkout(product_id):
    db = get_db()
    product = db.execute("""SELECT p.*,s.name shop_name,s.id shop_id,s.mpesa_till,s.whatsapp
                            FROM products p JOIN shops s ON s.id=p.shop_id
                            WHERE p.id=? AND p.active=1 AND s.active=1""", (product_id,)).fetchone()
    if not product:
        abort(404)
    if request.method == "POST":
        name = request.form.get("customer_name", "").strip()
        location = request.form.get("delivery_location", "").strip()
        try:
            phone = clean_phone(request.form.get("customer_phone", ""))
            quantity = int(request.form.get("quantity", "1"))
            if not name or len(name) > 80 or quantity < 1 or quantity > 100:
                raise ValueError("Enter a valid name and quantity (1–100).")
            if product["stock"] < quantity:
                raise ValueError("There is not enough stock for that quantity.")
            total = product["price"] * quantity
            items = [{"product_id": product["id"], "name": product["name"],
                      "quantity": quantity, "unit_price": product["price"]}]
            sms_opt_in = 1 if request.form.get("sms_opt_in") == "yes" else 0
            cur = db.execute("""INSERT INTO orders(shop_id,customer_name,customer_phone,delivery_location,
                                items_json,total,payment_method,sms_opt_in,created_at)
                                VALUES(?,?,?,?,?,?,?,?,?)""",
                             (product["shop_id"], name, phone, location,
                              json.dumps(items), total,
                              request.form.get("payment_method", "Pay on collection"), sms_opt_in, now()))
            db.execute("UPDATE products SET stock=stock-? WHERE id=?", (quantity, product_id))
            db.execute("INSERT INTO inventory_movements(shop_id,product_id,quantity_change,reason,note,created_at) VALUES(?,?,?,?,?,?)",
                       (product["shop_id"], product_id, -quantity, "Sale", f"Order #{cur.lastrowid}", now()))
            db.execute("""INSERT INTO customers(shop_id,name,phone,sms_opt_in,created_at) VALUES(?,?,?,?,?)
                          ON CONFLICT(shop_id,phone) DO UPDATE SET name=excluded.name,sms_opt_in=MAX(customers.sms_opt_in,excluded.sms_opt_in)""",
                       (product["shop_id"], name, phone, sms_opt_in, now()))
            db.commit()
            send_order_sms(product, name, phone, total, cur.lastrowid, sms_opt_in)
            flash(f"Order #{cur.lastrowid} placed. The seller will contact you to confirm.", "success")
            return redirect(url_for("order_confirmation", order_id=cur.lastrowid))
        except (ValueError, TypeError) as e:
            flash(str(e), "danger")
    return render_template("checkout.html", product=product)

@app.route("/order/confirmation/<int:order_id>")
def order_confirmation(order_id):
    order = get_db().execute("""SELECT o.*,s.name shop_name,s.mpesa_till,s.whatsapp
                                FROM orders o JOIN shops s ON s.id=o.shop_id WHERE o.id=?""",
                             (order_id,)).fetchone()
    if not order:
        abort(404)
    # Confirmation page intentionally shows no sensitive customer details.
    return render_template("confirmation.html", order=order)

@app.route("/seller")
@login_required
def seller_dashboard():
    shop = owned_shop()
    db = get_db()
    products = db.execute("SELECT * FROM products WHERE shop_id=? ORDER BY id DESC", (shop["id"],)).fetchall()
    orders = db.execute("SELECT * FROM orders WHERE shop_id=? ORDER BY id DESC LIMIT 50", (shop["id"],)).fetchall()
    total_revenue = db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND status!='Cancelled'",
                               (shop["id"],)).fetchone()[0]
    order_count = db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=?", (shop["id"],)).fetchone()[0]
    rating = shop_rating(shop["id"])
    return render_template("seller.html", shop=shop, products=products, orders=orders,
                           total_revenue=total_revenue, order_count=order_count, rating=rating)

@app.route("/seller/shop/edit", methods=["GET", "POST"])
@login_required
def edit_shop():
    shop = owned_shop()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        category = request.form.get("category", "")
        try:
            whatsapp = clean_phone(request.form.get("whatsapp", ""))
            if len(name) < 2 or category not in CATEGORIES:
                raise ValueError("Enter a valid shop name and category.")
            image = save_upload("image") or shop["image"]
            db = get_db()
            db.execute("""UPDATE shops SET name=?,category=?,description=?,location=?,whatsapp=?,
                          mpesa_till=?,image=? WHERE id=?""",
                       (name, category, request.form.get("description", "").strip(),
                        request.form.get("location", "").strip(), whatsapp,
                        request.form.get("mpesa_till", "").strip(), image, shop["id"]))
            db.commit()
            flash("Shop details updated.", "success")
            return redirect(url_for("seller_dashboard"))
        except ValueError as e:
            flash(str(e), "danger")
    return render_template("shop_form.html", shop=shop)

@app.route("/seller/product/new", methods=["GET", "POST"])
@app.route("/seller/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def product_form(product_id=None):
    shop = owned_shop()
    db = get_db()
    product = None
    if product_id:
        product = db.execute("SELECT * FROM products WHERE id=? AND shop_id=?", (product_id, shop["id"])).fetchone()
        if not product:
            abort(404)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        try:
            price = int(request.form.get("price", "0"))
            stock = int(request.form.get("stock", "0"))
            cost_price = int(request.form.get("cost_price", "0"))
            reorder_level = int(request.form.get("reorder_level", "5"))
            sku = request.form.get("sku", "").strip()[:50]
            if not name or len(name) > 120 or min(price, stock, cost_price, reorder_level) < 0:
                raise ValueError("Enter a product name and non-negative price, cost, stock and reorder level.")
            image = save_upload("image") or (product["image"] if product else "")
            values = (name, request.form.get("description", "").strip(), price, stock, image, sku, cost_price, reorder_level)
            if product:
                old_stock = product["stock"]
                db.execute("""UPDATE products SET name=?,description=?,price=?,stock=?,image=?,sku=?,cost_price=?,reorder_level=?
                              WHERE id=? AND shop_id=?""", (*values, product_id, shop["id"]))
                if stock != old_stock:
                    db.execute("INSERT INTO inventory_movements(shop_id,product_id,quantity_change,reason,note,created_at) VALUES(?,?,?,?,?,?)",
                               (shop["id"], product_id, stock-old_stock, "Stock edit", "Stock count corrected in product editor", now()))
            else:
                latest_plan = db.execute("SELECT plan,status,ends_at FROM subscriptions WHERE shop_id=? ORDER BY id DESC LIMIT 1", (shop["id"],)).fetchone()
                plan_name = "Starter"
                if latest_plan and latest_plan["status"] == "Active" and (not latest_plan["ends_at"] or latest_plan["ends_at"] > now()):
                    plan_name = latest_plan["plan"]
                plan_limit = {"Starter": 20, "Growth": 100, "Pro": 10**9}.get(plan_name, 20)
                current_count = db.execute("SELECT COUNT(*) FROM products WHERE shop_id=? AND active=1", (shop["id"],)).fetchone()[0]
                if current_count >= plan_limit:
                    raise ValueError(f"Your {plan_name} plan allows {plan_limit} active products. Review your subscription to add more.")
                cur = db.execute("""INSERT INTO products(shop_id,name,description,price,stock,image,created_at,sku,cost_price,reorder_level)
                              VALUES(?,?,?,?,?,?,?,?,?,?)""", (shop["id"], name, request.form.get("description", "").strip(), price, stock, image, now(), sku, cost_price, reorder_level))
                if stock:
                    db.execute("INSERT INTO inventory_movements(shop_id,product_id,quantity_change,reason,note,created_at) VALUES(?,?,?,?,?,?)",
                               (shop["id"], cur.lastrowid, stock, "Opening stock", "Initial stock", now()))
            db.commit()
            flash("Product saved.", "success")
            return redirect(url_for("seller_dashboard"))
        except ValueError as e:
            flash(str(e), "danger")
    return render_template("product_form.html", product=product)

@app.post("/seller/product/<int:product_id>/delete")
@login_required
def delete_product(product_id):
    shop = owned_shop()
    db = get_db()
    db.execute("UPDATE products SET active=0 WHERE id=? AND shop_id=?", (product_id, shop["id"]))
    db.commit()
    flash("Product removed from your storefront.", "success")
    return redirect(url_for("seller_dashboard"))

@app.post("/seller/order/<int:order_id>/status")
@login_required
def update_order(order_id):
    shop = owned_shop()
    status = request.form.get("status", "")
    allowed = {"Pending", "Confirmed", "Preparing", "Ready", "Completed", "Cancelled"}
    if status not in allowed:
        abort(400)
    db = get_db()
    order = db.execute("SELECT * FROM orders WHERE id=? AND shop_id=?", (order_id, shop["id"])).fetchone()
    if not order:
        abort(404)
    db.execute("UPDATE orders SET status=? WHERE id=? AND shop_id=?", (status, order_id, shop["id"]))
    if status == "Completed" and order["status"] != "Completed":
        points = int(order["total"] // 100)
        if points > 0:
            customer = db.execute("SELECT id FROM customers WHERE shop_id=? AND phone=?", (shop["id"], order["customer_phone"])).fetchone()
            if customer:
                try:
                    db.execute("INSERT INTO loyalty_transactions(customer_id,order_id,points,note,created_at) VALUES(?,?,?,?,?)",
                               (customer["id"], order_id, points, f"Earned on completed order #{order_id}", now()))
                    db.execute("UPDATE customers SET points=points+? WHERE id=?", (points, customer["id"]))
                except sqlite3.IntegrityError:
                    pass
    db.commit()
    if order["status"] != status:
        send_status_sms(order, status)
    flash("Order status updated. Loyalty points are awarded once when an order is completed.", "success")
    return redirect(url_for("seller_dashboard") + "#orders")

@app.route("/seller/inventory", methods=["GET", "POST"])
@login_required
def inventory_dashboard():
    shop = owned_shop(); db = get_db()
    if request.method == "POST":
        try:
            product_id = int(request.form.get("product_id", "0")); delta = int(request.form.get("quantity_change", "0"))
            reason = request.form.get("reason", "Stock adjustment").strip()[:80]
            note = request.form.get("note", "").strip()[:200]
            product = db.execute("SELECT * FROM products WHERE id=? AND shop_id=? AND active=1", (product_id, shop["id"])).fetchone()
            if not product or delta == 0 or abs(delta) > 100000:
                raise ValueError("Choose a product and enter a non-zero stock adjustment.")
            new_stock = product["stock"] + delta
            if new_stock < 0:
                raise ValueError("Stock cannot become negative.")
            db.execute("UPDATE products SET stock=? WHERE id=?", (new_stock, product_id))
            db.execute("INSERT INTO inventory_movements(shop_id,product_id,quantity_change,reason,note,created_at) VALUES(?,?,?,?,?,?)",
                       (shop["id"], product_id, delta, reason, note, now()))
            db.commit(); flash("Inventory adjustment saved.", "success")
        except (ValueError, TypeError) as exc:
            flash(str(exc), "danger")
        return redirect(url_for("inventory_dashboard"))
    products = db.execute("SELECT * FROM products WHERE shop_id=? AND active=1 ORDER BY (stock<=reorder_level) DESC,name", (shop["id"],)).fetchall()
    movements = db.execute("SELECT m.*,p.name product_name FROM inventory_movements m JOIN products p ON p.id=m.product_id WHERE m.shop_id=? ORDER BY m.id DESC LIMIT 60", (shop["id"],)).fetchall()
    return render_template("inventory.html", shop=shop, products=products, movements=movements)

@app.route("/seller/notifications")
@login_required
def seller_notifications():
    shop = owned_shop()
    logs = get_db().execute("SELECT * FROM notification_logs WHERE shop_id=? ORDER BY id DESC LIMIT 100", (shop["id"],)).fetchall()
    return render_template("notifications.html", logs=logs)

@app.route("/seller/loyalty")
@login_required
def loyalty_dashboard():
    shop = owned_shop(); db = get_db()
    customers = db.execute("SELECT * FROM customers WHERE shop_id=? ORDER BY points DESC, name", (shop["id"],)).fetchall()
    total_points = db.execute("SELECT COALESCE(SUM(points),0) FROM customers WHERE shop_id=?", (shop["id"],)).fetchone()[0]
    return render_template("loyalty.html", customers=customers, total_points=total_points)

SUBSCRIPTION_PLANS = {
    "Starter": {"amount": 0, "features": "Up to 20 active products; standard storefront and order tools"},
    "Growth": {"amount": 999, "features": "Up to 100 active products; inventory reports, loyalty tools and priority support"},
    "Pro": {"amount": 2499, "features": "Unlimited active products; advanced reports, campaigns and priority support"},
}

@app.route("/seller/subscription", methods=["GET", "POST"])
@login_required
def seller_subscription():
    shop = owned_shop(); db = get_db()
    if request.method == "POST":
        plan = request.form.get("plan", "")
        if plan not in SUBSCRIPTION_PLANS:
            abort(400)
        details = SUBSCRIPTION_PLANS[plan]
        db.execute("INSERT INTO subscriptions(shop_id,plan,amount,status,created_at) VALUES(?,?,?,?,?)",
                   (shop["id"], plan, details["amount"], "Active" if plan == "Starter" else "Pending payment", now()))
        db.commit()
        flash("Plan request saved. Paid plans remain pending until payment is independently verified by an administrator.", "success")
        return redirect(url_for("seller_subscription"))
    current = db.execute("SELECT * FROM subscriptions WHERE shop_id=? ORDER BY id DESC LIMIT 1", (shop["id"],)).fetchone()
    history = db.execute("SELECT * FROM subscriptions WHERE shop_id=? ORDER BY id DESC LIMIT 10", (shop["id"],)).fetchall()
    return render_template("subscription.html", plans=SUBSCRIPTION_PLANS, current=current, history=history)

@app.post("/admin/subscription/<int:subscription_id>/activate")
@admin_required
def activate_subscription(subscription_id):
    db = get_db(); sub = db.execute("SELECT * FROM subscriptions WHERE id=?", (subscription_id,)).fetchone()
    if not sub: abort(404)
    if sub["amount"] > 0:
        reference = request.form.get("payment_reference", "").strip()[:100]
        if not reference:
            flash("A verified payment reference is required.", "danger")
            return redirect(url_for("admin_dashboard"))
        db.execute("UPDATE subscriptions SET status='Active',payment_reference=?,starts_at=?,ends_at=? WHERE id=?",
                   (reference, now(), (datetime.now(timezone.utc).replace(year=datetime.now(timezone.utc).year+1)).isoformat(timespec="seconds"), subscription_id))
    else:
        db.execute("UPDATE subscriptions SET status='Active',starts_at=? WHERE id=?", (now(), subscription_id))
    db.commit(); flash("Subscription activated. Confirm the payment independently before using this action.", "success")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    db = get_db()
    stats = {
        "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        "shops": db.execute("SELECT COUNT(*) FROM shops").fetchone()[0],
        "products": db.execute("SELECT COUNT(*) FROM products WHERE active=1").fetchone()[0],
        "orders": db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
        "revenue": db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Cancelled'").fetchone()[0],
    }
    shops = db.execute("""SELECT s.*,u.name owner_name FROM shops s JOIN users u ON u.id=s.user_id
                          ORDER BY s.created_at DESC LIMIT 100""").fetchall()
    subscriptions = db.execute("SELECT sub.*,s.name shop_name FROM subscriptions sub JOIN shops s ON s.id=sub.shop_id ORDER BY sub.id DESC LIMIT 50").fetchall()
    return render_template("admin.html", stats=stats, shops=shops, subscriptions=subscriptions)

@app.route("/ideas")
def ideas():
    return render_template("ideas.html", ideas=IDEA_LIBRARY)


# =========================================================
# BUSINESS NAVIGATION + AI BUSINESS COACH
# =========================================================

BUSINESS_PLAYBOOK = r"""
KENYAN SMALL BUSINESS GROWTH PLAYBOOK

STARTING AND VALIDATING
- Start with a small test batch or a short pilot before committing substantial money.
- Interview likely customers. Ask what they currently buy, what frustrates them, how often they buy and what they would pay.
- Compare at least three suppliers. Record purchase price, transport, packaging, spoilage, transaction fees and time.
- Separate personal money from business money. Keep a daily cashbook and reconcile mobile-money and cash transactions.
- Calculate break-even: fixed costs divided by contribution per unit. Contribution per unit is selling price minus variable cost per unit.
- Do not treat revenue, orders, cash received and profit as the same thing.

CUSTOMER AND SALES GROWTH
- Define one primary customer group and one clear problem solved.
- Use clear product photos, honest descriptions, accurate stock and transparent delivery/collection terms.
- Make it easy to contact the seller. Reply politely and consistently; record common questions.
- Ask satisfied customers for permission to share feedback. Never invent reviews or testimonials.
- Use bundles, repeat-customer reminders, referral offers and seasonal promotions only when margins allow.
- Track enquiries, conversion rate, repeat purchases, average order value, returns and customer complaints.
- Test one marketing channel at a time: WhatsApp Business catalogue/status, local partnerships, posters with permission, social media content or marketplace listings.

OPERATIONS AND CASH MANAGEMENT
- Reorder based on sales velocity and supplier lead time, not guesswork.
- Track stock received, sold, damaged and remaining. Set a minimum stock alert.
- Write simple checklists for opening, closing, quality checks, packing and customer follow-up.
- Negotiate supplier terms carefully; compare total landed cost, quality and reliability, not just unit price.
- Keep an emergency reserve and avoid borrowing for untested demand.
- Price using all costs plus a sustainable margin. Review prices when input costs change.

DIGITAL PRESENCE
- Complete the shop profile, location, category, operating hours, delivery area and WhatsApp contact.
- List each product with price, stock, variations, dimensions/size and delivery information.
- Use consistent branding and original photos. Obtain permission before using other people's images.
- Publish useful content: product demonstrations, FAQs, care instructions, behind-the-scenes processes and customer education.
- Protect accounts with unique passwords and never share passwords, one-time codes or M-Pesa PINs.

KENYAN CONTEXT
- Keep records of sales, expenses, invoices and supplier purchases.
- Check current county permits, tax obligations, consumer-protection rules, data-protection duties and sector-specific licences with official sources or a qualified adviser. Requirements vary by business and location and can change.
- Do not promise guaranteed profit or specific tax/legal outcomes.
- For M-Pesa, use official Daraja integration and server-side payment callbacks. A screenshot or customer message is not payment verification.
- Respect customer privacy. Collect only information needed to fulfil an order and secure it.

FINANCIAL MANAGEMENT AND UNIT ECONOMICS
- Track daily sales by product and payment channel, expenses by category, supplier balances, customer balances and cash withdrawals.
- Calculate gross margin = (selling price - cost of goods) / selling price. Include packaging, delivery subsidy and transaction fees in variable costs.
- Use a weekly cash-flow forecast: opening cash + expected receipts - planned payments. Cash flow is not the same as profit.
- Set reorder points using average daily sales × supplier lead time + safety stock. Review slow-moving stock and expiry dates.
- Do not use customer deposits for unrelated spending; record liabilities and refund obligations.

INVENTORY AND PROCUREMENT
- Assign a SKU to every distinct product/variant. Record supplier, purchase date, unit cost, batch/expiry where relevant and stock movement reason.
- Count high-value and fast-moving items more frequently. Investigate variances rather than silently changing records.
- Classify products by sales value and frequency (ABC analysis). Prioritise availability of A-items and avoid overstocking slow movers.
- For perishable goods use first-expiry-first-out; for other stock use a consistent rotation method.
- Compare supplier lead time, minimum order quantity, defect rate and total landed cost.

CUSTOMER RETENTION AND LOYALTY
- Collect only necessary customer details and obtain clear opt-in before promotional SMS.
- Segment customers by genuine purchase history, not sensitive traits. Send useful, relevant updates with a simple opt-out route.
- A loyalty reward must have written terms, expiry and redemption rules; model its cost before advertising it.
- Resolve complaints with acknowledgement, investigation, fair remedy and a record of the outcome.

PEOPLE, QUALITY AND RISK
- Document roles, daily procedures, quality standards, supplier backup plans and incident escalation.
- Track defects, returns, refunds, on-time fulfilment and customer complaints alongside sales.
- Use written quotations and receipts. Confirm scope, price, delivery date and return terms before work begins.
- Protect customer information, restrict staff access and back up business records.

DIGITAL MARKETING AND EXPERIMENTS
- Build a simple weekly content plan: product education, proof of process, FAQ, offer and customer story with permission.
- Use one measurable campaign objective and a unique code/link. Calculate cost per enquiry and cost per completed order.
- Test bundles and promotions with contribution-margin checks; a discount that increases sales can still reduce cash contribution.
- Ask for reviews after fulfilment, never pay for fabricated ratings and respond professionally to criticism.

IDEA GENERATION CATEGORIES
Food: fruit cups, vegetables, eggs, cereals, packed snacks, baked goods, lunch pre-orders, spice mixes, yoghurt, catering, meal prep, honey, fresh juice.
Fashion: thrift clothing, alterations, school uniform repairs, modest wear, bags, shoes cleaning, accessories, custom printing, knitting, tailoring.
Beauty: braiding, barbering, nail care, makeup appointments, natural hair products, beauty accessories, event styling. Follow applicable hygiene and product-safety rules.
Home: laundry, cleaning, home organisation, plant care, handmade decor, baskets, curtains, repairs, moving help.
Digital/services: CV formatting, tutoring, photography, design, social media content, typing, bookkeeping support, device setup, event planning, delivery coordination.
Agriculture: seedlings, kitchen gardens, poultry products, mushroom growing, compost, animal-feed retail, farm produce aggregation. Check training, biosecurity and local requirements.
Electronics: phone accessories, computer accessories, device setup, printing, stationery, refurbished-device resale with transparent condition and warranty.

A GOOD MINI BUSINESS PLAN
1. Customer: who exactly will buy?
2. Problem: what need do they have?
3. Offer: what product/service and why choose it?
4. Evidence: how many potential customers have been interviewed or tested?
5. Costs: one-off setup, stock, transport, packaging, rent, utilities, labour, fees and taxes where applicable.
6. Price: total unit cost, competitor context, customer willingness to pay and contribution margin.
7. Sales: realistic weekly target and how customers will find the business.
8. Operations: supplier, stock, quality, delivery and returns process.
9. Risks: slow demand, spoilage, supplier failure, seasonality, theft, refunds and cash-flow gaps.
10. 30-day experiment: one small action, budget cap, success metric and review date.
"""

IDEA_LIBRARY = [
    {"category":"Food & drink","name":"Fresh fruit cups","test":"Offer a small pre-order batch to nearby offices or households; measure repeat orders and spoilage."},
    {"category":"Food & drink","name":"Office lunch pre-orders","test":"Survey one workplace, publish a weekly menu and accept orders before buying ingredients."},
    {"category":"Food & drink","name":"Cereals and dry goods","test":"Start with a few fast-moving items and track margins, storage and stock turnover."},
    {"category":"Food & drink","name":"Baked snacks by order","test":"Take advance orders for a limited menu and calculate ingredient, fuel and packaging costs."},
    {"category":"Fashion","name":"Clothing alterations","test":"Offer a small set of common repairs and track time per job and customer referrals."},
    {"category":"Fashion","name":"Curated thrift clothing","test":"Test a small collection with accurate measurements, condition notes and clear return terms."},
    {"category":"Fashion","name":"Custom gift bundles","test":"Create three sample bundles and ask customers which occasion and price range matters."},
    {"category":"Beauty","name":"Appointment-based braiding","test":"Publish a service menu, estimated duration and booking calendar; track enquiries to bookings."},
    {"category":"Beauty","name":"Nail care appointments","test":"Start with a defined service menu and maintain clear hygiene and scheduling practices."},
    {"category":"Home services","name":"Laundry collection coordination","test":"Pilot in one neighbourhood and measure turnaround, transport cost and repeat usage."},
    {"category":"Home services","name":"Home cleaning bookings","test":"Offer a clearly scoped trial package with written inclusions and customer feedback."},
    {"category":"Home services","name":"Plant care service","test":"Test recurring visits with a few households and track travel time and supplies."},
    {"category":"Digital services","name":"Small business product photography","test":"Create a sample portfolio and offer a fixed number of edited photos per package."},
    {"category":"Digital services","name":"Social media content support","test":"Offer a simple weekly content package and measure client time saved and engagement quality."},
    {"category":"Digital services","name":"CV formatting service","test":"Show before/after samples using fictional details and define transparent revision limits."},
    {"category":"Digital services","name":"Basic bookkeeping setup","test":"Offer simple spreadsheet setup and stay within your training and competence."},
    {"category":"Agriculture","name":"Seedlings and kitchen-garden kits","test":"Ask households what they grow, test a small batch and include simple care instructions."},
    {"category":"Agriculture","name":"Compost supply","test":"Validate local demand and check quality, packaging and applicable handling rules."},
    {"category":"Electronics","name":"Phone accessory bundles","test":"Start with a narrow range and clearly list compatibility and supplier warranty terms."},
    {"category":"Electronics","name":"Computer setup assistance","test":"Offer a defined setup checklist and only perform tasks within your skill level."},
    {"category":"Education","name":"Study materials printing coordination","test":"Survey students about subjects, format and delivery points before buying supplies."},
    {"category":"Education","name":"Beginner digital skills tutoring","test":"Offer a short introductory lesson and gather feedback before expanding the curriculum."},
    {"category":"Events","name":"Small event decoration","test":"Build a reusable sample kit and quote transport, setup time and materials separately."},
    {"category":"Events","name":"Gift and hamper assembly","test":"Offer a few price tiers and take orders early to reduce unsold inventory."},
    {"category":"Repairs","name":"Clothing repair pickup point","test":"Partner with a qualified tailor and test collection coordination in one area."},
    {"category":"Repairs","name":"Household item repair referrals","test":"Build a vetted referral list and disclose whether you are the service provider or connector."},
]

@app.route("/guide")
def navigation_guide():
    return render_template("guide.html")

@app.route("/assistant")
def business_assistant():
    return render_template("assistant.html", ai_enabled=bool(os.getenv("OPENAI_API_KEY")))

@app.route("/api/assistant", methods=["POST"])
def assistant_api():
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("message", "")).strip()
    if not question or len(question) > 1800:
        return {"error": "Write a question of up to 1,800 characters."}, 400

    # Simple per-session throttle to protect API usage. For multi-worker production,
    # replace this with a shared Redis-backed rate limiter.
    now_ts = time.time()
    last_ts = session.get("assistant_last_request", 0)
    if now_ts - float(last_ts) < 2.0:
        return {"error": "Please wait a moment before sending another question."}, 429
    session["assistant_last_request"] = now_ts

    context = "\n\nBUSINESS IDEA EXAMPLES:\n" + "\n".join(
        f"- {x['category']}: {x['name']}. Validation: {x['test']}" for x in IDEA_LIBRARY
    )
    shop_context = ""
    if current_user():
        owned = get_db().execute("SELECT id,name,category,location FROM shops WHERE user_id=?", (current_user()["id"],)).fetchone()
        if owned:
            db = get_db()
            product_count = db.execute("SELECT COUNT(*) FROM products WHERE shop_id=? AND active=1", (owned["id"],)).fetchone()[0]
            low_stock = db.execute("SELECT COUNT(*) FROM products WHERE shop_id=? AND active=1 AND stock<=reorder_level", (owned["id"],)).fetchone()[0]
            month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
            orders_30d = db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND created_at>=?", (owned["id"], month_start)).fetchone()[0]
            shop_context = (f"\n\nSIGNED-IN SELLER CONTEXT (aggregate only): shop={owned['name']}; category={owned['category']}; "
                            f"general location={owned['location']}; active products={product_count}; low-stock products={low_stock}; "
                            f"orders since start of current month={orders_30d}. Use only when relevant; do not infer profit or payment receipt.")
    instructions = (
        "You are Biashara Buddy Coach, a practical and encouraging small-business coach for people "
        "building ethical, sustainable micro and small businesses in Kenya. Give clear, actionable "
        "steps and realistic examples in KSh where useful. Ask at most one clarifying question when "
        "necessary. Distinguish assumptions from facts. Never guarantee income or profit. Encourage "
        "small validation tests, accurate bookkeeping, customer care, safe operations and checking "
        "current official county, tax, licensing and sector requirements. Do not ask for passwords, "
        "M-Pesa PINs, one-time codes or sensitive customer data. Do not claim an M-Pesa payment is "
        "verified unless a trusted server callback confirms it. Keep advice age-appropriate and do not "
        "encourage borrowing or risky financial commitments. Use the following knowledge library as "
        "background, but explain when details need local verification.\n\n" + BUSINESS_PLAYBOOK + context + shop_context
    )

    history = payload.get("history", [])
    if not isinstance(history, list):
        history = []
    safe_history = []
    for item in history[-8:]:
        if not isinstance(item, dict) or item.get("role") not in {"user", "assistant"}:
            continue
        content = str(item.get("content", "")).strip()[:1800]
        if content:
            safe_history.append({"role": item["role"], "content": content})
    safe_history.append({"role": "user", "content": question})

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if api_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=api_key, timeout=25.0, max_retries=1)
            response = client.responses.create(
                model=os.getenv("OPENAI_MODEL", "gpt-5.5"),
                instructions=instructions,
                input=safe_history,
                max_output_tokens=900,
            )
            answer = (response.output_text or "I couldn't produce an answer just now.").strip()
            return {"answer": answer, "mode": "ai"}
        except Exception:
            app.logger.exception("Business assistant API request failed")
            # Safe local fallback below keeps the helper useful if the API is unavailable.

    q = question.lower()
    matches = [idea for idea in IDEA_LIBRARY if any(term in q for term in idea["category"].lower().split())]
    if any(word in q for word in ["business plan", "30-day", "30 day", "growth plan", "action plan"]):
        answer = ("Use this practical 30-day plan:\n"
                  "Week 1 — Validate: define one customer group, interview five potential buyers, compare three suppliers and choose one small offer.\n"
                  "Week 2 — Test: sell a small batch or pilot, record every cost and customer question, and ask for feedback.\n"
                  "Week 3 — Improve: calculate contribution per sale, fix the biggest service or stock problem, and test one marketing channel.\n"
                  "Week 4 — Review: compare enquiries, completed orders, repeat purchases, cash collected, expenses and remaining stock.\n"
                  "Your one-page plan should state customer, problem, offer, evidence, startup costs, unit economics, sales channel, operations, risks and a measurable weekly target. Keep the test budget small and do not assume sales are guaranteed.")
    elif any(word in q for word in ["idea", "start", "business", "which business", "side hustle"]):
        chosen = matches[:5] if matches else IDEA_LIBRARY[:6]
        answer = "Here are practical ideas to validate first:\n\n" + "\n".join(
            f"• {x['name']} ({x['category']}): {x['test']}" for x in chosen
        )
        answer += "\n\nBefore spending much, talk to potential customers, test a small batch, calculate all costs and record actual sales and expenses."
    elif any(word in q for word in ["market", "advert", "customer", "sell", "promot"]):
        answer = ("Try this simple 7-day marketing experiment:\n"
                  "1. Choose one customer group and one product.\n"
                  "2. Improve the product listing with an honest photo, price, stock and delivery terms.\n"
                  "3. Share useful product information through one suitable channel.\n"
                  "4. Ask interested customers what stopped them from ordering.\n"
                  "5. Track enquiries, completed orders, costs and repeat customers.\n"
                  "6. Keep the channel that produces profitable orders; stop what does not.\n"
                  "7. Ask happy customers for permission to share genuine feedback.")
    elif any(word in q for word in ["profit", "price", "cost", "break even", "margin"]):
        answer = ("Use this basic pricing check:\n"
                  "• Unit variable cost = stock + packaging + transport allocation + transaction fees + other per-sale costs.\n"
                  "• Contribution per unit = selling price − unit variable cost.\n"
                  "• Break-even units = monthly fixed costs ÷ contribution per unit.\n"
                  "Include rent, utilities, wages and permits where applicable. If contribution is zero or negative, review the price, sourcing or offer before scaling. Share your selling price and costs (no private account details) and I can calculate an example.")
    elif any(word in q for word in ["stock", "inventory", "reorder", "sku", "supplier"]):
        answer = ("Use a stock card for each SKU: opening quantity, purchases/receipts, sales, damaged/expired items, adjustments and closing quantity. "
                  "Set a reorder point from average daily sales × supplier lead time + a small safety buffer. Flag items at or below their reorder level, "
                  "count fast-moving/high-value items regularly, record every adjustment with a reason, and rotate perishable goods by earliest expiry. "
                  "Compare suppliers by total landed cost, quality and reliability—not price alone.")
    elif any(word in q for word in ["loyalty", "repeat customer", "retention", "points"]):
        answer = ("Keep loyalty simple and affordable: award points only for completed/paid orders, publish the earning and redemption rules, "
                  "set a clear reward value and expiry, and calculate the reward cost against contribution margin. Ask customers before sending promotional SMS, "
                  "include an opt-out method, and measure repeat-purchase rate rather than points issued alone.")
    elif any(word in q for word in ["subscription", "plan", "pricing tier", "membership"]):
        answer = ("Design seller plans around measurable value: product limits, inventory reports, sales analytics, loyalty features and support. "
                  "Keep a useful free tier, state monthly/annual pricing and renewal/cancellation terms clearly, and never activate a paid plan based only on a screenshot. "
                  "Reconcile provider payment callbacks or independently verified references before enabling paid features.")
    elif any(word in q for word in ["sms", "notification", "message"]):
        answer = ("Use transactional SMS for order receipts and status changes, and separate marketing SMS from service messages. "
                  "Get explicit marketing consent, store the consent timestamp/source, provide opt-out, limit message frequency and avoid sensitive details. "
                  "Use a reputable provider, keep API credentials server-side, log delivery status and never include passwords, PINs or payment secrets.")
    elif any(word in q for word in ["cash flow", "cashflow", "budget", "forecast"]):
        answer = ("Make a weekly cash-flow forecast: opening available cash + realistic expected receipts − planned payments = projected closing cash. "
                  "List supplier purchases, rent, transport, packaging, wages, utilities, fees and tax obligations separately. "
                  "Use conservative sales estimates, keep business and personal money separate, and update the forecast weekly. "
                  "Do not treat unpaid orders or unverified M-Pesa messages as cash received.")
    elif any(word in q for word in ["customer service", "complaint", "refund", "return"]):
        answer = ("Use a simple service recovery process: acknowledge the customer promptly, listen without arguing, check the order and evidence, "
                  "explain the available fair options, agree on the next step and record the outcome. Publish delivery, cancellation and return terms before purchase. "
                  "Track complaint themes so you can fix recurring causes rather than only replying to individual cases.")
    elif any(word in q for word in ["record", "bookkeep", "cash", "finance", "money"]):
        answer = ("Start a daily cashbook with date, description, money received, money spent, payment method and receipt/reference. "
                  "Track stock separately. Reconcile cash and mobile-money records regularly, keep personal and business funds separate, "
                  "and review sales, expenses, cash received, outstanding orders and profit as different figures.")
    else:
        answer = ("I can help with business ideas, validating demand, pricing, marketing, stock control, customer service, "
                  "cashbooks, online listings and a 30-day growth plan. Tell me what you sell or want to start, your general area, "
                  "and the main challenge. Avoid sharing passwords, M-Pesa PINs or customer private information.\n\n"
                  "For a strong first step: speak to five likely customers, compare three suppliers and test one small offer before scaling.")
    return {"answer": answer, "mode": "knowledge-base"}


@app.route("/health")
def health():
    return {"status": "ok", "service": "Biashara Buddy"}

@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https: data:; style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; "
        "font-src 'self' https://fonts.gstatic.com; script-src 'self' 'unsafe-inline'; "
        "connect-src 'self'; frame-ancestors 'none';"
    )
    return response

@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404

@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You don't have permission to access this page."), 403

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")

==============================================================================
FILE: .env.example
==============================================================================
# Set a long random value before deployment
SECRET_KEY=replace-with-a-long-random-secret
DATABASE_PATH=instance/biashara_buddy.db
UPLOAD_DIR=static/uploads
COOKIE_SECURE=1
FLASK_DEBUG=0
# The account registered with this email receives the admin role
ADMIN_EMAIL=admin@example.com

# M-Pesa Daraja is NOT activated in this build. Add credentials only
# when implementing and testing the official STK Push + callback flow.
MPESA_ENV=sandbox
MPESA_CONSUMER_KEY=
MPESA_CONSUMER_SECRET=
MPESA_SHORTCODE=
MPESA_PASSKEY=
MPESA_CALLBACK_URL=

# Optional AI coach integration (keep this key server-side; never expose it in HTML/JS)
OPENAI_API_KEY=
OPENAI_MODEL=gpt-5.5

# Optional Africa's Talking SMS integration (transactional messages only)
AT_USERNAME=sandbox
AT_API_KEY=
AT_SENDER_ID=
# Set to 1 only after confirming the seller has agreed to receive order alerts
SMS_NOTIFY_SELLERS=0

==============================================================================
FILE: .gitignore
==============================================================================
*.pyc
__pycache__/
.env
instance/
static/uploads/*
!static/uploads/.gitkeep

==============================================================================
FILE: Procfile
==============================================================================
web: gunicorn app:app

==============================================================================
FILE: README.md
==============================================================================
# Biashara Buddy — Advanced Edition

A persistent Flask marketplace starter for Kenyan small businesses.

## Included
- Customer/seller registration and secure password hashing
- Seller storefront setup and editing
- Product create/edit/archive with stock quantities
- Search and category filtering
- Checkout that creates real database orders and reduces stock
- Seller order dashboard and status management
- Customer reviews and ratings
- Admin overview (account role assigned through `ADMIN_EMAIL`)
- CSRF protection, secure session-cookie settings and basic security headers
- SQLite by default; configurable database path
- Image uploads with extension allow-list and randomized filenames
- Business idea library with 26 practical validation prompts
- Repeat-safe demo data: six clearly labelled demo shops and sample products
- Navigation guide for shoppers, sellers and administrators
- Africa's Talking transactional SMS integration for order receipts/status updates, with customer opt-in and delivery logs
- Advanced inventory: SKU, unit cost, reorder threshold, stock adjustments and movement history
- Customer loyalty profiles and points (1 point per KSh 100 on completed orders; reward redemption is not yet automated)
- Seller subscription plans (Starter/Growth/Pro), manual payment verification workflow and active-product limits
- Expanded AI business coach playbook covering pricing, cash flow, stock, customer retention, marketing, operations and business planning; optional shop-level aggregate context
- Business Coach with a built-in Kenya-focused playbook and optional OpenAI Responses API integration

## Run locally
1. Install Python 3.10+.
2. Create and activate a virtual environment.
3. Install dependencies:
   `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and set `SECRET_KEY`, `ADMIN_EMAIL`, and local settings.
5. Export the variables from `.env` in your shell (or use your preferred environment manager).
6. Start:
   `python app.py`
7. Open `http://127.0.0.1:5000`.

The database is created automatically at `instance/biashara_buddy.db`.

## Important configuration
- Set `COOKIE_SECURE=1` only when serving the site over HTTPS.
- Never deploy with a predictable `SECRET_KEY`.
- Use PostgreSQL and managed object storage for a larger production deployment.
- Back up the database and uploaded images.
- Add rate limiting, email verification, password reset, monitoring, malware scanning for uploads, and a tested database migration process before public launch.
- Set `ADMIN_EMAIL` before registering the admin account. The role is assigned only when that exact email registers.

## M-Pesa status
This edition records a customer's selected payment method and displays the shop's till information. It does **not** initiate STK Push, verify callbacks, or mark payments as paid. Do not treat an order as paid based on a screenshot or customer claim. A live Daraja integration requires registered Daraja credentials, a public HTTPS callback endpoint, callback signature/validation strategy, transaction idempotency, reconciliation, and sandbox testing before production.

## Order and revenue semantics
Orders are created only when a customer submits checkout. A created order is not proof of payment. Seller revenue in the dashboard is the value of non-cancelled orders, not verified cash received.

## Existing demo data
The old version stored shops, reviews and sales in Python lists, which disappear on restart and included demo PINs. This upgraded edition starts with a clean database and requires seller accounts. The old sample shops are not automatically imported.


## Demo shops
On startup, the app safely seeds six sample shops across Juja, Ruiru, Kiambu Town, Thika and Kasarani. They are labelled as demo listings and have sample products. Demo owner accounts use random, undisclosed passwords and are not intended for login. The seed process is repeat-safe and will not duplicate existing demo shops. Remove demo shops before launching a real public marketplace if you do not want sample listings visible.

## Navigation helper
Use `/guide` for role-based navigation. Shop pages include a map-search link based on the seller-entered location. Verify the location with the seller before travelling.

## AI Business Coach
Use `/assistant` for the interactive coach. Without an API key it uses a built-in playbook and idea library. For model-powered answers, set `OPENAI_API_KEY` on the server and optionally `OPENAI_MODEL` (default `gpt-5.5`). The app calls the OpenAI Responses API from the Flask backend; the key is never sent to the browser. Add usage limits, monitoring and budget controls before public launch. API usage may incur charges. See the official [OpenAI Responses API documentation](https://developers.openai.com/api/reference/python/resources/responses/methods/create).

The coach is educational, not a substitute for official tax, legal, licensing, accounting or sector-specific advice. It does not execute payments, access customer records or guarantee business outcomes.


## SMS notifications
Configure `AT_USERNAME`, `AT_API_KEY` and optionally `AT_SENDER_ID` in the server environment to use Africa's Talking. Customer order/status SMS is sent only when the customer ticks the transactional SMS consent box at checkout. Seller order alerts are off by default; enable `SMS_NOTIFY_SELLERS=1` only after the seller has agreed to receive them. SMS provider failures do not cancel orders. Notification attempts are recorded in `notification_logs`. This build sends transactional messages only; it does not send promotional campaigns or provide a complete opt-out keyword workflow. Test with the provider sandbox before production.

## Inventory
Sellers can manage SKUs, cost prices, stock quantities and reorder thresholds from the product editor and `/seller/inventory`. Sales, opening stock and manual adjustments are recorded in an inventory movement ledger. Counts and cost prices should be checked against physical stock and supplier documents.

## Customer loyalty
Customer profiles are created from orders. One point is recorded per KSh 100 when an order is marked Completed, with a unique order ledger preventing duplicate points. The dashboard is at `/seller/loyalty`. Reward redemption, customer self-service balance lookup and published reward terms still need to be implemented before launching a points programme publicly.

## Seller subscriptions
The sample plans are Starter (20 active products), Growth (100) and Pro (unlimited). Paid subscription requests remain Pending until an administrator independently verifies payment and activates them in the admin panel. This is a manual workflow, not automated M-Pesa billing; no payment is collected by the subscription form. Change the sample plan prices in `SUBSCRIPTION_PLANS` before publishing.

## AI coach expansion
The coach includes guidance on business validation, pricing and break-even, cash flow, supplier selection, inventory, marketing experiments, loyalty, customer service, operational controls and Kenyan compliance checks. Signed-in sellers may receive aggregate shop context (active listing count, low-stock count and current-month order count). Without `OPENAI_API_KEY`, answers use local keyword-based guidance; configure the key server-side for model-powered responses.

==============================================================================
FILE: requirements.txt
==============================================================================
Flask>=3.0,<4.0
gunicorn>=22.0,<24.0
openai>=1.0.0

==============================================================================
FILE: templates/admin.html
==============================================================================
{% extends "base.html" %}{% block content %}<h1>Platform administration</h1><div class="grid">{% for key,label in [('users','Users'),('shops','Shops'),('products','Active products'),('orders','Orders'),('revenue','Recorded order value')] %}<div class="stat">{{label}}<b>{{money(stats[key]) if key=='revenue' else stats[key]}}</b></div>{% endfor %}</div><h2>Shops</h2><div class="tablewrap"><table><tr><th>Shop</th><th>Owner</th><th>Category</th><th>Views</th></tr>{% for s in shops %}<tr><td>{{s.name}}</td><td>{{s.owner_name}}</td><td>{{s.category}}</td><td>{{s.views}}</td></tr>{% endfor %}</table></div><h2>Subscription approvals</h2><div class="tablewrap"><table><tr><th>Shop</th><th>Plan</th><th>Amount</th><th>Status</th><th>Activate after verification</th></tr>{% for sub in subscriptions %}<tr><td>{{sub.shop_name}}</td><td>{{sub.plan}}</td><td>{{money(sub.amount)}}</td><td>{{sub.status}}</td><td>{% if sub.status!='Active' %}<form method="post" action="{{url_for('activate_subscription',subscription_id=sub.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}">{% if sub.amount>0 %}<input name="payment_reference" placeholder="Verified payment ref" required>{% endif %}<button class="btn">Activate</button></form>{% else %}Active{% endif %}</td></tr>{% else %}<tr><td colspan="5">No subscription requests.</td></tr>{% endfor %}</table></div>{% endblock %}

==============================================================================
FILE: templates/assistant.html
==============================================================================
{% extends "base.html" %}{% block title %}AI Business Coach | Biashara Buddy{% endblock %}{% block content %}
<section class="hero"><span class="pill">BIASHARA BUDDY COACH</span><h1>Your practical business growth partner.</h1><p>Explore business ideas, test demand, calculate prices, improve marketing, manage stock and build a realistic action plan.</p><p><b>{% if ai_enabled %}AI mode is configured{% else %}Knowledge-base mode is active{% endif %}</b> · The coach also has a built-in Kenya-focused business playbook.</p></section>
<div class="grid" style="grid-template-columns: minmax(0,2fr) minmax(230px,1fr);align-items:start">
<section class="card cardbody"><h2>Ask your business coach</h2><div id="chat" aria-live="polite" style="height:390px;overflow:auto;background:#f6f9f7;border:1px solid var(--line);border-radius:13px;padding:14px;margin:12px 0"><div class="flash">Hello! Tell me what business you run or want to start. I can help you plan practical next steps. Please don't share passwords, M-Pesa PINs or private customer information.</div></div>
<form id="coach-form"><input type="hidden" id="csrf-token" value="{{csrf()}}"><label for="coach-message">Your question</label><textarea id="coach-message" maxlength="1800" required placeholder="Example: I have KSh 5,000 and want to test a small food business. How should I start?"></textarea><button class="btn" id="send-button">Send question</button><span class="muted" id="coach-status" style="margin-left:10px"></span></form></section>
<aside class="card cardbody"><h3>Try asking</h3><div class="actions" style="display:block"><button class="btn light block prompt" type="button" data-prompt="Give me 10 low-cost business ideas I can test in Kenya.">10 business ideas</button><br><button class="btn light block prompt" type="button" data-prompt="Help me create a simple 30-day business growth plan.">30-day growth plan</button><br><button class="btn light block prompt" type="button" data-prompt="How do I calculate my selling price and break-even point?">Pricing and profit</button><br><button class="btn light block prompt" type="button" data-prompt="How can I attract customers and increase repeat purchases?">Find more customers</button><br><button class="btn light block prompt" type="button" data-prompt="Create a simple daily cashbook and stock-control routine for my shop.">Cashbook and stock</button></div><p class="muted" style="font-size:12px">AI suggestions are educational, not guarantees. Verify current legal, tax, permit and sector requirements with official sources or a qualified adviser.</p></aside></div>
<script>
const chat=document.getElementById('chat'), form=document.getElementById('coach-form'), box=document.getElementById('coach-message'), send=document.getElementById('send-button'), status=document.getElementById('coach-status');
const history=[];
function bubble(text,who){const el=document.createElement('div');el.style.cssText='white-space:pre-wrap;background:'+(who==='you'?'#eaf8ef':'white')+';border:1px solid #e2ebe5;border-radius:12px;padding:12px;margin:9px 0;line-height:1.55';const label=document.createElement('b');label.textContent=who==='you'?'You':'Biashara Buddy Coach';const body=document.createElement('div');body.textContent=text;el.append(label,body);chat.appendChild(el);chat.scrollTop=chat.scrollHeight;}
async function ask(text){if(!text.trim())return;bubble(text,'you');box.value='';send.disabled=true;status.textContent='Thinking…';try{const res=await fetch('/api/assistant',{method:'POST',headers:{'Content-Type':'application/json','X-Requested-With':'fetch','X-CSRF-Token':document.getElementById('csrf-token').value},body:JSON.stringify({message:text,history:history.slice(-8)})});const data=await res.json();if(!res.ok)throw new Error(data.error||'The coach is unavailable.');bubble(data.answer,'coach');history.push({role:'user',content:text},{role:'assistant',content:data.answer});if(history.length>10)history.splice(0,history.length-10);status.textContent=data.mode==='ai'?'AI-powered answer':'Built-in business guide';}catch(e){bubble(e.message,'coach');status.textContent='';}finally{send.disabled=false;box.focus();}}
form.addEventListener('submit',e=>{e.preventDefault();ask(box.value)});document.querySelectorAll('.prompt').forEach(b=>b.addEventListener('click',()=>ask(b.dataset.prompt)));
</script>{% endblock %}

==============================================================================
FILE: templates/auth.html
==============================================================================
{% extends "base.html" %}{% block title %}{{'Create account' if mode=='register' else 'Log in'}}{% endblock %}{% block content %}<h1>{{'Create your account' if mode=='register' else 'Welcome back'}}</h1><form class="form" method="post"><input type="hidden" name="_csrf" value="{{csrf()}}">{% if mode=='register' %}<label>Your name</label><input name="name" required maxlength="80">{% endif %}<label>Email</label><input name="email" type="email" required autocomplete="email"><label>Password</label><input name="password" type="password" required minlength="10" autocomplete="{{'new-password' if mode=='register' else 'current-password'}}">{% if mode=='register' %}<small class="muted">Use at least 10 characters.</small>{% endif %}<button class="btn block">{{'Create account' if mode=='register' else 'Log in'}}</button><p>{% if mode=='register' %}Already registered? <a href="/login">Log in</a>{% else %}New here? <a href="/register">Create an account</a>{% endif %}</p></form>{% endblock %}

==============================================================================
FILE: templates/base.html
==============================================================================
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#087443"><title>{% block title %}Biashara Buddy{% endblock %}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{--green:#087443;--dark:#073d29;--lime:#d7f7a5;--bg:#f5f8f6;--ink:#17251d;--muted:#68776e;--line:#e2ebe5}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px Inter,Arial,sans-serif}a{color:var(--green);text-decoration:none}
.nav{background:white;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}.navin{max-width:1150px;margin:auto;padding:14px 20px;display:flex;align-items:center;justify-content:space-between;gap:15px;flex-wrap:wrap}
.logo{font-size:22px;font-weight:800;color:var(--dark)}.logo span{color:var(--green)}.links{display:flex;gap:14px;align-items:center;flex-wrap:wrap}.links a{font-weight:600;color:#435349}
.wrap{max-width:1150px;margin:28px auto;padding:0 20px}.hero{background:linear-gradient(120deg,#073d29,#087443);color:white;padding:38px;border-radius:24px;margin-bottom:24px}.hero h1{font-size:clamp(30px,5vw,48px);line-height:1.08;margin:0 0 12px}.hero p{color:#e5f5e9;max-width:720px;line-height:1.6}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:18px}.card{background:white;border:1px solid var(--line);border-radius:18px;overflow:hidden;box-shadow:0 8px 24px #073d2910}.cardbody{padding:18px}.card img{width:100%;height:180px;object-fit:cover;background:#eaf1ec}.muted{color:var(--muted)}.pill{display:inline-block;background:#eaf8ef;color:var(--green);padding:5px 10px;border-radius:999px;font-size:12px;font-weight:700}
.btn{display:inline-block;border:0;background:var(--green);color:white;padding:12px 17px;border-radius:11px;font-weight:700;cursor:pointer}.btn.dark{background:var(--dark)}.btn.light{background:#eaf8ef;color:var(--green)}.btn.red{background:#b42318}.btn.block{display:block;text-align:center;width:100%}
input,textarea,select{width:100%;padding:12px 13px;border:1px solid #ccd9d0;border-radius:10px;margin:6px 0 15px;font:inherit;background:white}textarea{min-height:100px}label{font-weight:700;font-size:13px}.form{max-width:650px;background:white;padding:24px;border-radius:18px;border:1px solid var(--line)}
.row{display:flex;gap:12px;flex-wrap:wrap}.row>*{flex:1;min-width:180px}.flash{padding:12px 15px;border-radius:10px;margin:10px 0;background:#eaf8ef;color:#075b35}.flash.danger{background:#fff0ef;color:#9b1c13}.flash.warning{background:#fff7df;color:#795600}
.stat{background:white;border:1px solid var(--line);border-radius:15px;padding:18px}.stat b{display:block;font-size:25px;margin-top:5px}.tablewrap{overflow:auto;background:white;border-radius:16px;border:1px solid var(--line)}table{width:100%;border-collapse:collapse;min-width:650px}th,td{text-align:left;padding:12px;border-bottom:1px solid var(--line);vertical-align:middle}th{background:#f1f6f2;font-size:13px}
footer{text-align:center;color:var(--muted);padding:35px 15px}.actions{display:flex;gap:8px;flex-wrap:wrap;margin:15px 0}
@media(max-width:600px){.hero{padding:25px}.wrap{margin:18px auto}.navin{padding:12px 15px}.links{gap:9px}}
</style></head><body>
<header class="nav"><div class="navin"><a class="logo" href="/">🛍️ Biashara <span>Buddy</span></a>
<nav class="links"><a href="/">Marketplace</a><a href="/ideas">Business ideas</a><a href="/guide">Navigation guide</a><a href="/assistant">AI business coach</a>{% if current_user %}<a href="/seller/inventory">Inventory</a><a href="/seller/loyalty">Loyalty</a><a href="/seller/notifications">SMS logs</a><a href="/seller/subscription">Plans</a>{% endif %}
{% if current_user %}<a href="/seller">My dashboard</a>{% if current_user.role=='admin' %}<a href="/admin">Admin</a>{% endif %}
<form method="post" action="/logout" style="margin:0"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn light" type="submit">Log out</button></form>
{% else %}<a href="/login">Log in</a><a class="btn" href="/register">Open a shop</a>{% endif %}</nav></div></header>
<main class="wrap">
{% with messages=get_flashed_messages(with_categories=true) %}{% for category,message in messages %}<div class="flash {{category}}">{{message}}</div>{% endfor %}{% endwith %}
{% block content %}{% endblock %}</main><footer>🇰🇪 Biashara Buddy · Shop local. Support local. Grow local.</footer></body></html>

==============================================================================
FILE: templates/checkout.html
==============================================================================
{% extends "base.html" %}{% block content %}<h1>Place your order</h1><div class="card cardbody" style="max-width:650px"><h2>{{product.name}}</h2><p>{{product.shop_name}}</p><h2>{{money(product.price)}}</h2><p class="muted">Available stock: {{product.stock}}</p><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Your name</label><input name="customer_name" required maxlength="80"><label>Kenyan phone number</label><input name="customer_phone" required placeholder="0712345678"><label>Delivery / collection location</label><input name="delivery_location"><label>Quantity</label><input type="number" name="quantity" min="1" max="100" value="1" required><label>Payment method</label><select name="payment_method"><option>Pay on collection</option><option>M-Pesa (seller will confirm)</option></select><label style="display:flex;gap:8px;align-items:center;font-weight:500"><input style="width:auto;margin:0" type="checkbox" name="sms_opt_in" value="yes"> I agree to receive order-related SMS updates for this purchase.</label><p class="muted">M-Pesa payment is not automatically collected in this edition. Only pay after confirming the seller's official payment details.</p><button class="btn block">Confirm order</button></form></div>{% endblock %}

==============================================================================
FILE: templates/confirmation.html
==============================================================================
{% extends "base.html" %}{% block content %}<section class="hero"><h1>Order received ✓</h1><p>Your order reference is #{{order.id}}. The seller will contact you to confirm availability and delivery.</p></section><div class="card cardbody"><h2>{{order.shop_name}}</h2><p>Order total: <b>{{money(order.total)}}</b></p><p>Status: {{order.status}}</p><p>Payment: {{order.payment_method}} · {{order.payment_status}}</p><p>M-Pesa Till / Paybill provided by seller: <b>{{order.mpesa_till or 'Contact seller'}}</b></p><p>Do not share your M-Pesa PIN or pay an unverified number.</p><a class="btn" href="/">Back to marketplace</a></div>{% endblock %}

==============================================================================
FILE: templates/error.html
==============================================================================
{% extends "base.html" %}{% block content %}<section class="hero"><h1>{{code}}</h1><p>{{message}}</p><a class="btn light" href="/">Return home</a></section>{% endblock %}

==============================================================================
FILE: templates/guide.html
==============================================================================
{% extends "base.html" %}{% block title %}Navigation guide | Biashara Buddy{% endblock %}{% block content %}
<section class="hero"><h1>Find your way around</h1><p>A quick guide for shoppers, sellers and platform administrators. Choose what you want to do and jump straight to the right place.</p></section>
<div class="grid">
<article class="card cardbody"><div style="font-size:30px">🛍️</div><h2>I'm shopping</h2><p>Search shops, filter by category, open a storefront, compare product details and submit an order.</p><a class="btn block" href="/">Browse marketplace</a></article>
<article class="card cardbody"><div style="font-size:30px">🏪</div><h2>I want to sell</h2><p>Create an account, set up your storefront, add products, maintain stock and share your shop link.</p><a class="btn block" href="/register">Create seller account</a></article>
<article class="card cardbody"><div style="font-size:30px">📦</div><h2>Manage my shop</h2><p>Review views, products and orders. Update order status as you prepare and fulfil orders.</p><a class="btn block" href="/seller">Open seller dashboard</a></article>
<article class="card cardbody"><div style="font-size:30px">🧠</div><h2>Grow my business</h2><p>Get help with business ideas, pricing, marketing, cashbooks, customer care and a 30-day plan.</p><a class="btn block" href="/assistant">Ask the AI business coach</a></article>
<article class="card cardbody"><div style="font-size:30px">💡</div><h2>Explore business ideas</h2><p>Browse starter ideas and low-cost validation experiments across several sectors.</p><a class="btn block" href="/ideas">Explore ideas</a></article>
<article class="card cardbody"><div style="font-size:30px">🛡️</div><h2>Payment safety</h2><p>Never share your M-Pesa PIN or one-time code. Confirm payment using trusted transaction records, not screenshots.</p><a class="btn block" href="/assistant">Ask a business question</a></article>
</div>
<section class="card cardbody" style="margin-top:20px"><h2>Need directions to a shop?</h2><p>Open a shop page and choose <b>Get directions</b>. It opens a map search using the location entered by the seller. Check the address with the seller before travelling.</p><a href="/">Find a shop</a></section>
{% endblock %}

==============================================================================
FILE: templates/home.html
==============================================================================
{% extends "base.html" %}{% block title %}Biashara Buddy | Kenyan Marketplace{% endblock %}{% block content %}
<section class="hero"><h1>Shop local. Grow local.</h1><p>Discover Kenyan shops, compare products and contact sellers directly. Sellers can create a storefront and manage real orders.</p>
<form method="get" class="row"><input name="q" value="{{q}}" placeholder="Search shops, products or locations"><select name="category"><option>All</option>{% for c in categories %}<option {% if selected_category==c %}selected{% endif %}>{{c}}</option>{% endfor %}</select><button class="btn dark" style="align-self:start;margin-top:6px">Search</button></form></section>
<div class="actions"><h2 style="margin-right:auto">Discover shops</h2><span class="muted">{{shops|length}} results</span></div>
<div class="grid">{% for shop in shops %}<article class="card">{% if shop.image %}<img src="{{shop.image}}" alt="{{shop.name}}">{% else %}<div style="height:180px;background:#eaf8ef;display:grid;place-items:center;font-size:55px">🏪</div>{% endif %}<div class="cardbody"><span class="pill">{{shop.category}}</span>{% if shop.is_demo %}<span class="pill" style="background:#fff4d6;color:#7a5100">Demo shop</span>{% endif %}<h3>{{shop.name}}</h3><p class="muted">{{shop.description or 'Discover products and services from this local business.'}}</p><p>📍 {{shop.location}}</p><p class="muted">{{shop.product_count}} products · {{shop.views}} views</p><a class="btn block" href="{{url_for('shop_detail',shop_id=shop.id)}}">Visit shop →</a></div></article>{% else %}<p>No shops found. Try another search or <a href="/register">open the first shop</a>.</p>{% endfor %}</div>{% endblock %}

==============================================================================
FILE: templates/ideas.html
==============================================================================
{% extends "base.html" %}{% block title %}Business ideas | Biashara Buddy{% endblock %}{% block content %}<section class="hero"><h1>Business idea library</h1><p>Explore practical starting points. Validate demand, calculate all costs and test small before scaling. These are ideas, not promises of income.</p><a class="btn light" href="/assistant">Ask the AI coach to build a plan</a></section><div class="grid">{% for idea in ideas %}<article class="card cardbody"><span class="pill">{{idea.category}}</span><h2>{{idea.name}}</h2><p>{{idea.test}}</p><a href="/assistant">Build a plan →</a></article>{% endfor %}</div>{% endblock %}

==============================================================================
FILE: templates/inventory.html
==============================================================================
{% extends "base.html" %}{% block content %}<div class="actions"><h1 style="margin-right:auto">Advanced inventory</h1><a class="btn light" href="{{url_for('seller_dashboard')}}">Dashboard</a></div><p class="muted">Track SKUs, stock costs, reorder thresholds and every manual or sales-related stock movement.</p><div class="tablewrap"><table><tr><th>Product / SKU</th><th>On hand</th><th>Reorder at</th><th>Unit cost</th><th>Retail price</th><th>Stock value</th><th>Status</th></tr>{% for p in products %}<tr><td>{{p.name}}<br><small>{{p.sku or 'No SKU'}}</small></td><td>{{p.stock}}</td><td>{{p.reorder_level}}</td><td>{{money(p.cost_price)}}</td><td>{{money(p.price)}}</td><td>{{money(p.stock*p.cost_price)}}</td><td>{% if p.stock<=p.reorder_level %}<span class="pill" style="background:#fff0ef;color:#9b1c13">Reorder</span>{% else %}<span class="pill">In stock</span>{% endif %}</td></tr>{% endfor %}</table></div><h2>Adjust stock</h2><form class="form" method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Product</label><select name="product_id" required>{% for p in products %}<option value="{{p.id}}">{{p.name}} (currently {{p.stock}})</option>{% endfor %}</select><div class="row"><div><label>Quantity change (+ receive / − remove)</label><input type="number" name="quantity_change" required placeholder="e.g. 12 or -2"></div><div><label>Reason</label><select name="reason"><option>Stock received</option><option>Damaged / expired</option><option>Stock count correction</option><option>Supplier return</option><option>Other adjustment</option></select></div></div><label>Note / supplier reference</label><input name="note" maxlength="200"><button class="btn">Save adjustment</button></form><h2>Recent stock movements</h2><div class="tablewrap"><table><tr><th>Date</th><th>Product</th><th>Change</th><th>Reason</th><th>Note</th></tr>{% for m in movements %}<tr><td>{{m.created_at[:16]}}</td><td>{{m.product_name}}</td><td>{{'+' if m.quantity_change>0 else ''}}{{m.quantity_change}}</td><td>{{m.reason}}</td><td>{{m.note}}</td></tr>{% else %}<tr><td colspan="5">No movements recorded.</td></tr>{% endfor %}</table></div>{% endblock %}

==============================================================================
FILE: templates/loyalty.html
==============================================================================
{% extends "base.html" %}{% block content %}<div class="actions"><h1 style="margin-right:auto">Customer loyalty</h1><a class="btn light" href="{{url_for('seller_dashboard')}}">Dashboard</a></div><div class="stat">Outstanding loyalty points<b>{{total_points}}</b><small class="muted">Points are earned at 1 point per KSh 100 on completed orders. Points are recorded once per order.</small></div><h2>Customers</h2><div class="tablewrap"><table><tr><th>Customer</th><th>Phone</th><th>Points</th><th>SMS updates opt-in</th></tr>{% for c in customers %}<tr><td>{{c.name}}</td><td>{{c.phone}}</td><td>{{c.points}}</td><td>{{'Yes' if c.sms_opt_in else 'No'}}</td></tr>{% else %}<tr><td colspan="4">Customer loyalty profiles appear after orders.</td></tr>{% endfor %}</table></div><p class="muted">Publish clear redemption terms before offering rewards. This starter records points but does not yet process reward redemptions.</p>{% endblock %}

==============================================================================
FILE: templates/notifications.html
==============================================================================
{% extends "base.html" %}{% block content %}<div class="actions"><h1 style="margin-right:auto">SMS notification log</h1><a class="btn light" href="{{url_for('seller_dashboard')}}">Dashboard</a></div><p class="muted">Transactional order and status messages only. A Sent result means the provider accepted the request; it does not guarantee delivery to the handset.</p><div class="tablewrap"><table><tr><th>Date</th><th>Recipient</th><th>Category</th><th>Message</th><th>Provider status</th></tr>{% for n in logs %}<tr><td>{{n.created_at[:16]}}</td><td>{{n.recipient}}</td><td>{{n.category}}</td><td>{{n.message}}</td><td>{{n.status}}</td></tr>{% else %}<tr><td colspan="5">No SMS attempts recorded. Configure Africa's Talking to enable SMS.</td></tr>{% endfor %}</table></div>{% endblock %}

==============================================================================
FILE: templates/product.html
==============================================================================
{% extends "base.html" %}{% block content %}<div class="card" style="max-width:760px;margin:auto">{% if product.image %}<img src="{{product.image}}" alt="{{product.name}}" style="width:100%;max-height:360px;object-fit:cover">{% endif %}<div class="cardbody"><p class="muted"><a href="{{url_for('shop_detail',shop_id=product.shop_id)}}">{{product.shop_name}}</a></p><h1>{{product.name}}</h1><p>{{product.description}}</p><h2>{{money(product.price)}}</h2><p class="muted">Available stock: {{product.stock}}</p>{% if product.stock>0 %}<a class="btn" href="{{url_for('checkout',product_id=product.id)}}">Order now</a>{% else %}<span class="pill">Out of stock</span>{% endif %}</div></div>{% endblock %}

==============================================================================
FILE: templates/product_form.html
==============================================================================
{% extends "base.html" %}{% block content %}<h1>{{'Edit product' if product else 'Add a product'}}</h1><form class="form" method="post" enctype="multipart/form-data"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Product name</label><input name="name" required value="{{product.name if product else ''}}"><label>Description</label><textarea name="description">{{product.description if product else ''}}</textarea><div class="row"><div><label>Selling price (KSh)</label><input type="number" min="0" name="price" required value="{{product.price if product else 0}}"></div><div><label>Unit cost (KSh)</label><input type="number" min="0" name="cost_price" value="{{product.cost_price if product else 0}}"></div></div><div class="row"><div><label>Stock quantity</label><input type="number" min="0" name="stock" required value="{{product.stock if product else 0}}"></div><div><label>Reorder alert level</label><input type="number" min="0" name="reorder_level" value="{{product.reorder_level if product else 5}}"></div></div><label>SKU / item code</label><input name="sku" maxlength="50" value="{{product.sku if product else ''}}" placeholder="e.g. TSH-BLK-M"><label>Product photo</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp">{% if product and product.image %}<img src="{{product.image}}" style="max-width:160px">{% endif %}<button class="btn block">Save product</button></form>{% endblock %}

==============================================================================
FILE: templates/seller.html
==============================================================================
{% extends "base.html" %}{% block content %}<div class="actions"><h1 style="margin-right:auto">Seller dashboard</h1><a class="btn light" href="{{url_for('edit_shop')}}">Edit shop</a><a class="btn" href="{{url_for('product_form')}}">Add product</a><a class="btn light" href="{{url_for('inventory_dashboard')}}">Inventory</a><a class="btn light" href="{{url_for('loyalty_dashboard')}}">Loyalty</a><a class="btn light" href="{{url_for('seller_subscription')}}">Subscriptions</a></div><h2>{{shop.name}}</h2><div class="grid" style="margin:18px 0"><div class="stat">Shop views<b>{{shop.views}}</b></div><div class="stat">Orders<b>{{order_count}}</b></div><div class="stat">Recorded sales<b>{{money(total_revenue)}}</b></div><div class="stat">Rating<b>{{rating[0] if rating[0] else '—'}} / 5</b></div></div><h2>Products</h2><div class="tablewrap"><table><tr><th>Product</th><th>Price</th><th>Stock</th><th>Alert</th><th>Action</th></tr>{% for p in products %}<tr><td>{{p.name}}</td><td>{{money(p.price)}}</td><td>{{p.stock}}</td><td>{% if p.stock<=p.reorder_level %}<span class="pill" style="background:#fff0ef;color:#9b1c13">Low stock</span>{% else %}OK{% endif %}</td><td><a href="{{url_for('product_form',product_id=p.id)}}">Edit</a> · <form style="display:inline" method="post" action="{{url_for('delete_product',product_id=p.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><button class="btn red" onclick="return confirm('Remove this product?')">Remove</button></form></td></tr>{% else %}<tr><td colspan="5">No products listed yet.</td></tr>{% endfor %}</table></div><h2 id="orders">Recent orders</h2><div class="tablewrap"><table><tr><th>Order</th><th>Customer</th><th>Total</th><th>Payment</th><th>Status</th><th>Update</th></tr>{% for o in orders %}<tr><td>#{{o.id}}<br><small>{{o.created_at[:10]}}</small></td><td>{{o.customer_name}}<br>{{o.customer_phone}}</td><td>{{money(o.total)}}</td><td>{{o.payment_method}}<br>{{o.payment_status}}</td><td>{{o.status}}</td><td><form method="post" action="{{url_for('update_order',order_id=o.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><select name="status">{% for st in ['Pending','Confirmed','Preparing','Ready','Completed','Cancelled'] %}<option {% if o.status==st %}selected{% endif %}>{{st}}</option>{% endfor %}</select><button class="btn">Save</button></form></td></tr>{% else %}<tr><td colspan="6">No orders yet. Share your shop link with customers.</td></tr>{% endfor %}</table></div><p class="muted">Order records are created at checkout. Revenue excludes cancelled orders; it does not prove that payment was received.</p>{% endblock %}

==============================================================================
FILE: templates/shop.html
==============================================================================
{% extends "base.html" %}{% block content %}<section class="hero"><span class="pill">{{shop.category}}</span>{% if shop.is_demo %}<span class="pill" style="background:#fff4d6;color:#7a5100">Demo listing</span>{% endif %}<h1>{{shop.name}}</h1><p>{{shop.description}}</p><p>📍 {{shop.location}} · {{shop.views}} views · {% if rating[0] %}⭐ {{rating[0]}} / 5 ({{rating[1]}} reviews){% else %}No ratings yet{% endif %}</p><a class="btn light" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query={{shop.location|urlencode}}">Get directions</a></section><h2>Products</h2><div class="grid">{% for p in products %}<article class="card">{% if p.image %}<img src="{{p.image}}" alt="{{p.name}}">{% endif %}<div class="cardbody"><h3>{{p.name}}</h3><p>{{p.description}}</p><h3>{{money(p.price)}}</h3><p class="muted">Stock: {{p.stock}}</p><a class="btn block" href="{{url_for('checkout',product_id=p.id)}}">Order now</a></div></article>{% else %}<p>This shop has not listed products yet.</p>{% endfor %}</div><section id="reviews"><h2>Customer reviews</h2>{% for r in reviews %}<div class="card cardbody" style="margin:10px 0"><b>{{r.customer_name}}</b> · {{'⭐' * r.stars}}<p>{{r.comment}}</p></div>{% else %}<p class="muted">No reviews yet.</p>{% endfor %}<form class="form" method="post" action="{{url_for('add_review',shop_id=shop.id)}}"><input type="hidden" name="_csrf" value="{{csrf()}}"><h3>Leave a review</h3><label>Your name</label><input name="customer_name" required maxlength="80"><label>Rating</label><select name="stars">{% for n in range(5,0,-1) %}<option value="{{n}}">{{n}} star{{'s' if n>1 else ''}}</option>{% endfor %}</select><label>Comment</label><textarea name="comment" required maxlength="1000"></textarea><button class="btn">Post review</button></form></section>{% endblock %}

==============================================================================
FILE: templates/shop_form.html
==============================================================================
{% extends "base.html" %}{% block content %}<h1>{{'Edit your shop' if shop else 'Set up your shop'}}</h1><form class="form" method="post" enctype="multipart/form-data"><input type="hidden" name="_csrf" value="{{csrf()}}"><label>Business name</label><input name="name" required value="{{shop.name if shop else ''}}"><label>Category</label><select name="category">{% for c in categories %}<option {% if shop and shop.category==c %}selected{% endif %}>{{c}}</option>{% endfor %}</select><label>Business location</label><input name="location" required value="{{shop.location if shop else ''}}"><label>WhatsApp number</label><input name="whatsapp" required placeholder="0712345678" value="{{shop.whatsapp if shop else ''}}"><label>M-Pesa Till / Paybill (display only)</label><input name="mpesa_till" value="{{shop.mpesa_till if shop else ''}}"><label>Description</label><textarea name="description">{{shop.description if shop else ''}}</textarea><label>Shop image</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp">{% if shop and shop.image %}<img src="{{shop.image}}" style="max-width:160px">{% endif %}<button class="btn block">Save shop</button></form>{% endblock %}

==============================================================================
FILE: templates/subscription.html
==============================================================================
{% extends "base.html" %}{% block content %}<div class="actions"><h1 style="margin-right:auto">Seller subscriptions</h1><a class="btn light" href="{{url_for('seller_dashboard')}}">Dashboard</a></div><p class="muted">Choose a plan for your shop. Paid plans are requests until an administrator verifies payment independently.</p><div class="grid">{% for name,plan in plans.items() %}<div class="card cardbody"><span class="pill">{{name}}</span><h2>{{money(plan.amount)}}{% if plan.amount %}<small class="muted"> / month</small>{% else %}<small class="muted"> / free</small>{% endif %}</h2><p>{{plan.features}}</p><form method="post"><input type="hidden" name="_csrf" value="{{csrf()}}"><input type="hidden" name="plan" value="{{name}}"><button class="btn block">Choose {{name}}</button></form></div>{% endfor %}</div><h2>Latest subscription</h2>{% if current %}<p><b>{{current.plan}}</b> · {{current.status}} · {{money(current.amount)}} · {{current.created_at[:10]}}</p>{% else %}<p>No plan selected yet.</p>{% endif %}<h2>Subscription history</h2><div class="tablewrap"><table><tr><th>Plan</th><th>Amount</th><th>Status</th><th>Reference</th><th>Requested</th></tr>{% for s in history %}<tr><td>{{s.plan}}</td><td>{{money(s.amount)}}</td><td>{{s.status}}</td><td>{{s.payment_reference or '—'}}</td><td>{{s.created_at[:10]}}</td></tr>{% else %}<tr><td colspan="5">No subscription history.</td></tr>{% endfor %}</table></div><p class="muted">Prices are configurable starter examples, not a live billing integration. No money is collected by this page.</p>{% endblock %}
