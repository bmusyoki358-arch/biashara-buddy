import os
import base64
from flask import Flask, request, redirect, url_for, session, flash, Markup
from urllib.parse import quote_plus
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'change_this_to_random_secret')

# --- Data store ---
DEFAULT_IMG = "https://images.unsplash.com/photo-1441986300917-64674bd600d8?w=800"
IMGS = {
    "Beauty": "https://images.unsplash.com/photo-1560066984-138dadb4c035?w=800",
    "Food": "https://images.unsplash.com/photo-1540420773420-3366772f4999?w=800",
    "Fashion": "https://images.unsplash.com/photo-1445205170230-053b83016050?w=800",
    "Services": "https://images.unsplash.com/photo-1581292777908-2c1e5b4b2e2a?w=800"
}

shops = [
    {
        "id": 1, "name": "Neema Salon", "cat": "Beauty", "owner": "Neema", "whatsapp": "254712345678",
        "till": "123456", "pin_hash": generate_password_hash("1234"), "location": "Ruiru Town, Opposite Equity Bank",
        "desc": "Braiding, nails & makeup in Ruiru Town", "emoji": "💇🏾‍♀️",
        "img": IMGS["Beauty"], "views": 24,
        "products": [
            {"name": "Braiding", "price": 500, "img": "https://images.unsplash.com/photo-1620331311520-246422fd82f9?w=800"},
            {"name": "Manicure", "price": 300, "img": "https://images.unsplash.com/photo-1604654894610-df63bc536371?w=800"},
            {"name": "Makeup", "price": 800, "img": "https://images.unsplash.com/photo-1487412947147-5cebf100ffc2?w=800"},
        ]
    },
    {
        "id": 2, "name": "Mama Mboga Fresh", "cat": "Food", "owner": "Mama Njeri", "whatsapp": "254722111222",
        "till": "234567", "pin_hash": generate_password_hash("1234"), "location": "Ruiru Market, Stall 12",
        "desc": "Fresh vegetables daily, Ruiru Market", "emoji": "🥬",
        "img": IMGS["Food"], "views": 41,
        "products": [
            {"name": "Sukuma Wiki", "price": 50, "img": IMGS["Food"]},
            {"name": "Tomatoes 1kg", "price": 120, "img": "https://images.unsplash.com/photo-1592924357228-91a4daadcfea?w=800"},
            {"name": "Onions 1kg", "price": 100, "img": "https://images.unsplash.com/photo-1587049352846-4a222e784d38?w=800"},
        ]
    },
    {
        "id": 3, "name": "Kipchoge Shoes", "cat": "Fashion", "owner": "Kipchoge", "whatsapp": "254733333444",
        "till": "345678", "pin_hash": generate_password_hash("1234"), "location": "Kamakwa Market, Ruiru",
        "desc": "Quality shoes, Kamakwa Market", "emoji": "👟",
        "img": IMGS["Fashion"], "views": 18,
        "products": [
            {"name": "Sneakers", "price": 1500, "img": IMGS["Fashion"]},
            {"name": "Official Shoes", "price": 2000, "img": "https://images.unsplash.com/photo-1614252235316-8c857d38b5f4?w=800"},
            {"name": "Sandals", "price": 700, "img": "https://images.unsplash.com/photo-1603487742131-4160ec999306?w=800"},
        ]
    },
]

sales = []
reviews = []
app_settings = {"language": "English", "theme": "Light", "notifications": "On"}

# --- Helpers ---
def get_img(field, fallback):
    f = request.files.get(field)
    if f and f.filename != "":
        try:
            data = f.read()
            if data:
                b64 = base64.b64encode(data).decode('utf-8')
                mime = 'image/png' if f.filename.lower().endswith('.png') else 'image/jpeg'
                return f"data:{mime};base64,{b64}"
        except Exception:
            pass
    link = request.form.get('img', '').strip()
    return link if link else fallback


def find_shop_by_id(shop_id):
    return next((s for s in shops if s["id"] == shop_id), None)


def avg_stars(sid):
    rs = [r for r in reviews if r['shop_id'] == sid]
    if not rs:
        return "⭐ New - No ratings yet"
    avg = sum(r['stars'] for r in rs) / len(rs)
    return f"⭐ {avg:.1f} ({len(rs)} reviews)"


def maps_link(loc):
    return "https://www.google.com/maps/search/?api=1&query=" + loc.replace(' ', '+').replace(',', '%2C')


def slugify(name):
    return ''.join(c for c in name.lower() if c.isalnum() or c == ' ').replace(' ', '-')


def is_logged_in(shop_id):
    return session.get
