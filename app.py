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

from jinja2 import DictLoader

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

# Embedded HTML templates: this app works without a separate templates/ folder.
EMBEDDED_TEMPLATES = {'home.html': '{% extends "base.html" %}{% block title %}Discover local shops | Biashara Buddy{% endblock %}\n{% block content %}\n<section class="hero"><span class="tag" style="background:#dff4e9;color:#0d6b50">KENYAN SMALL BUSINESSES</span><h1>Discover great local businesses. Grow together.</h1><p>Find products and services from neighbourhood businesses, or bring your own shop online with Biashara Buddy.</p><a class="btn" href="{{ url_for(\'register\') }}">Create your shop</a></section>\n<section class="section"><form class="searchbar" method="get" action="{{ url_for(\'home\') }}"><input name="q" value="{{ q }}" placeholder="Search shops, products or locations..." aria-label="Search"><button class="btn" type="submit">Search shops</button></form>\n<div class="chips"><a class="chip {% if selected_category == \'All\' %}active{% endif %}" href="{{ url_for(\'home\') }}">All shops</a>{% for c in categories %}<a class="chip {% if selected_category == c %}active{% endif %}" href="{{ url_for(\'home\',category=c,q=q) }}">{{ c }}</a>{% endfor %}</div></section>\n<section class="section"><div class="sectionhead"><div><h2>Explore local shops</h2><div class="muted">{{ shops|length }} shop(s) to discover</div></div></div>\n{% if shops %}<div class="grid">{% for shop in shops %}<article class="card shopcard"><div class="shopvisual">{% if shop.image %}<img src="{{ shop.image }}" alt="{{ shop.name }}">{% else %}🏪{% endif %}</div><div class="shopbody"><span class="tag">{{ shop.category }}</span><h3 style="margin-top:10px"><a href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">{{ shop.name }}</a></h3><p class="smallmuted">{{ shop.location }}</p><p>{{ shop.description|truncate(115) }}</p><div class="row"><span class="smallmuted">{{ shop.product_count }} listings</span><a class="btn small" href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">View shop</a></div>{% if shop.is_demo %}<p class="smallmuted">Demo storefront</p>{% endif %}</div></article>{% endfor %}</div>{% else %}<div class="empty"><h3>No shops found yet</h3><p>Try another search or category, or create the first shop.</p><a class="btn" href="{{ url_for(\'register\') }}">Create a shop</a></div>{% endif %}</section>\n{% endblock %}', 'checkout.html': '{% extends "base.html" %}{% block title %}Place order | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Place your order</h1><p>Complete the details and the seller will contact you to confirm.</p></div><div class="two"><div class="panel"><h2>{{ product.name }}</h2><p>{{ product.shop_name }}</p><div class="price">{{ money(product.price) }}</div><p class="muted">{{ product.stock }} in stock</p><p>{{ product.description }}</p></div><div class="panel"><form method="post"><div class="field"><label>Your name</label><input name="customer_name" required maxlength="80"></div><div class="field"><label>Kenyan mobile number</label><input name="customer_phone" required placeholder="0712345678"></div><div class="field"><label>Delivery / collection location</label><input name="delivery_location" placeholder="Your area or collection point"></div><div class="field"><label>Quantity</label><input type="number" name="quantity" value="1" min="1" max="100" required></div><div class="field"><label>Payment method</label><select name="payment_method"><option>Pay on collection</option><option>M-Pesa (confirm with seller)</option><option>Cash on delivery</option></select></div><label style="display:flex;gap:9px;align-items:flex-start;font-weight:500"><input style="width:auto;margin-top:5px" type="checkbox" name="sms_opt_in" value="yes"> I agree to receive SMS updates about this order.</label><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" style="margin-top:18px;width:100%" type="submit">Submit order</button></form></div></div>{% endblock %}', 'base.html': '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <meta name="theme-color" content="#0d6b50">\n  <title>{% block title %}Biashara Buddy{% endblock %}</title>\n  <meta name="description" content="Discover local Kenyan businesses and grow your shop with Biashara Buddy.">\n  <link rel="preconnect" href="https://fonts.googleapis.com">\n  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@600;700;800&display=swap" rel="stylesheet">\n  <style>\n    :root{--green:#0d6b50;--green2:#138765;--mint:#eaf7f1;--ink:#14251f;--muted:#687871;--line:#e3ece7;--paper:#f7faf8;--white:#fff;--orange:#f0a33a;--shadow:0 16px 45px rgba(20,55,42,.08)}\n    *{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"DM Sans",sans-serif;line-height:1.55}a{color:var(--green);text-decoration:none}a:hover{color:#084d3b}img{max-width:100%}.wrap{width:min(1160px,calc(100% - 36px));margin:auto}\n    .nav{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:10}.navin{min-height:72px;display:flex;align-items:center;justify-content:space-between;gap:18px}.brand{font:800 1.25rem Manrope,sans-serif;color:var(--green);letter-spacing:-.6px}.brand span{color:var(--orange)}.links{display:flex;align-items:center;gap:18px;flex-wrap:wrap}.links a{font-size:.93rem;font-weight:700;color:#3c5047}.links form{display:inline}\n    .btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:11px 17px;border-radius:12px;border:1px solid transparent;background:var(--green);color:white;font:700 .94rem "DM Sans";cursor:pointer}.btn:hover{background:#09563f;color:#fff}.btn.alt{background:var(--mint);color:var(--green);border-color:#d8eee3}.btn.line{background:#fff;color:var(--green);border-color:var(--line)}.btn.small{padding:8px 12px;font-size:.85rem}.btn.warn{background:#a43d32}\n    main{min-height:68vh;padding:30px 0 60px}.hero{background:linear-gradient(125deg,#0c654b,#168966);color:white;border-radius:26px;padding:54px;position:relative;overflow:hidden;box-shadow:var(--shadow)}.hero:after{content:"";position:absolute;width:340px;height:340px;border:1px solid rgba(255,255,255,.18);border-radius:50%;right:-90px;top:-140px;box-shadow:0 0 0 35px rgba(255,255,255,.04),0 0 0 75px rgba(255,255,255,.03)}.hero h1{font:800 clamp(2rem,5vw,3.6rem)/1.08 Manrope;margin:0 0 15px;max-width:680px;letter-spacing:-1.8px}.hero p{max-width:590px;color:#e2f4ec;font-size:1.08rem;margin:0 0 24px}.hero .btn{background:#fff;color:var(--green)}\n    .section{margin-top:34px}.sectionhead{display:flex;align-items:end;justify-content:space-between;gap:16px;margin-bottom:18px}.sectionhead h2,.pagehead h1{font:800 1.7rem Manrope;margin:0;letter-spacing:-.7px}.muted{color:var(--muted)}.smallmuted{font-size:.86rem;color:var(--muted)}\n    .searchbar{display:flex;gap:10px;max-width:760px;background:#fff;padding:9px;border-radius:16px;box-shadow:var(--shadow)}input,select,textarea{width:100%;padding:12px 13px;border:1px solid #dce7e1;border-radius:10px;background:white;color:var(--ink);font:inherit;outline:none}input:focus,select:focus,textarea:focus{border-color:var(--green2);box-shadow:0 0 0 3px rgba(19,135,101,.1)}label{display:block;font-weight:700;font-size:.9rem;margin:0 0 7px}.field{margin-bottom:16px}textarea{min-height:110px;resize:vertical}\n    .chips{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}.chip{padding:8px 13px;border:1px solid var(--line);border-radius:999px;background:#fff;color:#52655d;font-weight:700;font-size:.86rem}.chip.active{background:var(--mint);border-color:#cce8da;color:var(--green)}\n    .grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 5px 20px rgba(20,55,42,.035)}.shopcard{padding:0;overflow:hidden}.shopvisual{height:145px;background:linear-gradient(135deg,#dff3e8,#f4f9f6);display:flex;align-items:center;justify-content:center;font-size:2.5rem}.shopvisual img{width:100%;height:100%;object-fit:cover}.shopbody{padding:18px}.shopbody h3,.card h3{margin:0 0 7px;font:800 1.1rem Manrope}.tag{display:inline-block;padding:5px 9px;border-radius:7px;background:var(--mint);color:var(--green);font-size:.78rem;font-weight:800}.price{font:800 1.1rem Manrope;color:var(--green)}.row{display:flex;align-items:center;justify-content:space-between;gap:12px}.stack{display:grid;gap:14px}.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}\n    .pagehead{margin:4px 0 24px}.pagehead p{color:var(--muted);margin:7px 0 0}.panel{background:#fff;border:1px solid var(--line);border-radius:18px;padding:24px;box-shadow:var(--shadow)}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}.stat{background:#fff;border:1px solid var(--line);border-radius:15px;padding:18px}.stat strong{display:block;font:800 1.55rem Manrope;color:var(--green)}.stat span{font-size:.85rem;color:var(--muted)}\n    table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden}th,td{text-align:left;padding:12px;border-bottom:1px solid var(--line);vertical-align:top;font-size:.9rem}th{background:#f1f7f3;color:#52655d;font-size:.8rem;text-transform:uppercase;letter-spacing:.04em}tr:last-child td{border-bottom:0}.tablewrap{overflow:auto;border:1px solid var(--line);border-radius:14px}\n    .flash{padding:12px 15px;border-radius:11px;margin:0 0 12px;background:#edf7f1;border:1px solid #d5ecdf;color:#176344}.flash.danger{background:#fff1ef;border-color:#f4d6d1;color:#923b32}.flash.warning{background:#fff8e9;border-color:#f4e4bc;color:#815b16}\n    .footer{background:#102b22;color:#dcebe3;padding:30px 0}.footer a{color:#bde8d2}.empty{padding:34px;text-align:center;background:#fff;border:1px dashed #cbdcd2;border-radius:16px;color:var(--muted)}.badge{font-size:.78rem;padding:4px 8px;border-radius:7px;background:#f0f4f1;color:#52655d;font-weight:700}.productimg{width:100%;height:240px;object-fit:cover;border-radius:14px;background:var(--mint)}\n    @media(max-width:850px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.stats{grid-template-columns:repeat(2,1fr)}.hero{padding:38px 28px}.links{gap:10px}}\n    @media(max-width:600px){.wrap{width:min(100% - 24px,1160px)}.navin{padding:12px 0;align-items:flex-start;flex-direction:column}.links{width:100%;gap:12px}.hero{padding:32px 22px;border-radius:20px}.grid,.two{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}.sectionhead{align-items:flex-start;flex-direction:column}.searchbar{flex-direction:column}.searchbar .btn{width:100%}.panel{padding:18px}}\n  </style>\n  {% block head %}{% endblock %}\n</head>\n<body>\n<header class="nav"><div class="wrap navin">\n  <a class="brand" href="{{ url_for(\'home\') }}">Biashara<span>Buddy</span></a>\n  <nav class="links">\n    <a href="{{ url_for(\'home\') }}">Explore</a><a href="{{ url_for(\'ideas\') }}">Business ideas</a><a href="{{ url_for(\'navigation_guide\') }}">Guide</a><a href="{{ url_for(\'business_assistant\') }}">Business coach</a>\n    {% if current_user %}\n      <a href="{{ url_for(\'seller_dashboard\') }}">My dashboard</a>\n      {% if current_user.role == \'admin\' %}<a href="{{ url_for(\'admin_dashboard\') }}">Admin</a>{% endif %}\n      <form method="post" action="{{ url_for(\'logout\') }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn line small" type="submit">Log out</button></form>\n    {% else %}<a href="{{ url_for(\'login\') }}">Log in</a><a class="btn small" href="{{ url_for(\'register\') }}">Open a shop</a>{% endif %}\n  </nav>\n</div></header>\n<main><div class="wrap">\n  {% with messages = get_flashed_messages(with_categories=true) %}{% if messages %}<div style="margin-bottom:18px">{% for category,message in messages %}<div class="flash {{ category }}">{{ message }}</div>{% endfor %}</div>{% endif %}{% endwith %}\n  {% block content %}{% endblock %}\n</div></main>\n<footer class="footer"><div class="wrap row"><div><strong>Biashara Buddy</strong><div class="smallmuted" style="color:#b5cfc2">A friendly home for local Kenyan businesses.</div></div><div class="smallmuted" style="color:#b5cfc2">Built for discovery, orders and better business records.</div></div></footer>\n{% block scripts %}{% endblock %}\n</body></html>', 'product_form.html': '{% extends "base.html" %}{% block title %}{{ \'Edit product\' if product else \'Add product\' }} | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>{{ \'Edit product\' if product else \'Add a product or service\' }}</h1><p>Keep your price, stock and description accurate.</p></div><div class="panel" style="max-width:760px"><form method="post" enctype="multipart/form-data"><div class="field"><label>Name</label><input name="name" required maxlength="120" value="{{ product.name if product else \'\' }}"></div><div class="field"><label>Description</label><textarea name="description">{{ product.description if product else \'\' }}</textarea></div><div class="two"><div class="field"><label>Selling price (KSh)</label><input type="number" name="price" min="0" required value="{{ product.price if product else 0 }}"></div><div class="field"><label>Current stock</label><input type="number" name="stock" min="0" required value="{{ product.stock if product else 0 }}"></div><div class="field"><label>Cost price (KSh)</label><input type="number" name="cost_price" min="0" value="{{ product.cost_price if product else 0 }}"></div><div class="field"><label>Reorder alert level</label><input type="number" name="reorder_level" min="0" value="{{ product.reorder_level if product else 5 }}"></div></div><div class="field"><label>SKU (optional)</label><input name="sku" maxlength="50" value="{{ product.sku if product else \'\' }}"></div><div class="field"><label>Product image</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp"></div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Save product</button><a class="btn line" href="{{ url_for(\'seller_dashboard\') }}">Cancel</a></form></div>{% endblock %}', 'admin.html': '{% extends "base.html" %}{% block title %}Admin dashboard | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Platform administration</h1><p>Overview of shops, users, products and orders.</p></div><div class="stats"><div class="stat"><strong>{{ stats.users }}</strong><span>Users</span></div><div class="stat"><strong>{{ stats.shops }}</strong><span>Shops</span></div><div class="stat"><strong>{{ stats.products }}</strong><span>Active products</span></div><div class="stat"><strong>{{ stats.orders }}</strong><span>Orders</span></div></div><div class="panel" style="margin-top:16px"><strong>Recorded order value:</strong> {{ money(stats.revenue) }} <span class="smallmuted">(not verified cash received)</span></div><section class="section"><h2>Shops</h2><div class="tablewrap"><table><thead><tr><th>Shop</th><th>Owner</th><th>Category</th><th>Location</th><th>Created</th></tr></thead><tbody>{% for s in shops %}<tr><td>{{ s.name }}</td><td>{{ s.owner_name }}</td><td>{{ s.category }}</td><td>{{ s.location }}</td><td>{{ s.created_at }}</td></tr>{% else %}<tr><td colspan="5">No shops yet.</td></tr>{% endfor %}</tbody></table></div></section><section class="section"><h2>Subscription requests</h2><div class="tablewrap"><table><thead><tr><th>Shop</th><th>Plan</th><th>Amount</th><th>Status</th><th>Activate after verification</th></tr></thead><tbody>{% for s in subscriptions %}<tr><td>{{ s.shop_name }}</td><td>{{ s.plan }}</td><td>{{ money(s.amount) }}</td><td>{{ s.status }}</td><td>{% if s.status != \'Active\' %}<form method="post" action="{{ url_for(\'activate_subscription\',subscription_id=s.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><input name="payment_reference" placeholder="Verified reference" required><button class="btn small" type="submit">Activate</button></form>{% else %}Active{% endif %}</td></tr>{% else %}<tr><td colspan="5">No subscriptions.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'confirmation.html': '{% extends "base.html" %}{% block title %}Order received | Biashara Buddy{% endblock %}{% block content %}<div class="panel" style="max-width:650px;margin:35px auto;text-align:center"><div style="font-size:3rem">✓</div><span class="tag">ORDER RECEIVED</span><h1 style="font:800 2rem Manrope">Thank you, {{ order.customer_name }}!</h1><p>Your order <strong>#{{ order.id }}</strong> has been received by {{ order.shop_name }}. The seller will contact you to confirm the details.</p><div class="price">{{ money(order.total) }}</div><p class="muted">Status: {{ order.status }} · Payment: {{ order.payment_status }}</p><a class="btn" href="{{ url_for(\'home\') }}">Continue exploring</a></div>{% endblock %}', 'assistant.html': '{% extends "base.html" %}{% block title %}Business coach | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><span class="tag">BIASHARA BUDDY COACH</span><h1>Practical help for your business</h1><p>Ask about business ideas, pricing, marketing, stock management and customer care.</p></div><div class="panel" style="max-width:820px;margin:auto"><div id="chat" class="stack" aria-live="polite" style="min-height:240px;max-height:480px;overflow:auto;margin-bottom:18px"><div class="card"><strong>Biashara Buddy Coach</strong><p>Hello! What business challenge would you like help with today?</p></div></div><form id="askform"><div class="field"><label for="message">Your question</label><textarea id="message" maxlength="1800" required placeholder="For example: How can I price my products?"></textarea></div><button class="btn" id="send" type="submit">Send question</button><span class="smallmuted" style="margin-left:10px">{{ \'AI assistance is configured.\' if ai_enabled else \'Local business knowledge mode is available.\' }}</span></form></div>{% endblock %}\n{% block scripts %}<script>\nconst form=document.getElementById(\'askform\'), chat=document.getElementById(\'chat\'), box=document.getElementById(\'message\'), btn=document.getElementById(\'send\');let history=[];\nfunction bubble(who,text){const d=document.createElement(\'div\');d.className=\'card\';const b=document.createElement(\'strong\');b.textContent=who;const p=document.createElement(\'p\');p.style.whiteSpace=\'pre-wrap\';p.textContent=text;d.append(b,p);chat.append(d);chat.scrollTop=chat.scrollHeight;}\nform.addEventListener(\'submit\',async e=>{e.preventDefault();const message=box.value.trim();if(!message)return;bubble(\'You\',message);history.push({role:\'user\',content:message});box.value=\'\';btn.disabled=true;btn.textContent=\'Thinking...\';try{const r=await fetch(\'{{ url_for("assistant_api") }}\',{method:\'POST\',headers:{\'Content-Type\':\'application/json\',\'X-CSRF-Token\':\'{{ csrf() }}\'},body:JSON.stringify({message,history:history.slice(-8)})});const data=await r.json();if(!r.ok)throw new Error(data.error||\'Could not get a response.\');bubble(\'Biashara Buddy Coach\',data.answer);history.push({role:\'assistant\',content:data.answer});}catch(err){bubble(\'Notice\',err.message);}finally{btn.disabled=false;btn.textContent=\'Send question\';}});\n</script>{% endblock %}', 'error.html': '{% extends "base.html" %}{% block title %}{{ code }} | Biashara Buddy{% endblock %}{% block content %}<div class="panel" style="max-width:650px;margin:45px auto;text-align:center"><span class="tag">ERROR {{ code }}</span><h1 style="font:800 2rem Manrope">{{ message }}</h1><p class="muted">The page may have moved, or you may not have permission to view it.</p><a class="btn" href="{{ url_for(\'home\') }}">Back to homepage</a></div>{% endblock %}', 'ideas.html': '{% extends "base.html" %}{% block title %}Business ideas | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Business ideas to test</h1><p>Start small, validate demand and track the costs before scaling.</p></div><div class="grid">{% for idea in ideas %}<article class="card"><span class="tag">{{ idea.category }}</span><h3 style="margin-top:12px">{{ idea.name }}</h3><p>{{ idea.test }}</p></article>{% endfor %}</div>{% endblock %}', 'seller.html': '{% extends "base.html" %}{% block title %}Seller dashboard | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead row"><div><h1>{{ shop.name }} dashboard</h1><p>Manage your products, orders and shop activity.</p></div><a class="btn" href="{{ url_for(\'product_form\') }}">+ Add product</a></div><div class="stats"><div class="stat"><strong>{{ money(total_revenue) }}</strong><span>Order value (not profit)</span></div><div class="stat"><strong>{{ order_count }}</strong><span>Total orders</span></div><div class="stat"><strong>{{ products|length }}</strong><span>Products</span></div><div class="stat"><strong>{{ rating[0] if rating[0] else \'—\' }}</strong><span>Average rating</span></div></div><div class="chips"><a class="chip" href="{{ url_for(\'edit_shop\') }}">Edit shop</a><a class="chip" href="{{ url_for(\'inventory_dashboard\') }}">Inventory</a><a class="chip" href="{{ url_for(\'loyalty_dashboard\') }}">Loyalty</a><a class="chip" href="{{ url_for(\'seller_notifications\') }}">Notifications</a><a class="chip" href="{{ url_for(\'seller_subscription\') }}">Subscription</a><a class="chip" href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">View storefront</a></div>\n<section class="section"><div class="sectionhead"><h2>Your products</h2></div>{% if products %}<div class="tablewrap"><table><thead><tr><th>Product</th><th>Price</th><th>Stock</th><th>Actions</th></tr></thead><tbody>{% for p in products %}<tr><td>{{ p.name }} {% if not p.active %}<span class="badge">Hidden</span>{% endif %}<div class="smallmuted">{{ p.sku }}</div></td><td>{{ money(p.price) }}</td><td>{{ p.stock }} {% if p.stock <= p.reorder_level %}<span class="badge">Low stock</span>{% endif %}</td><td><a class="btn line small" href="{{ url_for(\'product_form\',product_id=p.id) }}">Edit</a> <form style="display:inline" method="post" action="{{ url_for(\'delete_product\',product_id=p.id) }}" onsubmit="return confirm(\'Remove this product from the storefront?\')"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn warn small" type="submit">Remove</button></form></td></tr>{% endfor %}</tbody></table></div>{% else %}<div class="empty">You have not added products yet. <a href="{{ url_for(\'product_form\') }}">Add your first product</a>.</div>{% endif %}</section>\n<section class="section" id="orders"><div class="sectionhead"><h2>Recent orders</h2></div>{% if orders %}<div class="tablewrap"><table><thead><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th><th>Update</th></tr></thead><tbody>{% for o in orders %}<tr><td>#{{ o.id }}<div class="smallmuted">{{ o.created_at }}</div></td><td>{{ o.customer_name }}<div class="smallmuted">{{ o.customer_phone }}</div></td><td>{{ money(o.total) }}</td><td>{{ o.status }}</td><td><form method="post" action="{{ url_for(\'update_order\',order_id=o.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><select name="status">{% for s in [\'Pending\',\'Confirmed\',\'Preparing\',\'Ready\',\'Completed\',\'Cancelled\'] %}<option {% if o.status==s %}selected{% endif %}>{{ s }}</option>{% endfor %}</select><button class="btn small" style="margin-top:6px" type="submit">Save</button></form></td></tr>{% endfor %}</tbody></table></div>{% else %}<div class="empty">No orders yet.</div>{% endif %}</section>{% endblock %}', 'loyalty.html': '{% extends "base.html" %}{% block title %}Customer loyalty | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Customer loyalty</h1><p>Points are awarded at one point per KSh 100 when an order is completed.</p></div><div class="stat" style="max-width:250px;margin-bottom:20px"><strong>{{ total_points }}</strong><span>Total customer points</span></div><div class="tablewrap"><table><thead><tr><th>Customer</th><th>Phone</th><th>Points</th><th>SMS opt-in</th></tr></thead><tbody>{% for c in customers %}<tr><td>{{ c.name }}</td><td>{{ c.phone }}</td><td>{{ c.points }}</td><td>{{ \'Yes\' if c.sms_opt_in else \'No\' }}</td></tr>{% else %}<tr><td colspan="4">No customers recorded yet.</td></tr>{% endfor %}</tbody></table></div><p class="smallmuted">Reward redemption is not automated. Publish clear reward terms before offering rewards.</p>{% endblock %}', 'auth.html': '{% extends "base.html" %}{% block title %}{{ \'Create account\' if mode == \'register\' else \'Log in\' }} | Biashara Buddy{% endblock %}\n{% block content %}<div style="max-width:520px;margin:25px auto"><div class="panel"><span class="tag">YOUR BUSINESS, ONLINE</span><h1 style="font:800 1.8rem Manrope">{{ \'Create your account\' if mode == \'register\' else \'Welcome back\' }}</h1><p class="muted">{{ \'Start setting up your shop in a few steps.\' if mode == \'register\' else \'Log in to manage your shop and orders.\' }}</p>\n<form method="post">{% if mode == \'register\' %}<div class="field"><label>Your name</label><input name="name" required maxlength="80" autocomplete="name"></div>{% endif %}<div class="field"><label>Email address</label><input type="email" name="email" required autocomplete="email"></div><div class="field"><label>Password</label><input type="password" name="password" required minlength="10" autocomplete="{{ \'new-password\' if mode == \'register\' else \'current-password\' }}">{% if mode == \'register\' %}<div class="smallmuted">Use at least 10 characters.</div>{% endif %}</div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" style="width:100%" type="submit">{{ \'Create account\' if mode == \'register\' else \'Log in\' }}</button></form><p class="smallmuted" style="margin-top:18px">{% if mode == \'register\' %}Already registered? <a href="{{ url_for(\'login\') }}">Log in</a>{% else %}New to Biashara Buddy? <a href="{{ url_for(\'register\') }}">Create an account</a>{% endif %}</p></div></div>{% endblock %}', 'guide.html': '{% extends "base.html" %}{% block title %}Getting started guide | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Make the most of Biashara Buddy</h1><p>A simple guide for customers and sellers.</p></div><div class="grid"><div class="card"><span class="tag">01 · Customers</span><h3>Discover a shop</h3><p>Search by shop name, category, product or location. Open a storefront to review products and contact details.</p></div><div class="card"><span class="tag">02 · Orders</span><h3>Place an order</h3><p>Choose a product, provide a contact number and delivery or collection details. The seller will confirm the order.</p></div><div class="card"><span class="tag">03 · Sellers</span><h3>Set up your shop</h3><p>Create an account, add your shop details, list products and keep stock quantities up to date.</p></div><div class="card"><span class="tag">04 · Management</span><h3>Manage operations</h3><p>Use the seller dashboard for orders, inventory, customer loyalty, notification history and plan requests.</p></div><div class="card"><span class="tag">05 · Safety</span><h3>Confirm payments safely</h3><p>Never rely only on a screenshot or message as proof of payment. Verify payments using your trusted payment channel.</p></div><div class="card"><span class="tag">06 · Help</span><h3>Business coach</h3><p>Ask the business coach about pricing, stock, customer service, marketing and business planning.</p><a class="btn alt" href="{{ url_for(\'business_assistant\') }}">Open business coach</a></div></div>{% endblock %}', 'product.html': '{% extends "base.html" %}{% block title %}{{ product.name }} | Biashara Buddy{% endblock %}{% block content %}<div class="two"><div>{% if product.image %}<img class="productimg" src="{{ product.image }}" alt="{{ product.name }}">{% else %}<div class="shopvisual" style="height:300px;border-radius:16px">🛍️</div>{% endif %}</div><div class="panel"><span class="tag">{{ product.shop_name }}</span><h1 style="font:800 2rem Manrope">{{ product.name }}</h1><div class="price">{{ money(product.price) }}</div><p>{{ product.description }}</p><p class="muted">{{ product.stock }} available</p><a class="btn" href="{{ url_for(\'checkout\',product_id=product.id) }}">Order now</a><p><a href="{{ url_for(\'shop_detail\',shop_id=product.shop_id) }}">Back to shop</a></p></div></div>{% endblock %}', 'subscription.html': '{% extends "base.html" %}{% block title %}Seller plans | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Choose your seller plan</h1><p>Paid plans stay pending until an administrator verifies payment.</p></div>{% if current %}<div class="panel" style="margin-bottom:20px"><strong>Current request:</strong> {{ current.plan }} · {{ current.status }} · {{ money(current.amount) }}</div>{% endif %}<div class="grid">{% for name,plan in plans.items() %}<div class="card"><span class="tag">{{ name }}</span><h2 class="price">{{ money(plan.amount) }}{% if plan.amount %}<span class="smallmuted"> / year</span>{% endif %}</h2><p>{{ plan.features }}</p><form method="post"><input type="hidden" name="_csrf" value="{{ csrf() }}"><input type="hidden" name="plan" value="{{ name }}"><button class="btn" type="submit">Choose {{ name }}</button></form></div>{% endfor %}</div><section class="section"><h2>Plan history</h2><div class="tablewrap"><table><thead><tr><th>Plan</th><th>Amount</th><th>Status</th><th>Created</th></tr></thead><tbody>{% for h in history %}<tr><td>{{ h.plan }}</td><td>{{ money(h.amount) }}</td><td>{{ h.status }}</td><td>{{ h.created_at }}</td></tr>{% else %}<tr><td colspan="4">No plan history.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'shop_form.html': '{% extends "base.html" %}{% block title %}{{ \'Edit shop\' if shop else \'Set up shop\' }} | Biashara Buddy{% endblock %}\n{% block content %}<div class="pagehead"><h1>{{ \'Edit your shop\' if shop else \'Set up your shop\' }}</h1><p>Tell customers what you offer and how to reach you.</p></div><div class="panel" style="max-width:760px"><form method="post" enctype="multipart/form-data"><div class="field"><label>Shop name</label><input name="name" required minlength="2" value="{{ shop.name if shop else \'\' }}"></div><div class="two"><div class="field"><label>Category</label><select name="category" required>{% for c in categories %}<option value="{{ c }}" {% if shop and shop.category == c %}selected{% endif %}>{{ c }}</option>{% endfor %}</select></div><div class="field"><label>Location</label><input name="location" required value="{{ shop.location if shop else \'\' }}" placeholder="e.g. Juja, Kiambu County"></div></div><div class="field"><label>Description</label><textarea name="description" placeholder="Describe your shop and what customers can find...">{{ shop.description if shop else \'\' }}</textarea></div><div class="two"><div class="field"><label>WhatsApp / phone number</label><input name="whatsapp" required value="{{ shop.whatsapp if shop else \'\' }}" placeholder="0712345678"></div><div class="field"><label>M-Pesa Till / Paybill (optional)</label><input name="mpesa_till" value="{{ shop.mpesa_till if shop else \'\' }}"></div></div><div class="field"><label>Shop image (optional)</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp"></div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Save shop</button></form></div>{% endblock %}', 'inventory.html': '{% extends "base.html" %}{% block title %}Inventory | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Inventory management</h1><p>{{ shop.name }} · Review stock levels and record adjustments.</p></div><div class="two"><div class="panel"><h2>Adjust stock</h2><form method="post"><div class="field"><label>Product</label><select name="product_id" required>{% for p in products %}<option value="{{ p.id }}">{{ p.name }} ({{ p.stock }} in stock)</option>{% endfor %}</select></div><div class="field"><label>Quantity change (+ to add, − to remove)</label><input type="number" name="quantity_change" required></div><div class="field"><label>Reason</label><input name="reason" value="Stock adjustment" maxlength="80"></div><div class="field"><label>Note</label><input name="note" maxlength="200"></div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Save adjustment</button></form></div><div class="panel"><h2>Stock overview</h2><p class="muted">Items at or below their reorder level are listed first.</p>{% for p in products %}<div class="row" style="padding:10px 0;border-bottom:1px solid var(--line)"><span>{{ p.name }}</span><strong>{{ p.stock }} {% if p.stock <= p.reorder_level %}<span class="badge">Reorder</span>{% endif %}</strong></div>{% else %}<p class="muted">No active products.</p>{% endfor %}</div></div><section class="section"><h2>Recent stock movements</h2><div class="tablewrap"><table><thead><tr><th>Product</th><th>Change</th><th>Reason</th><th>Note</th><th>Date</th></tr></thead><tbody>{% for m in movements %}<tr><td>{{ m.product_name }}</td><td>{{ \'%+d\'|format(m.quantity_change) }}</td><td>{{ m.reason }}</td><td>{{ m.note }}</td><td>{{ m.created_at }}</td></tr>{% else %}<tr><td colspan="5">No movements recorded.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'shop.html': '{% extends "base.html" %}{% block title %}{{ shop.name }} | Biashara Buddy{% endblock %}\n{% block content %}<div class="pagehead"><span class="tag">{{ shop.category }}</span><h1 style="margin-top:10px">{{ shop.name }}</h1><p>{{ shop.location }} · {{ shop.description }}</p></div><div class="two"><div class="panel"><h2>About this shop</h2><p>{{ shop.description }}</p><p><strong>Owner:</strong> {{ shop.owner_name }}</p><p><strong>Contact:</strong> <a href="https://wa.me/{{ shop.whatsapp }}">{{ shop.whatsapp }}</a></p><a class="btn alt" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query={{ shop.location|urlencode }}">Find location</a></div><div class="panel"><h2>Customer rating</h2><div class="price">{{ rating[0] if rating[0] else \'Not rated yet\' }} {% if rating[0] %}/ 5{% endif %}</div><p class="muted">{{ rating[1] }} review(s)</p></div></div>\n<section class="section"><div class="sectionhead"><h2>Products and services</h2></div>{% if products %}<div class="grid">{% for p in products %}<article class="card">{% if p.image %}<img class="productimg" src="{{ p.image }}" alt="{{ p.name }}">{% else %}<div class="shopvisual" style="height:120px;border-radius:12px">🛍️</div>{% endif %}<h3 style="margin-top:12px"><a href="{{ url_for(\'product_detail\',product_id=p.id) }}">{{ p.name }}</a></h3><p class="smallmuted">{{ p.description|truncate(100) }}</p><div class="row"><span class="price">{{ money(p.price) }}</span><span class="badge">{{ p.stock }} available</span></div><a class="btn" style="margin-top:14px" href="{{ url_for(\'checkout\',product_id=p.id) }}">Order</a></article>{% endfor %}</div>{% else %}<div class="empty">No active products listed yet.</div>{% endif %}</section>\n<section class="section" id="reviews"><div class="two"><div><h2>Customer reviews</h2>{% for r in reviews %}<div class="card" style="margin:10px 0"><strong>{{ r.customer_name }}</strong> · {{ \'★\' * r.stars }}<p>{{ r.comment }}</p></div>{% else %}<p class="muted">No reviews yet.</p>{% endfor %}</div><div class="panel"><h3>Leave a review</h3><form method="post" action="{{ url_for(\'add_review\',shop_id=shop.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><div class="field"><label>Your name</label><input name="customer_name" required maxlength="80"></div><div class="field"><label>Rating</label><select name="stars">{% for n in range(5,0,-1) %}<option value="{{ n }}">{{ n }} star(s)</option>{% endfor %}</select></div><div class="field"><label>Comment</label><textarea name="comment" required maxlength="1000"></textarea></div><button class="btn" type="submit">Submit review</button></form></div></div></section>{% endblock %}', 'notifications.html': '{% extends "base.html" %}{% block title %}Notifications | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>SMS notification log</h1><p>Recent transactional SMS attempts for your shop.</p></div><div class="tablewrap"><table><thead><tr><th>Recipient</th><th>Category</th><th>Message</th><th>Status</th><th>Date</th></tr></thead><tbody>{% for n in logs %}<tr><td>{{ n.recipient }}</td><td>{{ n.category }}</td><td>{{ n.message }}</td><td><span class="badge">{{ n.status }}</span></td><td>{{ n.created_at }}</td></tr>{% else %}<tr><td colspan="5">No notifications recorded yet.</td></tr>{% endfor %}</tbody></table></div>{% endblock %}'}
app.jinja_loader = DictLoader(EMBEDDED_TEMPLATES)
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
