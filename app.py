import os
import re
import hmac
import secrets
import sqlite3
import json
import time
import csv
import io
import hashlib
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timezone, timedelta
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
EMBEDDED_TEMPLATES = {'home.html': '{% extends "base.html" %}{% block title %}Discover Kenyan businesses | Biashara Buddy{% endblock %}\n{% block content %}\n<section class="hero hero-smart">\n  <div class="hero-copy"><span class="tag" style="background:rgba(255,255,255,.15);color:#e8fff3">✦ KENYA\'S LOCAL BUSINESS MARKETPLACE</span>\n  <h1>Discover great shops. Shop local. Grow together.</h1>\n  <p>Explore neighbourhood businesses, browse real products and services, and connect directly with local sellers.</p>\n  <div class="row" style="justify-content:flex-start;flex-wrap:wrap;margin-top:24px">\n    <a class="btn" href="{{ url_for(\'register\') }}">Start your free shop <span aria-hidden="true">→</span></a>\n    <a class="btn alt" href="#discover" style="background:rgba(255,255,255,.13);color:#fff;border-color:rgba(255,255,255,.25)">Explore businesses</a>\n  </div>\n  <div style="display:flex;gap:24px;flex-wrap:wrap;margin-top:34px;color:#d8f3e6;font-size:.9rem">\n    <span>✓ Local discovery</span><span>✓ Direct seller contact</span><span>✓ Easy online ordering</span>\n  </div></div><div class="hero-art" aria-label="Local market shopping"><div class="hero-photo-main"></div><div class="hero-photo-note"><strong>Shop Kenyan</strong><span>Support a business near you</span></div></div>\n</section>\n<section class="section" id="discover">\n  <div class="discover-tools"><div><span class="tag">FIND YOUR NEXT FAVOURITE</span><h2 style="margin:9px 0 4px">What are you looking for?</h2><p class="smallmuted">Search by shop name, product or neighbourhood.</p></div><form class="searchbar" method="get" action="{{ url_for(\'home\') }}">\n    <input name="q" value="{{ q }}" placeholder="e.g. groceries in Juja, fashion, phone accessories..." aria-label="Search shops, products or locations">\n    <button class="btn" type="submit">Search →</button>\n  </form></div>\n  <div class="chips">\n    <a class="chip {% if selected_category == \'All\' %}active{% endif %}" href="{{ url_for(\'home\') }}">✦ All businesses</a>\n    {% for c in categories %}<a class="chip {% if selected_category == c %}active{% endif %}" href="{{ url_for(\'home\',category=c,q=q) }}">{{ c }}</a>{% endfor %}\n  </div>\n</section>\n<section class="section">\n  <div class="sectionhead"><div><span class="tag">DISCOVER</span><h2 style="margin:10px 0 4px">Businesses worth exploring</h2><div class="muted">{{ shops|length }} result(s) matching your search</div></div><span class="smallmuted">New opportunities start locally</span></div>\n  {% if shops %}<div class="grid">{% for shop in shops %}\n  <article class="card shopcard"><div class="shopvisual"><img src="{{ shop_photo(shop) }}" alt="{{ shop.name }} storefront" loading="lazy"><span class="photo-label">{{ shop.category }}</span></div>\n    <div class="shopbody"><span class="tag">{{ shop.category }}</span><h3 style="margin-top:12px"><a href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">{{ shop.name }}</a></h3>\n      <p class="smallmuted">⌖ {{ shop.location }}</p><p>{{ shop.description|truncate(115) }}</p>\n      <div class="row shop-card-foot"><span class="smallmuted">{{ shop.product_count }} listing(s)</span><a class="btn small" href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">Explore shop →</a></div>\n      {% if shop.is_demo %}<p class="smallmuted" style="margin:12px 0 0">Sample storefront</p>{% endif %}\n    </div></article>\n  {% endfor %}</div>{% else %}<div class="empty"><div style="font-size:2rem">🔎</div><h3>No businesses found</h3><p>Try another keyword or category, or be the first to create a shop.</p><a class="btn" href="{{ url_for(\'register\') }}">Create a shop</a></div>{% endif %}\n</section>\n<section class="section insight-grid">\n  <div class="insight"><div class="insight-icon">🛍️</div><div><strong>Discover locally</strong><p>Browse products and services from businesses in your community.</p></div></div>\n  <div class="insight"><div class="insight-icon">📈</div><div><strong>Grow your business</strong><p>Manage listings, orders and stock from one simple dashboard.</p></div></div>\n  <div class="insight"><div class="insight-icon">💬</div><div><strong>Get practical guidance</strong><p>Use the Business Coach for ideas, pricing and marketing support.</p></div></div>\n</section>\n{% endblock %}', 'checkout.html': '{% extends "base.html" %}{% block title %}Place order | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Place your order</h1><p>Complete the details and the seller will contact you to confirm.</p></div><div class="two"><div class="panel"><h2>{{ product.name }}</h2><p>{{ product.shop_name }}</p><div class="price">{{ money(product.price) }}</div><p class="muted">{{ product.stock }} in stock</p><p>{{ product.description }}</p></div><div class="panel"><form method="post"><div class="field"><label>Your name</label><input name="customer_name" required maxlength="80" value="{{ customer_account.name|default }}"></div><div class="field"><label>Kenyan mobile number</label><input name="customer_phone" required placeholder="0712345678" value="{{ customer_account.phone|default }}"></div><div class="field"><label>Delivery / collection location</label><input name="delivery_location" placeholder="Your area or collection point"></div><div class="field"><label>Quantity</label><input type="number" name="quantity" value="1" min="1" max="100" required></div><div class="field"><label>Payment method</label><select name="payment_method"><option>Pay on collection</option><option>M-Pesa (confirm with seller)</option><option>Cash on delivery</option></select></div><label style="display:flex;gap:9px;align-items:flex-start;font-weight:500"><input style="width:auto;margin-top:5px" type="checkbox" name="sms_opt_in" value="yes"> I agree to receive SMS updates about this order.</label><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" style="margin-top:18px;width:100%" type="submit">Submit order</button></form></div></div>{% endblock %}', 'base.html': '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8">\n  <meta name="viewport" content="width=device-width, initial-scale=1">\n  <meta name="theme-color" content="#087653">\n  <meta name="color-scheme" content="light">\n  <title>{% block title %}Biashara Buddy{% endblock %}</title>\n  <meta name="description" content="Discover local Kenyan businesses and grow your shop with Biashara Buddy.">\n  <link rel="preconnect" href="https://fonts.googleapis.com">\n  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Manrope:wght@600;700;800&display=swap" rel="stylesheet">\n  <style>\n    :root{--green:#0d6b50;--green2:#138765;--mint:#eaf7f1;--ink:#14251f;--muted:#687871;--line:#e3ece7;--paper:#f7faf8;--white:#fff;--orange:#f0a33a;--shadow:0 16px 45px rgba(20,55,42,.08)}\n    *{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"DM Sans",sans-serif;line-height:1.55}a{color:var(--green);text-decoration:none}a:hover{color:#084d3b}img{max-width:100%}.wrap{width:min(1160px,calc(100% - 36px));margin:auto}\n    .nav{background:#fff;border-bottom:1px solid var(--line);position:sticky;top:0;z-index:10}.navin{min-height:72px;display:flex;align-items:center;justify-content:space-between;gap:18px}.brand{font:800 1.25rem Manrope,sans-serif;color:var(--green);letter-spacing:-.6px}.brand span{color:var(--orange)}.links{display:flex;align-items:center;gap:18px;flex-wrap:wrap}.links a{font-size:.93rem;font-weight:700;color:#3c5047}.links form{display:inline}\n    .btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:11px 17px;border-radius:12px;border:1px solid transparent;background:var(--green);color:white;font:700 .94rem "DM Sans";cursor:pointer}.btn:hover{background:#09563f;color:#fff}.btn.alt{background:var(--mint);color:var(--green);border-color:#d8eee3}.btn.line{background:#fff;color:var(--green);border-color:var(--line)}.btn.small{padding:8px 12px;font-size:.85rem}.btn.warn{background:#a43d32}\n    main{min-height:68vh;padding:30px 0 60px}.hero{background:linear-gradient(125deg,#0c654b,#168966);color:white;border-radius:26px;padding:54px;position:relative;overflow:hidden;box-shadow:var(--shadow)}.hero:after{content:"";position:absolute;width:340px;height:340px;border:1px solid rgba(255,255,255,.18);border-radius:50%;right:-90px;top:-140px;box-shadow:0 0 0 35px rgba(255,255,255,.04),0 0 0 75px rgba(255,255,255,.03)}.hero h1{font:800 clamp(2rem,5vw,3.6rem)/1.08 Manrope;margin:0 0 15px;max-width:680px;letter-spacing:-1.8px}.hero p{max-width:590px;color:#e2f4ec;font-size:1.08rem;margin:0 0 24px}.hero .btn{background:#fff;color:var(--green)}\n    .section{margin-top:34px}.sectionhead{display:flex;align-items:end;justify-content:space-between;gap:16px;margin-bottom:18px}.sectionhead h2,.pagehead h1{font:800 1.7rem Manrope;margin:0;letter-spacing:-.7px}.muted{color:var(--muted)}.smallmuted{font-size:.86rem;color:var(--muted)}\n    .searchbar{display:flex;gap:10px;max-width:760px;background:#fff;padding:9px;border-radius:16px;box-shadow:var(--shadow)}input,select,textarea{width:100%;padding:12px 13px;border:1px solid #dce7e1;border-radius:10px;background:white;color:var(--ink);font:inherit;outline:none}input:focus,select:focus,textarea:focus{border-color:var(--green2);box-shadow:0 0 0 3px rgba(19,135,101,.1)}label{display:block;font-weight:700;font-size:.9rem;margin:0 0 7px}.field{margin-bottom:16px}textarea{min-height:110px;resize:vertical}\n    .chips{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}.chip{padding:8px 13px;border:1px solid var(--line);border-radius:999px;background:#fff;color:#52655d;font-weight:700;font-size:.86rem}.chip.active{background:var(--mint);border-color:#cce8da;color:var(--green)}\n    .grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:0 5px 20px rgba(20,55,42,.035)}.shopcard{padding:0;overflow:hidden}.shopvisual{height:145px;background:linear-gradient(135deg,#dff3e8,#f4f9f6);display:flex;align-items:center;justify-content:center;font-size:2.5rem}.shopvisual img{width:100%;height:100%;object-fit:cover}.shopbody{padding:18px}.shopbody h3,.card h3{margin:0 0 7px;font:800 1.1rem Manrope}.tag{display:inline-block;padding:5px 9px;border-radius:7px;background:var(--mint);color:var(--green);font-size:.78rem;font-weight:800}.price{font:800 1.1rem Manrope;color:var(--green)}.row{display:flex;align-items:center;justify-content:space-between;gap:12px}.stack{display:grid;gap:14px}.two{display:grid;grid-template-columns:1fr 1fr;gap:16px}\n    .pagehead{margin:4px 0 24px}.pagehead p{color:var(--muted);margin:7px 0 0}.panel{background:#fff;border:1px solid var(--line);border-radius:18px;padding:24px;box-shadow:var(--shadow)}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}.stat{background:#fff;border:1px solid var(--line);border-radius:15px;padding:18px}.stat strong{display:block;font:800 1.55rem Manrope;color:var(--green)}.stat span{font-size:.85rem;color:var(--muted)}\n    table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;overflow:hidden}th,td{text-align:left;padding:12px;border-bottom:1px solid var(--line);vertical-align:top;font-size:.9rem}th{background:#f1f7f3;color:#52655d;font-size:.8rem;text-transform:uppercase;letter-spacing:.04em}tr:last-child td{border-bottom:0}.tablewrap{overflow:auto;border:1px solid var(--line);border-radius:14px}\n    .flash{padding:12px 15px;border-radius:11px;margin:0 0 12px;background:#edf7f1;border:1px solid #d5ecdf;color:#176344}.flash.danger{background:#fff1ef;border-color:#f4d6d1;color:#923b32}.flash.warning{background:#fff8e9;border-color:#f4e4bc;color:#815b16}\n    .footer{background:#102b22;color:#dcebe3;padding:30px 0}.footer a{color:#bde8d2}.empty{padding:34px;text-align:center;background:#fff;border:1px dashed #cbdcd2;border-radius:16px;color:var(--muted)}.badge{font-size:.78rem;padding:4px 8px;border-radius:7px;background:#f0f4f1;color:#52655d;font-weight:700}.productimg{width:100%;height:240px;object-fit:cover;border-radius:14px;background:var(--mint)}\n    @media(max-width:850px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.stats{grid-template-columns:repeat(2,1fr)}.hero{padding:38px 28px}.links{gap:10px}}\n    @media(max-width:600px){.wrap{width:min(100% - 24px,1160px)}.navin{padding:12px 0;align-items:flex-start;flex-direction:column}.links{width:100%;gap:12px}.hero{padding:32px 22px;border-radius:20px}.grid,.two{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,1fr)}.sectionhead{align-items:flex-start;flex-direction:column}.searchbar{flex-direction:column}.searchbar .btn{width:100%}.panel{padding:18px}}\n  \n/* Biashara Buddy — advanced visual refresh */\n:root{--green:#087653;--green2:#0fa879;--mint:#e7f8f0;--ink:#10231d;--muted:#718078;--line:#e4eee8;--paper:#f5f8f6;--orange:#ffb454;--shadow:0 18px 55px rgba(15,54,39,.09)}\nbody{background:radial-gradient(ellipse at 12% 0%,rgba(18,168,121,.07),transparent 32%),var(--paper);letter-spacing:-.01em}\n.wrap{width:min(1240px,calc(100% - 40px))}\n.nav{background:rgba(255,255,255,.88);backdrop-filter:blur(16px);border-bottom:1px solid rgba(220,235,226,.85)}\n.navin{min-height:76px}.brand{font-size:1.42rem;letter-spacing:-1px}.brand:before{content:\'✦\';display:inline-grid;place-items:center;width:30px;height:30px;margin-right:8px;border-radius:10px;background:var(--mint);font-size:1rem;vertical-align:middle}\n.links{gap:10px}.links a{padding:9px 11px;border-radius:10px;transition:.2s}.links a:hover{background:var(--mint);color:var(--green)}\n.btn{border-radius:13px;padding:12px 18px;background:linear-gradient(135deg,#087653,#0fa879);box-shadow:0 7px 16px rgba(8,118,83,.15);transition:transform .18s,box-shadow .18s}.btn:hover{transform:translateY(-1px);box-shadow:0 11px 24px rgba(8,118,83,.2);background:linear-gradient(135deg,#066648,#0b966b)}\n.btn.alt{box-shadow:none}.btn.line{box-shadow:none}.hero{background:linear-gradient(115deg,#082f25 0%,#087653 58%,#12a77b 100%);border-radius:30px;padding:clamp(30px,6vw,72px);box-shadow:0 25px 65px rgba(6,85,59,.19)}\n.hero:before{content:\'\';position:absolute;width:420px;height:420px;right:8%;bottom:-310px;border:1px solid rgba(255,255,255,.18);border-radius:50%;box-shadow:0 0 0 45px rgba(255,255,255,.035),0 0 0 90px rgba(255,255,255,.025)}\n.hero:after{width:390px;height:390px;right:-130px;top:-200px}.hero h1{max-width:760px;font-size:clamp(2.3rem,5.4vw,4.25rem);letter-spacing:-2.4px}.hero p{font-size:1.12rem;line-height:1.75;max-width:620px}\n.section{margin-top:42px}.sectionhead h2,.pagehead h1{letter-spacing:-1px}.searchbar{max-width:900px;padding:10px;border:1px solid var(--line);border-radius:18px;box-shadow:0 12px 35px rgba(20,55,42,.07)}.searchbar input{border:0;background:transparent;padding:13px}.searchbar input:focus{box-shadow:none}\n.grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:22px}.card,.panel,.stat{border:1px solid rgba(221,235,226,.9);border-radius:21px;box-shadow:0 8px 28px rgba(20,55,42,.045);transition:transform .2s,box-shadow .2s}.shopcard:hover,.card:hover{transform:translateY(-3px);box-shadow:0 18px 40px rgba(20,55,42,.09)}.shopvisual{height:175px;background:linear-gradient(135deg,#dff6e9,#f5fbf7)}.shopbody{padding:21px}.shopbody h3,.card h3{font-size:1.16rem;letter-spacing:-.4px}.tag{border-radius:999px;padding:6px 11px;letter-spacing:.02em}.badge{border-radius:999px;padding:5px 10px}\n.pagehead{margin:8px 0 28px}.pagehead p{line-height:1.7}.panel{padding:26px}.stats{gap:16px}.stat{padding:21px;position:relative;overflow:hidden}.stat:after{content:\'\';position:absolute;width:85px;height:85px;border-radius:50%;right:-35px;top:-35px;background:var(--mint)}.stat strong{position:relative;z-index:1;font-size:1.75rem;letter-spacing:-.8px}.stat span{position:relative;z-index:1}\ninput,select,textarea{border-radius:12px;border-color:#dce9e1;padding:13px 14px}input:focus,select:focus,textarea:focus{border-color:var(--green2);box-shadow:0 0 0 4px rgba(15,168,121,.11)}\nth{background:#f1f8f4}th,td{padding:14px}tr:hover td{background:#fbfefc}.tablewrap{border-radius:17px}.empty{border-radius:20px;padding:44px 24px;background:linear-gradient(145deg,#fff,#f7fcf9)}\n.flash{border-radius:13px}.footer{background:linear-gradient(110deg,#082f25,#0c4936)}\n/* Insight cards and status indicators */\n.insight-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin-top:20px}.insight{padding:19px;border-radius:17px;background:#fff;border:1px solid var(--line);display:flex;gap:13px;align-items:flex-start}.insight-icon{width:39px;height:39px;flex:0 0 39px;border-radius:12px;background:var(--mint);display:grid;place-items:center;font-size:1.15rem}.insight strong{display:block;margin-bottom:3px}.insight p{font-size:.88rem;color:var(--muted);margin:0;line-height:1.55}.insight.warn .insight-icon{background:#fff3dc}.insight.good .insight-icon{background:#e6f7ed}.dashboard-hero{display:flex;align-items:center;justify-content:space-between;gap:20px;padding:25px 28px;border-radius:22px;background:linear-gradient(115deg,#102f25,#0b7553);color:white;margin-bottom:20px}.dashboard-hero h1{color:#fff!important}.dashboard-hero p{color:#d7eee3;margin:6px 0 0}.dashboard-hero .btn{background:#fff;color:#087653;box-shadow:none}.progress-track{height:8px;background:#eaf2ed;border-radius:99px;overflow:hidden}.progress-track span{display:block;height:100%;border-radius:99px;background:linear-gradient(90deg,#0a815c,#27c18e)}\n@media(max-width:850px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.stats{grid-template-columns:repeat(2,1fr)}.insight-grid{grid-template-columns:1fr 1fr}.navin{padding:10px 0;align-items:flex-start;flex-direction:column}.links{gap:5px}.dashboard-hero{align-items:flex-start;flex-direction:column}}\n@media(max-width:560px){.wrap{width:min(100% - 26px,1240px)}main{padding-top:20px}.hero{border-radius:22px;padding:29px 23px}.hero h1{letter-spacing:-1.4px}.grid,.two,.insight-grid{grid-template-columns:1fr}.stats{grid-template-columns:1fr 1fr;gap:10px}.stat{padding:15px}.stat strong{font-size:1.35rem}.links{width:100%;overflow-x:auto;flex-wrap:nowrap;padding-bottom:5px}.links a{white-space:nowrap;font-size:.85rem}.panel{padding:19px}.searchbar{flex-direction:column}.searchbar .btn{width:100%}.section{margin-top:30px}}\n\n  \n/* Smart storefront and photo system */\n.hero-smart{display:grid;grid-template-columns:1.2fr .8fr;gap:30px;align-items:center;min-height:390px;background:linear-gradient(115deg,rgba(5,67,48,.98),rgba(8,118,83,.90)),url(\'https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=1600&q=85\') center/cover}\n.hero-copy{position:relative;z-index:1}.hero-art{position:relative;min-height:275px;display:flex;align-items:center;justify-content:center}.hero-photo-main{width:min(100%,360px);height:260px;border-radius:26px;background:url(\'https://images.unsplash.com/photo-1488459716781-31db52582fe9?auto=format&fit=crop&w=1000&q=85\') center/cover;box-shadow:0 22px 50px rgba(0,0,0,.25);transform:rotate(2deg);border:7px solid rgba(255,255,255,.86)}.hero-photo-note{position:absolute;bottom:0;left:0;background:#fff;color:var(--ink);padding:14px 18px;border-radius:14px;box-shadow:var(--shadow);display:grid;gap:2px}.hero-photo-note span{font-size:.78rem;color:var(--muted)}\n.discover-tools{display:flex;align-items:center;justify-content:space-between;gap:22px;background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px;box-shadow:var(--shadow)}.discover-tools .searchbar{flex:1;max-width:680px;box-shadow:none;border:1px solid var(--line)}\n.shopvisual{height:190px;position:relative;overflow:hidden;background:#e4f1e9}.shopvisual img{width:100%;height:100%;object-fit:cover;transition:transform .45s}.shopcard:hover .shopvisual img{transform:scale(1.055)}.photo-label{position:absolute;left:13px;bottom:13px;background:rgba(10,39,29,.82);color:white;padding:6px 10px;border-radius:8px;font-size:.75rem;font-weight:800}.shopbody{padding:20px}.shopbody h3{font-size:1.18rem}.shop-card-foot{border-top:1px solid var(--line);padding-top:13px;margin-top:14px}\n.crumb{display:flex;gap:10px;align-items:center;color:var(--muted);font-size:.88rem;margin:0 0 16px}.store-hero{height:330px;border-radius:24px;overflow:hidden;position:relative;background:#164d39;color:white}.store-cover{width:100%;height:100%;object-fit:cover}.store-overlay{position:absolute;inset:0;background:linear-gradient(90deg,rgba(7,35,25,.88),rgba(7,35,25,.28))}.store-title{position:absolute;left:34px;bottom:30px;max-width:680px}.store-title h1{font:800 clamp(2rem,4vw,3.1rem) Manrope;margin:10px 0 5px;letter-spacing:-1px}.store-title p{margin:0;color:#e2f3eb}.store-meta{display:flex;gap:18px;flex-wrap:wrap;margin-top:15px;font-size:.88rem;color:#e8f6ef}.store-layout{display:grid;grid-template-columns:minmax(0,1fr) 310px;gap:22px;align-items:start}.store-main{min-width:0}.store-sidebar{display:grid;gap:0}.side-detail{display:grid;gap:3px;padding:11px 0;border-top:1px solid var(--line)}.side-detail span{font-size:.78rem;color:var(--muted)}.side-detail strong{font-size:.92rem}.rating-big{font:800 2.2rem Manrope;color:var(--green)}.rating-big small{font-size:.9rem;color:var(--muted)}.product-card{padding:0;overflow:hidden}.product-photo-link{display:block}.product-card .productimg{height:190px;border-radius:0}.product-card-content{padding:17px}.product-detail-photo{height:430px;object-fit:cover}.review-card{margin:10px 0}.review-stars{color:#e59a28;margin-left:8px;letter-spacing:2px}\n@media(max-width:850px){.hero-smart{grid-template-columns:1fr}.hero-art{min-height:210px}.hero-photo-main{height:205px}.discover-tools{align-items:stretch;flex-direction:column}.discover-tools .searchbar{max-width:none}.store-layout{grid-template-columns:1fr}.store-sidebar{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}}\n@media(max-width:600px){.hero-smart{gap:8px}.hero-art{min-height:185px}.hero-photo-main{height:175px;width:80%}.discover-tools{padding:15px}.store-hero{height:285px;border-radius:18px}.store-title{left:20px;right:18px;bottom:20px}.store-meta{gap:9px;font-size:.78rem}.store-sidebar{grid-template-columns:1fr}.product-detail-photo{height:300px}}\n\n  \n    /* Seller workspace: persistent vertical navigation on desktop, compact stack on mobile. */\n    .dashboard-layout{display:grid;grid-template-columns:232px minmax(0,1fr);gap:22px;align-items:start;margin-top:24px}\n    .dashboard-tabs{position:sticky;top:96px;display:flex;flex-direction:column;gap:6px;padding:14px;background:#fff;border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}\n    .dashboard-tabs-title{padding:7px 10px 10px;color:var(--muted);font-size:.72rem;font-weight:800;letter-spacing:.11em}\n    .dashboard-tab{display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:11px;color:#43584e;font-size:.91rem;font-weight:700;transition:background .15s,color .15s}\n    .dashboard-tab:hover,.dashboard-tab.active{background:var(--mint);color:var(--green)}\n    .dashboard-tab.active{box-shadow:inset 3px 0 0 var(--green)}\n    .dashboard-main{min-width:0}.dashboard-main>.stats{margin-top:0}.dashboard-main>.section:first-child{margin-top:24px}\n    @media(max-width:850px){.dashboard-layout{grid-template-columns:1fr;gap:14px}.dashboard-tabs{position:static;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:5px}.dashboard-tabs-title{grid-column:1/-1}.dashboard-tab{padding:10px;font-size:.85rem}}\n    @media(max-width:420px){.dashboard-tabs{grid-template-columns:1fr 1fr}.dashboard-tab{gap:8px;padding:9px 8px;font-size:.8rem}}\n\n  </style>\n  {% block head %}{% endblock %}\n</head>\n<body>\n<header class="nav"><div class="wrap navin">\n  <a class="brand" href="{{ url_for(\'home\') }}">Biashara<span>Buddy</span></a>\n  <nav class="links">\n    <a href="{{ url_for(\'home\') }}">Explore</a><a href="{{ url_for(\'discover\') }}">Products</a><a href="{{ url_for(\'cart_view\') }}">Cart{% if session.get(\'cart\') %} ({{ session.get(\'cart\')|length }}){% endif %}</a><a href="{{ url_for(\'ideas\') }}">Business ideas</a><a href="{{ url_for(\'navigation_guide\') }}">Guide</a><a href="{{ url_for(\'business_assistant\') }}">Business coach</a>{% if session.get(\'customer_account_id\') %}<a href="{{ url_for(\'customer_account\') }}">My orders</a>{% else %}<a href="{{ url_for(\'customer_login\') }}">Customer sign in</a>{% endif %}\n    {% if current_user %}\n      <a href="{{ url_for(\'seller_dashboard\') }}">My dashboard</a>\n      {% if current_user.role == \'admin\' %}<a href="{{ url_for(\'admin_dashboard\') }}">Admin</a><a href="{{ url_for(\'admin_analytics\') }}">Analytics centre</a>{% endif %}\n      <form method="post" action="{{ url_for(\'logout\') }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn line small" type="submit">Log out</button></form>\n    {% else %}<a href="{{ url_for(\'login\') }}">Log in</a><a class="btn small" href="{{ url_for(\'register\') }}">Open a shop</a>{% endif %}\n  </nav>\n</div></header>\n<main><div class="wrap">\n  {% with messages = get_flashed_messages(with_categories=true) %}{% if messages %}<div style="margin-bottom:18px">{% for category,message in messages %}<div class="flash {{ category }}">{{ message }}</div>{% endfor %}</div>{% endif %}{% endwith %}\n  {% block content %}{% endblock %}\n</div></main>\n<footer class="footer"><div class="wrap row"><div><strong>Biashara Buddy</strong><div class="smallmuted" style="color:#b5cfc2">A friendly home for local Kenyan businesses.</div></div><div class="smallmuted" style="color:#b5cfc2">Built for discovery, orders and better business records.</div></div></footer>\n{% block scripts %}{% endblock %}\n</body></html>', 'product_form.html': '{% extends "base.html" %}{% block title %}{{ \'Edit product\' if product else \'Add product\' }} | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>{{ \'Edit product\' if product else \'Add a product or service\' }}</h1><p>Keep your price, stock and description accurate.</p></div><div class="panel" style="max-width:760px"><form method="post" enctype="multipart/form-data"><div class="field"><label>Name</label><input name="name" required maxlength="120" value="{{ product.name if product else \'\' }}"></div><div class="field"><label>Description</label><textarea name="description">{{ product.description if product else \'\' }}</textarea></div><div class="two"><div class="field"><label>Selling price (KSh)</label><input type="number" name="price" min="0" required value="{{ product.price if product else 0 }}"></div><div class="field"><label>Current stock</label><input type="number" name="stock" min="0" required value="{{ product.stock if product else 0 }}"></div><div class="field"><label>Cost price (KSh)</label><input type="number" name="cost_price" min="0" value="{{ product.cost_price if product else 0 }}"></div><div class="field"><label>Reorder alert level</label><input type="number" name="reorder_level" min="0" value="{{ product.reorder_level if product else 5 }}"></div></div><div class="field"><label>SKU (optional)</label><input name="sku" maxlength="50" value="{{ product.sku if product else \'\' }}"></div><div class="field"><label>Product photo (optional — a category photo appears automatically if you skip this)</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp"></div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Save product</button><a class="btn line" href="{{ url_for(\'seller_dashboard\') }}">Cancel</a></form></div>{% endblock %}', 'admin.html': '{% extends "base.html" %}{% block title %}Admin dashboard | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Platform administration</h1><p>Overview of shops, users, products and orders.</p><a class="btn" href="{{ url_for(\'admin_analytics\') }}">Open analytics centre →</a></div><div class="stats"><div class="stat"><strong>{{ stats.users }}</strong><span>Users</span></div><div class="stat"><strong>{{ stats.shops }}</strong><span>Shops</span></div><div class="stat"><strong>{{ stats.products }}</strong><span>Active products</span></div><div class="stat"><strong>{{ stats.orders }}</strong><span>Orders</span></div></div><div class="panel" style="margin-top:16px"><strong>Recorded order value:</strong> {{ money(stats.revenue) }} <span class="smallmuted">(not verified cash received)</span></div><section class="section"><h2>Shops</h2><div class="tablewrap"><table><thead><tr><th>Shop</th><th>Owner</th><th>Category</th><th>Location</th><th>Created</th></tr></thead><tbody>{% for s in shops %}<tr><td>{{ s.name }}</td><td>{{ s.owner_name }}</td><td>{{ s.category }}</td><td>{{ s.location }}</td><td>{{ s.created_at }}</td></tr>{% else %}<tr><td colspan="5">No shops yet.</td></tr>{% endfor %}</tbody></table></div></section><section class="section"><h2>Subscription requests</h2><div class="tablewrap"><table><thead><tr><th>Shop</th><th>Plan</th><th>Amount</th><th>Status</th><th>Activate after verification</th></tr></thead><tbody>{% for s in subscriptions %}<tr><td>{{ s.shop_name }}</td><td>{{ s.plan }}</td><td>{{ money(s.amount) }}</td><td>{{ s.status }}</td><td>{% if s.status != \'Active\' %}<form method="post" action="{{ url_for(\'activate_subscription\',subscription_id=s.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><input name="payment_reference" placeholder="Verified reference" required><button class="btn small" type="submit">Activate</button></form>{% else %}Active{% endif %}</td></tr>{% else %}<tr><td colspan="5">No subscriptions.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'confirmation.html': '{% extends "base.html" %}{% block title %}Order received | Biashara Buddy{% endblock %}{% block content %}<div class="panel" style="max-width:650px;margin:35px auto;text-align:center"><div style="font-size:3rem">✓</div><span class="tag">ORDER RECEIVED</span><h1 style="font:800 2rem Manrope">Thank you, {{ order.customer_name }}!</h1><p>Your order <strong>#{{ order.id }}</strong> has been received by {{ order.shop_name }}. The seller will contact you to confirm the details.</p><div class="price">{{ money(order.total) }}</div><p class="muted">Status: {{ order.status }} · Payment: {{ order.payment_status }}</p><a class="btn" href="{{ url_for(\'home\') }}">Continue exploring</a></div>{% endblock %}', 'assistant.html': '{% extends "base.html" %}{% block title %}Business coach | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><span class="tag">BIASHARA BUDDY COACH</span><h1>Practical help for your business</h1><p>Ask about business ideas, pricing, marketing, stock management and customer care.</p></div><div class="panel" style="max-width:820px;margin:auto"><div id="chat" class="stack" aria-live="polite" style="min-height:240px;max-height:480px;overflow:auto;margin-bottom:18px"><div class="card"><strong>Biashara Buddy Coach</strong><p>Hello! What business challenge would you like help with today?</p></div></div><form id="askform"><div class="field"><label for="message">Your question</label><textarea id="message" maxlength="1800" required placeholder="For example: How can I price my products?"></textarea></div><button class="btn" id="send" type="submit">Send question</button><span class="smallmuted" style="margin-left:10px">{{ \'AI assistance is configured.\' if ai_enabled else \'Local business knowledge mode is available.\' }}</span></form></div>{% endblock %}\n{% block scripts %}<script>\nconst form=document.getElementById(\'askform\'), chat=document.getElementById(\'chat\'), box=document.getElementById(\'message\'), btn=document.getElementById(\'send\');let history=[];\nfunction bubble(who,text){const d=document.createElement(\'div\');d.className=\'card\';const b=document.createElement(\'strong\');b.textContent=who;const p=document.createElement(\'p\');p.style.whiteSpace=\'pre-wrap\';p.textContent=text;d.append(b,p);chat.append(d);chat.scrollTop=chat.scrollHeight;}\nform.addEventListener(\'submit\',async e=>{e.preventDefault();const message=box.value.trim();if(!message)return;bubble(\'You\',message);history.push({role:\'user\',content:message});box.value=\'\';btn.disabled=true;btn.textContent=\'Thinking...\';try{const r=await fetch(\'{{ url_for("assistant_api") }}\',{method:\'POST\',headers:{\'Content-Type\':\'application/json\',\'X-CSRF-Token\':\'{{ csrf() }}\'},body:JSON.stringify({message,history:history.slice(-8)})});const data=await r.json();if(!r.ok)throw new Error(data.error||\'Could not get a response.\');bubble(\'Biashara Buddy Coach\',data.answer);history.push({role:\'assistant\',content:data.answer});}catch(err){bubble(\'Notice\',err.message);}finally{btn.disabled=false;btn.textContent=\'Send question\';}});\n</script>{% endblock %}', 'error.html': '{% extends "base.html" %}{% block title %}{{ code }} | Biashara Buddy{% endblock %}{% block content %}<div class="panel" style="max-width:650px;margin:45px auto;text-align:center"><span class="tag">ERROR {{ code }}</span><h1 style="font:800 2rem Manrope">{{ message }}</h1><p class="muted">The page may have moved, or you may not have permission to view it.</p><a class="btn" href="{{ url_for(\'home\') }}">Back to homepage</a></div>{% endblock %}', 'ideas.html': '{% extends "base.html" %}{% block title %}Business ideas | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Business ideas to test</h1><p>Start small, validate demand and track the costs before scaling.</p></div><div class="grid">{% for idea in ideas %}<article class="card"><span class="tag">{{ idea.category }}</span><h3 style="margin-top:12px">{{ idea.name }}</h3><p>{{ idea.test }}</p></article>{% endfor %}</div>{% endblock %}', 'seller.html': '{% extends "base.html" %}{% block title %}{{ shop.name }} dashboard | Biashara Buddy</div></div>\n{% endblock %}{% block content %}\n<div class="dashboard-hero"><div><span class="tag" style="background:rgba(255,255,255,.15);color:#e8fff3">SELLER WORKSPACE</span><h1 style="margin:10px 0 0;font:800 1.8rem Manrope">Welcome to {{ shop.name }}</h1><p>Your business snapshot and next steps, all in one place.</p></div><a class="btn" href="{{ url_for(\'product_form\') }}">＋ Add a product</a></div>\n<div class="stats">\n  <div class="stat"><strong>{{ money(total_revenue) }}</strong><span>Recorded order value · not profit</span></div>\n  <div class="stat"><strong>{{ order_count }}</strong><span>Total orders</span></div>\n  <div class="stat"><strong>{{ pending_orders }}</strong><span>Orders needing attention</span></div>\n  <div class="stat"><strong>{{ low_stock_count }}</strong><span>Low-stock products</span></div>\n</div>\n<section class="section"><div class="sectionhead"><div><span class="tag">SMART CHECK-IN</span><h2 style="margin:9px 0 0">Your business insights</h2></div><span class="smallmuted">Based on your current shop records</span></div>\n<div class="insight-grid">{% for item in insights %}<article class="insight {{ item.kind }}"><div class="insight-icon">{{ item.icon }}</div><div><strong>{{ item.title }}</strong><p>{{ item.text }}</p></div></article>{% endfor %}</div></section>\n<div class="dashboard-layout">\n<aside class="dashboard-tabs" aria-label="Seller dashboard navigation">\n  <div class="dashboard-tabs-title">WORKSPACE MENU</div>\n  <a class="dashboard-tab active" href="{{ url_for(\'seller_dashboard\') }}">▦ <span>Overview</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'seller_analytics\') }}">▥ <span>Sales analytics</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'edit_shop\') }}">✎ <span>Edit shop</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'inventory_dashboard\') }}">▤ <span>Inventory</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'loyalty_dashboard\') }}">♡ <span>Loyalty</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'seller_notifications\') }}">♧ <span>Notifications</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'seller_subscription\') }}">☆ <span>Subscription</span></a>\n  <a class="dashboard-tab" href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">↗ <span>View storefront</span></a>\n</aside>\n<div class="dashboard-main">\n<section class="section"><div class="sectionhead"><div><h2>Product performance</h2><p class="muted">Keep prices and available quantities up to date.</p></div><a class="btn small" href="{{ url_for(\'product_form\') }}">Add product</a></div>\n{% if products %}<div class="tablewrap"><table><thead><tr><th>Product</th><th>Price</th><th>Stock status</th><th>Actions</th></tr></thead><tbody>{% for p in products %}<tr><td><strong>{{ p.name }}</strong> {% if not p.active %}<span class="badge">Hidden</span>{% endif %}<div class="smallmuted">{{ p.sku or \'No SKU assigned\' }}</div></td><td>{{ money(p.price) }}</td><td>{{ p.stock }} available {% if p.stock <= p.reorder_level %}<span class="badge" style="background:#fff3dc;color:#8a5a0a">Reorder soon</span>{% else %}<span class="badge" style="background:#e7f8ef;color:#087653">In stock</span>{% endif %}<div class="progress-track" style="max-width:130px;margin-top:7px"><span style="width:{{ [100, (p.stock / (p.reorder_level * 3 if p.reorder_level else 15) * 100)|int]|min }}%"></span></div></td><td><a class="btn line small" href="{{ url_for(\'product_form\',product_id=p.id) }}">Edit</a> <form style="display:inline" method="post" action="{{ url_for(\'delete_product\',product_id=p.id) }}" onsubmit="return confirm(\'Remove this product from the storefront?\')"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn warn small" type="submit">Remove</button></form></td></tr>{% endfor %}</tbody></table></div>{% else %}<div class="empty"><h3>Your storefront is ready for its first product</h3><p>Add a product or service with a clear photo, price and description.</p><a class="btn" href="{{ url_for(\'product_form\') }}">Add your first product</a></div>{% endif %}</section>\n<section class="section" id="orders"><div class="sectionhead"><div><h2>Recent orders</h2><p class="muted">{{ completed_orders }} completed order(s) so far.</p></div><span class="badge">{{ pending_orders }} active</span></div>{% if orders %}<div class="tablewrap"><table><thead><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th><th>Update</th></tr></thead><tbody>{% for o in orders %}<tr><td><strong>#{{ o.id }}</strong><div class="smallmuted">{{ o.created_at }}</div></td><td>{{ o.customer_name }}<div class="smallmuted">{{ o.customer_phone }}</div></td><td>{{ money(o.total) }}</td><td><span class="badge">{{ o.status }}</span></td><td><form method="post" action="{{ url_for(\'update_order\',order_id=o.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><select name="status">{% for status in [\'Pending\',\'Confirmed\',\'Preparing\',\'Ready\',\'Completed\',\'Cancelled\'] %}<option {% if o.status==status %}selected{% endif %}>{{ status }}</option>{% endfor %}</select><button class="btn small" style="margin-top:6px" type="submit">Update status</button></form></td></tr>{% endfor %}</tbody></table></div>{% else %}<div class="empty">No orders yet. Share your shop link to help customers find your products.</div>{% endif %}</section>\n{% endblock %}', 'loyalty.html': '{% extends "base.html" %}{% block title %}Customer loyalty | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Customer loyalty</h1><p>Points are awarded at one point per KSh 100 when an order is completed.</p></div><div class="stat" style="max-width:250px;margin-bottom:20px"><strong>{{ total_points }}</strong><span>Total customer points</span></div><div class="tablewrap"><table><thead><tr><th>Customer</th><th>Phone</th><th>Points</th><th>SMS opt-in</th></tr></thead><tbody>{% for c in customers %}<tr><td>{{ c.name }}</td><td>{{ c.phone }}</td><td>{{ c.points }}</td><td>{{ \'Yes\' if c.sms_opt_in else \'No\' }}</td></tr>{% else %}<tr><td colspan="4">No customers recorded yet.</td></tr>{% endfor %}</tbody></table></div><p class="smallmuted">Reward redemption is not automated. Publish clear reward terms before offering rewards.</p>{% endblock %}', 'auth.html': '{% extends "base.html" %}{% block title %}{{ \'Create account\' if mode == \'register\' else \'Log in\' }} | Biashara Buddy{% endblock %}\n{% block content %}<div style="max-width:520px;margin:25px auto"><div class="panel"><span class="tag">YOUR BUSINESS, ONLINE</span><h1 style="font:800 1.8rem Manrope">{{ \'Create your account\' if mode == \'register\' else \'Welcome back\' }}</h1><p class="muted">{{ \'Start setting up your shop in a few steps.\' if mode == \'register\' else \'Log in to manage your shop and orders.\' }}</p>\n<form method="post">{% if mode == \'register\' %}<div class="field"><label>Your name</label><input name="name" required maxlength="80" autocomplete="name"></div>{% endif %}<div class="field"><label>Email address</label><input type="email" name="email" required autocomplete="email"></div><div class="field"><label>Password</label><input type="password" name="password" required minlength="10" autocomplete="{{ \'new-password\' if mode == \'register\' else \'current-password\' }}">{% if mode == \'register\' %}<div class="smallmuted">Use at least 10 characters.</div>{% endif %}</div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" style="width:100%" type="submit">{{ \'Create account\' if mode == \'register\' else \'Log in\' }}</button></form><p class="smallmuted" style="margin-top:18px">{% if mode == \'register\' %}Already registered? <a href="{{ url_for(\'login\') }}">Log in</a>{% else %}New to Biashara Buddy? <a href="{{ url_for(\'register\') }}">Create an account</a>{% endif %}</p></div></div>{% endblock %}', 'guide.html': '{% extends "base.html" %}{% block title %}Getting started guide | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Make the most of Biashara Buddy</h1><p>A simple guide for customers and sellers.</p></div><div class="grid"><div class="card"><span class="tag">01 · Customers</span><h3>Discover a shop</h3><p>Search by shop name, category, product or location. Open a storefront to review products and contact details.</p></div><div class="card"><span class="tag">02 · Orders</span><h3>Place an order</h3><p>Choose a product, provide a contact number and delivery or collection details. The seller will confirm the order.</p></div><div class="card"><span class="tag">03 · Sellers</span><h3>Set up your shop</h3><p>Create an account, add your shop details, list products and keep stock quantities up to date.</p></div><div class="card"><span class="tag">04 · Management</span><h3>Manage operations</h3><p>Use the seller dashboard for orders, inventory, customer loyalty, notification history and plan requests.</p></div><div class="card"><span class="tag">05 · Safety</span><h3>Confirm payments safely</h3><p>Never rely only on a screenshot or message as proof of payment. Verify payments using your trusted payment channel.</p></div><div class="card"><span class="tag">06 · Help</span><h3>Business coach</h3><p>Ask the business coach about pricing, stock, customer service, marketing and business planning.</p><a class="btn alt" href="{{ url_for(\'business_assistant\') }}">Open business coach</a></div></div>{% endblock %}', 'product.html': '{% extends "base.html" %}{% block title %}{{ product.name }} | Biashara Buddy{% endblock %}{% block content %}<div class="two"><div><img class="productimg product-detail-photo" src="{{ product_photo(product) }}" alt="{{ product.name }}" loading="eager"></div><div class="panel"><span class="tag">{{ product.shop_name }}</span><h1 style="font:800 2rem Manrope">{{ product.name }}</h1><div class="price">{{ money(product.price) }}</div><p>{{ product.description }}</p><p class="muted">{{ product.stock }} available</p><a class="btn" href="{{ url_for(\'checkout\',product_id=product.id) }}">Order now</a><p><a href="{{ url_for(\'shop_detail\',shop_id=product.shop_id) }}">Back to shop</a></p></div></div><section class="section"><div class="sectionhead"><h2>You may also like</h2><span class="smallmuted">Similar picks from local shops</span></div><div class="grid">{% for p in recommendations %}<article class="card"><img class="productimg" src="{{ product_photo(p, p.category) }}" alt="{{ p.name }}" loading="lazy"><span class="tag">{{ p.category }}</span><h3><a href="{{ url_for(\'product_detail\',product_id=p.id) }}">{{ p.name }}</a></h3><p class="smallmuted">{{ p.shop_name }} · {{ p.location }}</p><div class="row"><strong class="price">{{ money(p.price) }}</strong><a class="btn small" href="{{ url_for(\'product_detail\',product_id=p.id) }}">View</a></div></article>{% else %}<p class="muted">More recommendations will appear as the marketplace grows.</p>{% endfor %}</div></section>{% endblock %}', 'subscription.html': '{% extends "base.html" %}{% block title %}Seller plans | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Choose your seller plan</h1><p>Paid plans stay pending until an administrator verifies payment.</p></div>{% if current %}<div class="panel" style="margin-bottom:20px"><strong>Current request:</strong> {{ current.plan }} · {{ current.status }} · {{ money(current.amount) }}</div>{% endif %}<div class="grid">{% for name,plan in plans.items() %}<div class="card"><span class="tag">{{ name }}</span><h2 class="price">{{ money(plan.amount) }}{% if plan.amount %}<span class="smallmuted"> / year</span>{% endif %}</h2><p>{{ plan.features }}</p><form method="post"><input type="hidden" name="_csrf" value="{{ csrf() }}"><input type="hidden" name="plan" value="{{ name }}"><button class="btn" type="submit">Choose {{ name }}</button></form></div>{% endfor %}</div><section class="section"><h2>Plan history</h2><div class="tablewrap"><table><thead><tr><th>Plan</th><th>Amount</th><th>Status</th><th>Created</th></tr></thead><tbody>{% for h in history %}<tr><td>{{ h.plan }}</td><td>{{ money(h.amount) }}</td><td>{{ h.status }}</td><td>{{ h.created_at }}</td></tr>{% else %}<tr><td colspan="4">No plan history.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'shop_form.html': '{% extends "base.html" %}{% block title %}{{ \'Edit shop\' if shop else \'Set up shop\' }} | Biashara Buddy{% endblock %}\n{% block content %}<div class="pagehead"><h1>{{ \'Edit your shop\' if shop else \'Set up your shop\' }}</h1><p>Tell customers what you offer and how to reach you.</p></div><div class="panel" style="max-width:760px"><form method="post" enctype="multipart/form-data"><div class="field"><label>Shop name</label><input name="name" required minlength="2" value="{{ shop.name if shop else \'\' }}"></div><div class="two"><div class="field"><label>Category</label><select name="category" required>{% for c in categories %}<option value="{{ c }}" {% if shop and shop.category == c %}selected{% endif %}>{{ c }}</option>{% endfor %}</select></div><div class="field"><label>Location</label><input name="location" required value="{{ shop.location if shop else \'\' }}" placeholder="e.g. Juja, Kiambu County"></div></div><div class="field"><label>Description</label><textarea name="description" placeholder="Describe your shop and what customers can find...">{{ shop.description if shop else \'\' }}</textarea></div><div class="two"><div class="field"><label>WhatsApp / phone number</label><input name="whatsapp" required value="{{ shop.whatsapp if shop else \'\' }}" placeholder="0712345678"></div><div class="field"><label>M-Pesa Till / Paybill (optional)</label><input name="mpesa_till" value="{{ shop.mpesa_till if shop else \'\' }}"></div></div><div class="field"><label>Shop cover photo (optional — a category photo appears automatically if you skip this)</label><input type="file" name="image" accept=".png,.jpg,.jpeg,.webp"></div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Save shop</button></form></div>{% endblock %}', 'inventory.html': '{% extends "base.html" %}{% block title %}Inventory | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Inventory management</h1><p>{{ shop.name }} · Review stock levels and record adjustments.</p></div><div class="two"><div class="panel"><h2>Adjust stock</h2><form method="post"><div class="field"><label>Product</label><select name="product_id" required>{% for p in products %}<option value="{{ p.id }}">{{ p.name }} ({{ p.stock }} in stock)</option>{% endfor %}</select></div><div class="field"><label>Quantity change (+ to add, − to remove)</label><input type="number" name="quantity_change" required></div><div class="field"><label>Reason</label><input name="reason" value="Stock adjustment" maxlength="80"></div><div class="field"><label>Note</label><input name="note" maxlength="200"></div><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Save adjustment</button></form></div><div class="panel"><h2>Stock overview</h2><p class="muted">Items at or below their reorder level are listed first.</p>{% for p in products %}<div class="row" style="padding:10px 0;border-bottom:1px solid var(--line)"><span>{{ p.name }}</span><strong>{{ p.stock }} {% if p.stock <= p.reorder_level %}<span class="badge">Reorder</span>{% endif %}</strong></div>{% else %}<p class="muted">No active products.</p>{% endfor %}</div></div><section class="section"><h2>Recent stock movements</h2><div class="tablewrap"><table><thead><tr><th>Product</th><th>Change</th><th>Reason</th><th>Note</th><th>Date</th></tr></thead><tbody>{% for m in movements %}<tr><td>{{ m.product_name }}</td><td>{{ \'%+d\'|format(m.quantity_change) }}</td><td>{{ m.reason }}</td><td>{{ m.note }}</td><td>{{ m.created_at }}</td></tr>{% else %}<tr><td colspan="5">No movements recorded.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'shop.html': '{% extends "base.html" %}{% block title %}{{ shop.name }} | Biashara Buddy{% endblock %}\n{% block content %}\n<div class="crumb"><a href="{{ url_for(\'home\') }}">Explore</a><span>›</span><span>{{ shop.name }}</span></div>\n<section class="store-hero"><img src="{{ shop_photo(shop) }}" alt="{{ shop.name }}" class="store-cover"><div class="store-overlay"></div><div class="store-title"><span class="tag">{{ shop.category }}</span><h1>{{ shop.name }}</h1><p>⌖ {{ shop.location }}</p><div class="store-meta"><span>★ {{ rating[0] if rating[0] else \'New shop\' }}{% if rating[0] %} / 5{% endif %}</span><span>{{ rating[1] }} reviews</span><span>{{ products|length }} products & services</span></div></div></section>\n<div class="store-layout section"><main class="store-main"><div class="sectionhead"><div><span class="tag">SHOP COLLECTION</span><h2 style="margin:8px 0 0">Products and services</h2></div><span class="smallmuted">Browse what\'s available</span></div>\n{% if products %}<div class="grid">{% for p in products %}<article class="card product-card"><a href="{{ url_for(\'product_detail\',product_id=p.id) }}" class="product-photo-link"><img class="productimg" src="{{ product_photo(p, shop.category) }}" alt="{{ p.name }}" loading="lazy"></a><div class="product-card-content"><h3><a href="{{ url_for(\'product_detail\',product_id=p.id) }}">{{ p.name }}</a></h3><p class="smallmuted">{{ p.description|truncate(90) }}</p><div class="row"><span class="price">{{ money(p.price) }}</span><span class="badge">{{ p.stock }} available</span></div><a class="btn" style="margin-top:14px;width:100%" href="{{ url_for(\'checkout\',product_id=p.id) }}">Order now →</a></div></article>{% endfor %}</div>{% else %}<div class="empty">This shop hasn\'t listed any products or services yet.</div>{% endif %}</main>\n<aside class="store-sidebar"><div class="panel"><span class="tag">ABOUT THE BUSINESS</span><h3 style="margin-top:12px">{{ shop.name }}</h3><p>{{ shop.description }}</p><div class="side-detail"><span>Location</span><strong>{{ shop.location }}</strong></div><div class="side-detail"><span>Shop owner</span><strong>{{ shop.owner_name }}</strong></div>{% if shop.whatsapp %}<a class="btn" style="width:100%;margin-top:15px" target="_blank" rel="noopener" href="https://wa.me/{{ shop.whatsapp }}">Chat on WhatsApp ↗</a>{% endif %}<a class="btn line" style="width:100%;margin-top:9px" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query={{ shop.location|urlencode }}">Get directions</a></div>\n<div class="panel" style="margin-top:16px"><h3>Customer rating</h3><div class="rating-big">{{ rating[0] if rating[0] else \'—\' }}<small>/ 5</small></div><p class="smallmuted">Based on {{ rating[1] }} customer review(s)</p></div></aside></div>\n<section class="section" id="reviews"><div class="two"><div><span class="tag">COMMUNITY FEEDBACK</span><h2 style="margin:9px 0">Customer reviews</h2>{% for r in reviews %}<div class="card review-card"><strong>{{ r.customer_name }}</strong><span class="review-stars">{{ \'★\' * r.stars }}</span><p>{{ r.comment }}</p></div>{% else %}<p class="muted">No reviews yet. Be the first to share your experience.</p>{% endfor %}</div><div class="panel"><h3>Leave a review</h3><form method="post" action="{{ url_for(\'add_review\',shop_id=shop.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><div class="field"><label>Your name</label><input name="customer_name" required maxlength="80"></div><div class="field"><label>Rating</label><select name="stars">{% for n in range(5,0,-1) %}<option value="{{ n }}">{{ n }} star(s)</option>{% endfor %}</select></div><div class="field"><label>Comment</label><textarea name="comment" required maxlength="1000"></textarea></div><button class="btn" type="submit">Submit review</button></form></div></div></section>\n{% endblock %}', 'notifications.html': '{% extends "base.html" %}{% block title %}Notifications | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>SMS notification log</h1><p>Recent transactional SMS attempts for your shop.</p></div><div class="tablewrap"><table><thead><tr><th>Recipient</th><th>Category</th><th>Message</th><th>Status</th><th>Date</th></tr></thead><tbody>{% for n in logs %}<tr><td>{{ n.recipient }}</td><td>{{ n.category }}</td><td>{{ n.message }}</td><td><span class="badge">{{ n.status }}</span></td><td>{{ n.created_at }}</td></tr>{% else %}<tr><td colspan="5">No notifications recorded yet.</td></tr>{% endfor %}</tbody></table></div>{% endblock %}', 'customer_auth.html': '{% extends \'base.html\' %}{% block title %}{{ \'Create customer account\' if mode == \'register\' else \'Customer sign in\' }} | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><span class="tag">CUSTOMER ACCOUNT</span><h1>{{ \'Create your customer account\' if mode == \'register\' else \'Welcome back\' }}</h1><p>Keep your orders together and get relevant product suggestions.</p></div><div class="panel" style="max-width:560px"><form method="post"><input type="hidden" name="_csrf" value="{{ csrf() }}">{% if mode == \'register\' %}<div class="field"><label>Full name</label><input name="name" maxlength="80" required></div><div class="field"><label>Kenyan mobile number</label><input name="phone" placeholder="0712345678" required></div>{% endif %}<div class="field"><label>Email address</label><input type="email" name="email" autocomplete="email" required></div><div class="field"><label>Password</label><input type="password" name="password" minlength="10" autocomplete="{{ \'new-password\' if mode == \'register\' else \'current-password\' }}" required></div><button class="btn" type="submit">{{ \'Create account\' if mode == \'register\' else \'Sign in\' }}</button></form><p class="smallmuted" style="margin-top:18px">{% if mode == \'register\' %}Already registered? <a href="{{ url_for(\'customer_login\') }}">Sign in</a>{% else %}New here? <a href="{{ url_for(\'customer_register\') }}">Create an account</a>{% endif %}</p></div>{% endblock %}', 'customer_account.html': '{% extends \'base.html\' %}{% block title %}My orders | Biashara Buddy{% endblock %}{% block content %}<div class="dashboard-hero"><div><span class="tag" style="background:rgba(255,255,255,.15);color:#e8fff3">CUSTOMER SPACE</span><h1 style="font:800 1.8rem Manrope;margin:10px 0">Hello, {{ customer.name }}</h1><p>Your orders and personalised product picks in one place.</p></div><form method="post" action="{{ url_for(\'customer_logout\') }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn" type="submit">Sign out</button></form></div><section class="section"><div class="sectionhead"><h2>Recommended for you</h2><span class="smallmuted">Popular available listings</span></div><div class="grid">{% for p in recommendations %}<article class="card"><img class="productimg" src="{{ product_photo(p, p.category) }}" alt="{{ p.name }}" loading="lazy"><span class="tag">{{ p.category }}</span><h3><a href="{{ url_for(\'product_detail\',product_id=p.id) }}">{{ p.name }}</a></h3><p class="smallmuted">{{ p.shop_name }} · {{ p.location }}</p><div class="row"><strong class="price">{{ money(p.price) }}</strong><a class="btn small" href="{{ url_for(\'product_detail\',product_id=p.id) }}">View</a></div></article>{% else %}<div class="empty">No recommendations yet. Explore products to get started.</div>{% endfor %}</div></section><section class="section"><h2>Your order history</h2><div class="tablewrap"><table><thead><tr><th>Order</th><th>Shop</th><th>Items</th><th>Total</th><th>Status</th><th>Date</th></tr></thead><tbody>{% for o in orders %}<tr><td>#{{ o.id }}</td><td>{{ o.shop_name }}</td><td>{{ o.items_json }}</td><td>{{ money(o.total) }}</td><td><span class="badge">{{ o.status }}</span></td><td>{{ o.created_at[:10] }}</td></tr>{% else %}<tr><td colspan="6">No account-linked orders yet. Orders placed while signed in will appear here.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}', 'seller_analytics.html': '{% extends \'base.html\' %}{% block title %}Sales analytics | Biashara Buddy{% endblock %}{% block head %}<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>{% endblock %}{% block content %}<div class="pagehead"><span class="tag">SELLER INTELLIGENCE</span><h1>Sales analytics</h1><p>{{ shop.name }} · Rolling 30-day performance. Figures are recorded order values, not verified cash received or profit.</p></div><div class="stats"><div class="stat"><strong>{{ money(total_value) }}</strong><span>Recorded value · 30 days</span></div><div class="stat"><strong>{{ order_total }}</strong><span>Orders · 30 days</span></div><div class="stat"><strong>{{ completed }}</strong><span>Completed orders</span></div><div class="stat"><strong>{{ money(avg_order) }}</strong><span>Average order value</span></div></div><div class="two section"><div class="panel"><h2>Daily sales value</h2><canvas id="salesChart" height="130"></canvas></div><div class="panel"><h2>Daily order volume</h2><canvas id="ordersChart" height="130"></canvas></div></div><section class="section"><h2>Top products by recorded order quantity</h2><div class="tablewrap"><table><thead><tr><th>Product</th><th>Units ordered</th><th>Current stock</th></tr></thead><tbody>{% for p in top_products %}<tr><td>{{ p.name }}</td><td>{{ p.units }}</td><td>{{ p.stock }}</td></tr>{% else %}<tr><td colspan="3">No product order data yet.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}{% block scripts %}<script>const labels={{ labels|tojson }};const sales={{ sales_values|tojson }};const counts={{ order_values|tojson }};new Chart(document.getElementById(\'salesChart\'),{type:\'line\',data:{labels,datasets:[{label:\'KSh recorded order value\',data:sales,borderColor:\'#087653\',backgroundColor:\'rgba(8,118,83,.12)\',fill:true,tension:.35}]},options:{responsive:true,scales:{y:{beginAtZero:true}}}});new Chart(document.getElementById(\'ordersChart\'),{type:\'bar\',data:{labels,datasets:[{label:\'Orders\',data:counts,backgroundColor:\'#f0a33a\',borderRadius:6}]},options:{responsive:true,scales:{y:{beginAtZero:true}}}});</script>{% endblock %}', 'admin_analytics.html': '{% extends \'base.html\' %}{% block title %}Admin analytics centre | Biashara Buddy{% endblock %}{% block head %}<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>{% endblock %}{% block content %}<div class="pagehead"><span class="tag">PLATFORM CONTROL ROOM</span><h1>Admin analytics centre</h1><p>Platform-wide activity, marketplace performance and operational signals.</p></div><div class="stats"><div class="stat"><strong>{{ stats.users }}</strong><span>Seller accounts</span></div><div class="stat"><strong>{{ stats.customers }}</strong><span>Customer accounts</span></div><div class="stat"><strong>{{ stats.shops }}</strong><span>Active shops</span></div><div class="stat"><strong>{{ stats.orders }}</strong><span>Orders</span></div><div class="stat"><strong>{{ money(stats.revenue) }}</strong><span>Recorded order value · not verified cash</span></div><div class="stat"><strong>{{ stats.pending }}</strong><span>Orders needing attention</span></div></div><div class="two section"><div class="panel"><h2>Platform daily order value</h2><canvas id="adminSales" height="135"></canvas></div><div class="panel"><h2>Orders by status</h2><canvas id="statusChart" height="135"></canvas></div></div><div class="two section"><div class="panel"><h2>Marketplace categories</h2><canvas id="categoryChart" height="150"></canvas></div><div class="panel"><h2>Top shops by recorded order value</h2><div class="tablewrap"><table><thead><tr><th>Shop</th><th>Orders</th><th>Order value</th></tr></thead><tbody>{% for shop in top_shops %}<tr><td>{{ shop.name }}</td><td>{{ shop.orders }}</td><td>{{ money(shop.value) }}</td></tr>{% else %}<tr><td colspan="3">No sales data yet.</td></tr>{% endfor %}</tbody></table></div></div></div><section class="section"><h2>Recent platform activity</h2><div class="tablewrap"><table><thead><tr><th>Order</th><th>Shop</th><th>Customer</th><th>Total</th><th>Status</th><th>Date</th></tr></thead><tbody>{% for o in recent_orders %}<tr><td>#{{ o.id }}</td><td>{{ o.shop_name }}</td><td>{{ o.customer_name }}</td><td>{{ money(o.total) }}</td><td>{{ o.status }}</td><td>{{ o.created_at[:10] }}</td></tr>{% else %}<tr><td colspan="6">No orders yet.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}{% block scripts %}<script>const labels={{ labels|tojson }};new Chart(document.getElementById(\'adminSales\'),{type:\'line\',data:{labels,datasets:[{label:\'KSh order value\',data:{{ sales_values|tojson }},borderColor:\'#087653\',backgroundColor:\'rgba(8,118,83,.12)\',fill:true,tension:.3}]},options:{responsive:true,scales:{y:{beginAtZero:true}}}});new Chart(document.getElementById(\'statusChart\'),{type:\'doughnut\',data:{labels:{{ status_labels|tojson }},datasets:[{data:{{ status_values|tojson }},backgroundColor:[\'#0d6b50\',\'#f0a33a\',\'#4f8fbd\',\'#a77ac2\',\'#d36b62\',\'#9aa9a1\']}]},options:{responsive:true}});new Chart(document.getElementById(\'categoryChart\'),{type:\'bar\',data:{labels:{{ category_labels|tojson }},datasets:[{label:\'Active shops\',data:{{ category_values|tojson }},backgroundColor:\'#138765\',borderRadius:6}]},options:{indexAxis:\'y\',responsive:true,scales:{x:{beginAtZero:true}}}});</script>{% endblock %}'}
EMBEDDED_TEMPLATES["business_dashboard.html"] = '{% extends "base.html" %}{% block title %}Business dashboard | Biashara Buddy{% endblock %}{% block head %}<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>{% endblock %}{% block content %}\n<div class="dashboard-hero"><div><span class="tag">BUSINESS OWNER CONTROL CENTRE</span><h1>{{ shop.name }} dashboard</h1><p>Track sales, orders, customers, stock and spending.</p></div><a class="btn" href="{{ url_for(\'product_form\') }}">＋ Add product</a> <a class="btn alt" href="{{ url_for(\'seller_expenses\') }}">＋ Record expense</a></div>\n<div class="stats"><div class="stat"><strong>{{ money(metrics.today_sales) }}</strong><span>Today\'s recorded order value</span></div><div class="stat"><strong>{{ money(metrics.month_sales) }}</strong><span>This month\'s order value</span></div><div class="stat"><strong>{{ metrics.month_orders }}</strong><span>Orders this month</span></div><div class="stat"><strong>{{ metrics.pending }}</strong><span>Orders needing attention</span></div><div class="stat"><strong>{{ money(metrics.month_expenses) }}</strong><span>Expenses this month</span></div><div class="stat"><strong>{{ metrics.low_stock }}</strong><span>Low-stock products</span></div></div>\n<div class="chips"><a class="chip" href="{{ url_for(\'seller_analytics\') }}">Sales analytics</a><a class="chip" href="{{ url_for(\'export_seller_orders\') }}">Download orders CSV</a><a class="chip" href="{{ url_for(\'seller_expenses\') }}">Expenses & cashbook</a><a class="chip" href="{{ url_for(\'inventory_dashboard\') }}">Inventory</a><a class="chip" href="{{ url_for(\'seller_dashboard_legacy\') }}">Products & orders</a><a class="chip" href="{{ url_for(\'edit_shop\') }}">Edit shop</a><a class="chip" href="{{ url_for(\'shop_detail\',shop_id=shop.id) }}">View storefront</a></div>\n<div class="two section"><div class="panel"><h2>Sales trend · 30 days</h2><p class="smallmuted">Non-cancelled order value, not verified cash received.</p><canvas id="ownerSales" height="130"></canvas></div><div class="panel"><h2>Order status overview</h2><canvas id="ownerStatus" height="150"></canvas></div></div>\n<div class="two section"><div class="panel"><h2>Business snapshot</h2><div class="tablewrap"><table><tbody><tr><th>All-time order value</th><td>{{ money(metrics.all_sales) }}</td></tr><tr><th>Completed orders</th><td>{{ metrics.completed }}</td></tr><tr><th>Active customers</th><td>{{ metrics.customers }}</td></tr><tr><th>Active products</th><td>{{ metrics.products }}</td></tr><tr><th>All-time recorded expenses</th><td>{{ money(metrics.all_expenses) }}</td></tr><tr><th>Monthly order value less expenses*</th><td>{{ money(metrics.month_sales - metrics.month_expenses) }}</td></tr></tbody></table></div><p class="smallmuted">*Not net profit. Excludes cost of goods, unrecorded costs, taxes and other obligations.</p></div><div class="panel"><h2>Owner action list</h2>{% if alerts %}<ul>{% for alert in alerts %}<li>{{ alert }}</li>{% endfor %}</ul>{% else %}<p>Your current records look up to date.</p>{% endif %}<a class="btn small" href="{{ url_for(\'inventory_dashboard\') }}">Review stock</a></div></div>\n<div class="two section"><div class="panel"><h2>Best-selling products · 30 days</h2><table><thead><tr><th>Product</th><th>Units</th><th>Stock</th></tr></thead><tbody>{% for p in top_products %}<tr><td>{{ p.name }}</td><td>{{ p.units }}</td><td>{{ p.stock }}</td></tr>{% else %}<tr><td colspan="3">No product sales yet.</td></tr>{% endfor %}</tbody></table></div><div class="panel"><h2>Recent orders</h2><table><thead><tr><th>Order</th><th>Customer</th><th>Total</th><th>Status</th></tr></thead><tbody>{% for o in recent_orders %}<tr><td>#{{ o.id }}</td><td>{{ o.customer_name }}</td><td>{{ money(o.total) }}</td><td>{{ o.status }}</td></tr>{% else %}<tr><td colspan="4">No orders yet.</td></tr>{% endfor %}</tbody></table><a class="btn small" href="{{ url_for(\'seller_dashboard_legacy\') }}#orders">Manage orders</a></div></div>\n{% endblock %}{% block scripts %}<script>const ownerLabels={{ labels|tojson }};new Chart(document.getElementById(\'ownerSales\'),{type:\'line\',data:{labels:ownerLabels,datasets:[{label:\'KSh order value\',data:{{ sales_values|tojson }},borderColor:\'#087653\',backgroundColor:\'rgba(8,118,83,.12)\',fill:true,tension:.3}]},options:{responsive:true,scales:{y:{beginAtZero:true}}}});new Chart(document.getElementById(\'ownerStatus\'),{type:\'doughnut\',data:{labels:{{ status_labels|tojson }},datasets:[{data:{{ status_values|tojson }}}]},options:{responsive:true}});</script>{% endblock %}\n'
EMBEDDED_TEMPLATES["seller_expenses.html"] = '{% extends "base.html" %}{% block title %}Expenses & cashbook | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Expenses & cashbook</h1><p>Record business spending. Never enter bank passwords or M-Pesa PINs.</p></div><div class="stats"><div class="stat"><strong>{{ money(month_total) }}</strong><span>This month\'s expenses</span></div><div class="stat"><strong>{{ money(all_total) }}</strong><span>All-time expenses</span></div></div><div class="two section"><div class="panel"><h2>Record an expense</h2><form method="post"><input type="hidden" name="_csrf" value="{{ csrf() }}"><div class="field"><label>Description</label><input name="title" maxlength="100" required></div><div class="field"><label>Category</label><select name="category">{% for c in [\'Stock / supplies\',\'Transport\',\'Rent\',\'Utilities\',\'Marketing\',\'Packaging\',\'Wages\',\'Repairs\',\'Other\'] %}<option>{{ c }}</option>{% endfor %}</select></div><div class="field"><label>Amount (KSh)</label><input name="amount" type="number" min="1" max="100000000" required></div><div class="field"><label>Date</label><input name="expense_date" type="date" value="{{ today }}" required></div><div class="field"><label>Note</label><input name="note" maxlength="240"></div><button class="btn">Save expense</button></form></div><div class="panel"><h2>Good record-keeping</h2><p>Keep receipts, record spending promptly and separate business and personal funds. Order value is not the same as cash received or profit.</p></div></div><section class="section"><h2>Recent expenses</h2><div class="tablewrap"><table><thead><tr><th>Date</th><th>Description</th><th>Category</th><th>Note</th><th>Amount</th><th></th></tr></thead><tbody>{% for e in expenses %}<tr><td>{{ e.expense_date }}</td><td>{{ e.title }}</td><td>{{ e.category }}</td><td>{{ e.note or \'—\' }}</td><td>{{ money(e.amount) }}</td><td><form method="post" action="{{ url_for(\'delete_expense\',expense_id=e.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn warn small">Delete</button></form></td></tr>{% else %}<tr><td colspan="6">No expenses recorded yet.</td></tr>{% endfor %}</tbody></table></div></section>{% endblock %}\n'
EMBEDDED_TEMPLATES["owner_security.html"] = r'''{% extends "base.html" %}{% block title %}Owner security | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><span class="tag">PRIVATE OWNER SECURITY</span><h1>Protect your business dashboard</h1><p>Your shop and products remain public. Sales, orders, expenses, customers and management tools stay private to your account.</p></div><div class="two section"><div class="panel"><h2>{% if has_pin %}Change your dashboard PIN{% else %}Create your owner PIN{% endif %}</h2><form method="post"><input type="hidden" name="_csrf" value="{{ csrf() }}">{% if has_pin %}<div class="field"><label>Current owner PIN</label><input name="current_pin" inputmode="numeric" pattern="[0-9]{6,12}" minlength="6" maxlength="12" required autocomplete="off"></div>{% endif %}<div class="field"><label>Confirm your account password</label><input type="password" name="password" required autocomplete="current-password"></div><div class="field"><label>New PIN (6–12 digits)</label><input name="new_pin" type="password" inputmode="numeric" pattern="[0-9]{6,12}" minlength="6" maxlength="12" required autocomplete="new-password"></div><div class="field"><label>Confirm new PIN</label><input name="confirm_pin" type="password" inputmode="numeric" pattern="[0-9]{6,12}" minlength="6" maxlength="12" required autocomplete="new-password"></div><button class="btn">Save owner PIN</button></form><p class="smallmuted">Choose a PIN you do not use for M-Pesa, your phone or another account. Never share it.</p></div><div class="panel"><h2>How owner privacy works</h2><ul><li>Only your signed-in account can unlock your owner area.</li><li>Your PIN is stored as a secure password hash, not readable text.</li><li>Five incorrect PIN attempts trigger a 15-minute lockout.</li><li>Your public shop and active product listings remain visible to customers.</li><li>Changing your PIN requires your account password and, if already set, your current PIN.</li></ul><a class="btn alt" href="{{ url_for('shop_detail', shop_id=shop_id) if shop_id else url_for('home') }}">View public storefront</a></div></div>{% endblock %}'''
EMBEDDED_TEMPLATES["owner_unlock.html"] = r'''{% extends "base.html" %}{% block title %}Unlock owner dashboard | Biashara Buddy{% endblock %}{% block content %}<div class="authbox"><span class="tag">OWNER ACCESS</span><h1>Unlock your dashboard</h1><p>Enter your private owner PIN. Your public shop remains available to customers.</p><form method="post"><input type="hidden" name="_csrf" value="{{ csrf() }}"><div class="field"><label>Owner PIN</label><input type="password" name="pin" inputmode="numeric" pattern="[0-9]{6,12}" minlength="6" maxlength="12" required autofocus autocomplete="off"></div><button class="btn" style="width:100%">Unlock dashboard</button></form><p class="smallmuted"><a href="{{ url_for('owner_security') }}">Change your PIN using your account password and current PIN</a></p></div>{% endblock %}'''

# Marketplace expansion templates: customer cart, wishlist and delivery tracking.
EMBEDDED_TEMPLATES["cart.html"] = r"""{% extends 'base.html' %}{% block title %}Shopping cart | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>Your shopping cart</h1><p>Review products from local Kenyan businesses before placing your orders.</p></div>{% if items %}<div class="tablewrap"><table><thead><tr><th>Product</th><th>Shop</th><th>Price</th><th>Quantity</th><th>Subtotal</th><th></th></tr></thead><tbody>{% for item in items %}<tr><td><a href="{{ url_for('product_detail',product_id=item.product.id) }}">{{ item.product.name }}</a></td><td>{{ item.product.shop_name }}</td><td>{{ money(item.product.price) }}</td><td><form method="post" action="{{ url_for('cart_update',product_id=item.product.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><input type="number" name="quantity" min="1" max="100" value="{{ item.quantity }}" style="max-width:90px"><button class="btn small">Update</button></form></td><td>{{ money(item.subtotal) }}</td><td><form method="post" action="{{ url_for('cart_remove',product_id=item.product.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn warn small">Remove</button></form></td></tr>{% endfor %}</tbody></table></div><div class="panel section"><div class="row"><strong>Cart total</strong><strong class="price">{{ money(total) }}</strong></div><form method="post" action="{{ url_for('cart_checkout') }}" class="section"><input type="hidden" name="_csrf" value="{{ csrf() }}"><div class="two"><div class="field"><label>Full name</label><input name="customer_name" maxlength="80" required value="{{ customer.name if customer else '' }}"></div><div class="field"><label>Kenyan phone number</label><input name="customer_phone" required value="{{ customer.phone if customer else '' }}" placeholder="0712345678"></div></div><div class="field"><label>Delivery location</label><input name="delivery_location" maxlength="180" placeholder="Estate, town or collection point"></div><div class="field"><label>Payment preference</label><select name="payment_method"><option>Pay on collection</option><option>M-Pesa (seller confirms payment)</option><option>Cash on delivery</option></select></div><label><input type="checkbox" name="sms_opt_in" value="yes" style="width:auto"> I agree to receive order SMS updates</label><p class="smallmuted">A separate order is created for each shop in your cart. M-Pesa payments are not automatically verified in this version.</p><button class="btn">Place orders</button></form></div>{% else %}<div class="empty"><h2>Your cart is empty</h2><p>Explore public shops and add products to your cart.</p><a class="btn" href="{{ url_for('home') }}">Explore marketplace</a></div>{% endif %}{% endblock %}"""
EMBEDDED_TEMPLATES["wishlist.html"] = r"""{% extends 'base.html' %}{% block title %}My wishlist | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><h1>My wishlist</h1><p>Products you saved for later.</p></div><div class="grid">{% for p in products %}<article class="card"><img class="productimg" src="{{ product_photo(p,p.category) }}" alt="{{ p.name }}"><span class="tag">{{ p.category }}</span><h3><a href="{{ url_for('product_detail',product_id=p.id) }}">{{ p.name }}</a></h3><p class="smallmuted">{{ p.shop_name }}</p><div class="row"><strong class="price">{{ money(p.price) }}</strong><form method="post" action="{{ url_for('wishlist_toggle',product_id=p.id) }}"><input type="hidden" name="_csrf" value="{{ csrf() }}"><button class="btn warn small">Remove</button></form></div></article>{% else %}<div class="empty">Your wishlist is empty. Save products you may want to buy later.</div>{% endfor %}</div>{% endblock %}"""
EMBEDDED_TEMPLATES["tracking.html"] = r"""{% extends 'base.html' %}{% block title %}Track order #{{ order.id }} | Biashara Buddy{% endblock %}{% block content %}<div class="pagehead"><span class="tag">ORDER TRACKING</span><h1>Order #{{ order.id }}</h1><p>{{ order.shop_name }} · placed {{ order.created_at[:10] }}</p></div><div class="panel"><div class="stats"><div class="stat"><strong>{{ order.status }}</strong><span>Order status</span></div><div class="stat"><strong>{{ order.delivery_status }}</strong><span>Delivery status</span></div><div class="stat"><strong>{{ money(order.total) }}</strong><span>Order total</span></div><div class="stat"><strong>{{ order.payment_status }}</strong><span>Payment status</span></div></div><section class="section"><h2>Delivery details</h2><p><b>Courier:</b> {{ order.courier_name or 'Not assigned' }}</p><p><b>Tracking reference:</b> {{ order.tracking_reference or 'Not available yet' }}</p><p><b>Estimated delivery:</b> {{ order.estimated_delivery or 'To be confirmed by seller' }}</p><p><b>Delivery location:</b> {{ order.delivery_location or 'Collection / to be confirmed' }}</p></section><a class="btn alt" href="{{ url_for('customer_account') }}">Back to my account</a></div>{% endblock %}"""
# Improve product template with add-to-cart and wishlist actions.
EMBEDDED_TEMPLATES["product.html"] = EMBEDDED_TEMPLATES["product.html"].replace(
    "<a class=\"btn\" href=\"{{ url_for('checkout',product_id=product.id) }}\">Order now</a>",
    "<div class=\"row\" style=\"justify-content:flex-start;flex-wrap:wrap\"><a class=\"btn\" href=\"{{ url_for('checkout',product_id=product.id) }}\">Buy now</a><form method=\"post\" action=\"{{ url_for('cart_add',product_id=product.id) }}\"><input type=\"hidden\" name=\"_csrf\" value=\"{{ csrf() }}\"><input type=\"hidden\" name=\"quantity\" value=\"1\"><button class=\"btn alt\">Add to cart</button></form>{% if session.get('customer_account_id') %}<form method=\"post\" action=\"{{ url_for('wishlist_toggle',product_id=product.id) }}\"><input type=\"hidden\" name=\"_csrf\" value=\"{{ csrf() }}\"><button class=\"btn line\">♡ Save</button></form>{% endif %}</div>"
)
EMBEDDED_TEMPLATES["customer_account.html"] = EMBEDDED_TEMPLATES["customer_account.html"].replace(
    "<section class=\"section\"><h2>Your order history</h2>",
    "<div class=\"chips\"><a class=\"chip\" href=\"{{ url_for('wishlist') }}\">♡ My wishlist</a><a class=\"chip\" href=\"{{ url_for('cart_view') }}\">🛒 Shopping cart</a></div><section class=\"section\"><h2>Your order history</h2>"
)
EMBEDDED_TEMPLATES["customer_account.html"] = EMBEDDED_TEMPLATES["customer_account.html"].replace(
    "<td><span class=\"badge\">{{ o.status }}</span></td><td>{{ o.created_at[:10] }}</td>",
    "<td><span class=\"badge\">{{ o.status }}</span><div class=\"smallmuted\">{{ o.delivery_status }}</div></td><td>{{ o.created_at[:10] }}<div><a href=\"{{ url_for('order_tracking',order_id=o.id) }}\">Track</a></div></td>"
)
EMBEDDED_TEMPLATES["seller.html"] = EMBEDDED_TEMPLATES["seller.html"].replace(
    "<button class=\"btn small\" style=\"margin-top:6px\" type=\"submit\">Update status</button></form>",
    "<button class=\"btn small\" style=\"margin-top:6px\" type=\"submit\">Update status</button><details style=\"margin-top:8px\"><summary>Delivery details</summary><input name=\"courier_name\" maxlength=\"80\" placeholder=\"Courier / rider\" value=\"{{ o.courier_name }}\"><input name=\"tracking_reference\" maxlength=\"80\" placeholder=\"Tracking reference\" value=\"{{ o.tracking_reference }}\"><input name=\"estimated_delivery\" type=\"date\" value=\"{{ o.estimated_delivery }}\"><select name=\"delivery_status\">{% for ds in ['Not dispatched','Preparing','Dispatched','Out for delivery','Delivered','Collection ready'] %}<option {% if o.delivery_status==ds %}selected{% endif %}>{{ ds }}</option>{% endfor %}</select></details></form>"
)

# Remove duplicate seller-dashboard product-creation buttons. Keep one contextual
# action beside Product performance when products exist, and one empty-state
# action when the shop has no products yet.
EMBEDDED_TEMPLATES["seller.html"] = EMBEDDED_TEMPLATES["seller.html"].replace(
    """<a class="btn" href="{{ url_for('product_form') }}">＋ Add a product</a></div>""",
    '</div>'
)
EMBEDDED_TEMPLATES["seller.html"] = EMBEDDED_TEMPLATES["seller.html"].replace(
    """<a class="btn small" href="{{ url_for('product_form') }}">Add product</a>""",
    """{% if products %}<a class="btn small" href="{{ url_for('product_form') }}">Add product</a>{% endif %}"""
)


EMBEDDED_TEMPLATES["base.html"] = EMBEDDED_TEMPLATES["base.html"].replace(
    """<a href="{{ url_for('home') }}">Explore</a><a href="{{ url_for('discover') }}">Products</a>""",
    """<a href="{{ url_for('home') }}">Explore</a><a href="{{ url_for('discover') }}">Products</a><a href="{{ url_for('cart_view') }}">Cart{% if session.get('cart') %} ({{ session.get('cart')|length }}){% endif %}</a>"""
)
EMBEDDED_TEMPLATES["base.html"] = EMBEDDED_TEMPLATES["base.html"].replace(
    """<a href="{{ url_for('customer_account') }}">My orders</a>""",
    """<a href="{{ url_for('customer_account') }}">My orders</a><a href="{{ url_for('wishlist') }}">Wishlist</a>"""
)


EMBEDDED_TEMPLATES["discover.html"] = r"""{% extends 'base.html' %}{% block title %}Discover products | Biashara Buddy{% endblock %}{% block content %}
<div class="pagehead"><span class="tag">SMART PRODUCT DISCOVERY</span><h1>Find products across local shops</h1><p>Compare listings, prices and availability from public Kenyan businesses.</p></div>
<div class="panel"><form method="get" action="{{ url_for('discover') }}" class="grid" style="grid-template-columns:repeat(auto-fit,minmax(170px,1fr));align-items:end;gap:12px">
<div class="field"><label>Search</label><input name="q" value="{{ q }}" placeholder="Product, shop or area"></div>
<div class="field"><label>Category</label><select name="category"><option value="All">All categories</option>{% for c in categories %}<option value="{{ c }}" {% if category==c %}selected{% endif %}>{{ c }}</option>{% endfor %}</select></div>
<div class="field"><label>Minimum price (KSh)</label><input type="number" min="0" name="min_price" value="{{ min_price or '' }}"></div>
<div class="field"><label>Maximum price (KSh)</label><input type="number" min="0" name="max_price" value="{{ max_price or '' }}"></div>
<div class="field"><label>Sort by</label><select name="sort"><option value="relevance" {% if sort=='relevance' %}selected{% endif %}>Available first</option><option value="newest" {% if sort=='newest' %}selected{% endif %}>Newest</option><option value="price_low" {% if sort=='price_low' %}selected{% endif %}>Price: low to high</option><option value="price_high" {% if sort=='price_high' %}selected{% endif %}>Price: high to low</option><option value="popular" {% if sort=='popular' %}selected{% endif %}>Top-rated shops</option></select></div>
<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="in_stock" value="1" {% if in_stock %}checked{% endif %} style="width:auto"> In stock only</label><button class="btn">Apply filters</button></form></div>
<div class="sectionhead"><h2>{{ total }} product(s) found</h2><span class="smallmuted">Page {{ page }} of {{ pages }}</span></div>
<div class="grid">{% for p in products %}<article class="card"><a href="{{ url_for('product_detail',product_id=p.id) }}"><img class="productimg" src="{{ product_photo(p,p.category) }}" alt="{{ p.name }}" loading="lazy"></a><span class="tag">{{ p.category }}</span><h3><a href="{{ url_for('product_detail',product_id=p.id) }}">{{ p.name }}</a></h3><p class="smallmuted">{{ p.shop_name }} · {{ p.shop_location }}</p><div class="row"><strong class="price">{{ money(p.price) }}</strong><span class="smallmuted">{{ 'In stock' if p.stock>0 else 'Out of stock' }}</span></div><a class="btn small" href="{{ url_for('product_detail',product_id=p.id) }}">View product</a></article>{% else %}<div class="empty"><h3>No matching products</h3><p>Try a wider price range or remove a filter.</p></div>{% endfor %}</div>
{% if pages>1 %}<div class="chips" style="justify-content:center;margin-top:24px">{% if page>1 %}<a class="chip" href="{{ url_for('discover',q=q,category=category,sort=sort,min_price=min_price,max_price=max_price,in_stock='1' if in_stock else None,page=page-1) }}">← Previous</a>{% endif %}<span class="chip active">{{ page }} / {{ pages }}</span>{% if page<pages %}<a class="chip" href="{{ url_for('discover',q=q,category=category,sort=sort,min_price=min_price,max_price=max_price,in_stock='1' if in_stock else None,page=page+1) }}">Next →</a>{% endif %}</div>{% endif %}
{% endblock %}"""

app.jinja_loader = DictLoader(EMBEDDED_TEMPLATES)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=5 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "1" if os.getenv("RENDER") else "0") == "1",
    SESSION_COOKIE_NAME="biashara_buddy_session",
    SESSION_REFRESH_EACH_REQUEST=False,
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
 owner_pin_hash TEXT NOT NULL DEFAULT '',
 pin_failures INTEGER NOT NULL DEFAULT 0,
 pin_locked_until TEXT NOT NULL DEFAULT '',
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
CREATE TABLE IF NOT EXISTS business_expenses (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 shop_id INTEGER NOT NULL REFERENCES shops(id) ON DELETE CASCADE,
 title TEXT NOT NULL,
 category TEXT NOT NULL DEFAULT 'Other',
 amount INTEGER NOT NULL CHECK(amount > 0),
 expense_date TEXT NOT NULL,
 note TEXT NOT NULL DEFAULT '',
 created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_expenses_shop_date ON business_expenses(shop_id, expense_date);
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
CREATE INDEX IF NOT EXISTS idx_products_discovery ON products(active, price, created_at);
CREATE INDEX IF NOT EXISTS idx_orders_shop ON orders(shop_id, created_at);
CREATE TABLE IF NOT EXISTS customer_accounts (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 name TEXT NOT NULL,
 email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 phone TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wishlists (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 customer_account_id INTEGER NOT NULL REFERENCES customer_accounts(id) ON DELETE CASCADE,
 product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
 created_at TEXT NOT NULL,
 UNIQUE(customer_account_id, product_id)
);
CREATE TABLE IF NOT EXISTS login_attempts (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 identity_hash TEXT NOT NULL UNIQUE,
 failures INTEGER NOT NULL DEFAULT 0,
 window_started TEXT NOT NULL,
 locked_until TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_login_attempts_locked ON login_attempts(locked_until);
CREATE INDEX IF NOT EXISTS idx_wishlists_customer ON wishlists(customer_account_id, created_at);
"""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, timeout=20)
        g.db.execute("PRAGMA journal_mode = WAL")
        g.db.execute("PRAGMA busy_timeout = 20000")
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_error=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()

def init_db():
    conn = sqlite3.connect(DATABASE, timeout=20)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 20000")
    conn.executescript(SCHEMA)
    user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
    if "owner_pin_hash" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN owner_pin_hash TEXT NOT NULL DEFAULT ''")
    if "pin_failures" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN pin_failures INTEGER NOT NULL DEFAULT 0")
    if "pin_locked_until" not in user_columns:
        conn.execute("ALTER TABLE users ADD COLUMN pin_locked_until TEXT NOT NULL DEFAULT ''")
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
    if "customer_account_id" not in order_columns:
        conn.execute("ALTER TABLE orders ADD COLUMN customer_account_id INTEGER REFERENCES customer_accounts(id) ON DELETE SET NULL")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer_account ON orders(customer_account_id, created_at)")
    for column, declaration in [
        ("delivery_status", "TEXT NOT NULL DEFAULT 'Not dispatched'"),
        ("courier_name", "TEXT NOT NULL DEFAULT ''"),
        ("tracking_reference", "TEXT NOT NULL DEFAULT ''"),
        ("estimated_delivery", "TEXT NOT NULL DEFAULT ''"),
    ]:
        if column not in order_columns:
            conn.execute(f"ALTER TABLE orders ADD COLUMN {column} {declaration}")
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
    # Template helpers must be injected here because embedded templates call
    # shop_photo() and product_photo() directly.
    return {
        "csrf": csrf_token,
        "categories": CATEGORIES,
        "money": money,
        "current_user": current_user(),
        "shop_photo": shop_photo,
        "product_photo": product_photo,
    }

def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    return get_db().execute(
        "SELECT id,name,email,role FROM users WHERE id=?", (uid,)
    ).fetchone()

@app.before_request
def require_owner_pin():
    # Public shop/product pages are not under /seller and remain publicly visible.
    if not request.path.startswith("/seller"):
        return None
    if request.endpoint in {"owner_security", "owner_unlock", "owner_lock"}:
        return None
    user = current_user()
    if not user:
        return redirect(url_for("login", next=request.path))
    record = get_db().execute("SELECT owner_pin_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    if not record or not record["owner_pin_hash"]:
        return redirect(url_for("owner_security"))
    if session.get("owner_pin_verified_for") != user["id"]:
        return redirect(url_for("owner_unlock", next=request.path))
    return None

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

CATEGORY_SHOP_PHOTOS = {
    "Food": "https://images.unsplash.com/photo-1542838132-92c53300491e?auto=format&fit=crop&w=1100&q=85",
    "Beauty": "https://images.unsplash.com/photo-1596462502278-27bfdc403348?auto=format&fit=crop&w=1100&q=85",
    "Fashion": "https://images.unsplash.com/photo-1483985988355-763728e1935b?auto=format&fit=crop&w=1100&q=85",
    "Electronics": "https://images.unsplash.com/photo-1498049794561-7780e7231661?auto=format&fit=crop&w=1100&q=85",
    "Services": "https://images.unsplash.com/photo-1517677208171-0bc6725a3e60?auto=format&fit=crop&w=1100&q=85",
    "Other": "https://images.unsplash.com/photo-1452860606245-08befc0ff44b?auto=format&fit=crop&w=1100&q=85",
}
CATEGORY_PRODUCT_PHOTOS = {
    "Food": "https://images.unsplash.com/photo-1540420773420-3366772f4999?auto=format&fit=crop&w=900&q=85",
    "Beauty": "https://images.unsplash.com/photo-1608248543803-ba4f8c70ae0b?auto=format&fit=crop&w=900&q=85",
    "Fashion": "https://images.unsplash.com/photo-1523381210434-271e8be1f52b?auto=format&fit=crop&w=900&q=85",
    "Electronics": "https://images.unsplash.com/photo-1496181133206-80ce9b88a853?auto=format&fit=crop&w=900&q=85",
    "Services": "https://images.unsplash.com/photo-1527515637462-cff94eecc1ac?auto=format&fit=crop&w=900&q=85",
    "Other": "https://images.unsplash.com/photo-1490312278390-ab64016e0aa9?auto=format&fit=crop&w=900&q=85",
}

def _row_value(row, key, default=None):
    if row is None:
        return default
    try:
        value = row[key]
        return default if value is None else value
    except (KeyError, IndexError, TypeError):
        return default

def shop_photo(shop):
    """Return the seller's uploaded shop cover, or a suitable category photo."""
    uploaded = _row_value(shop, "image", "")
    if isinstance(uploaded, str) and uploaded.strip():
        return uploaded.strip()
    category = _row_value(shop, "category", "Other")
    return CATEGORY_SHOP_PHOTOS.get(category, CATEGORY_SHOP_PHOTOS["Other"])

def product_photo(product, category=None):
    """Return a product upload or a category-based illustrative fallback image."""
    uploaded = _row_value(product, "image", "")
    if isinstance(uploaded, str) and uploaded.strip():
        return uploaded.strip()
    category = category or _row_value(product, "category", "Other")
    return CATEGORY_PRODUCT_PHOTOS.get(category, CATEGORY_PRODUCT_PHOTOS["Other"])


# Make photo helpers available to all embedded Jinja templates.
app.jinja_env.globals.update(
    shop_photo=shop_photo,
    product_photo=product_photo,
)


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


@app.route("/discover")
def discover():
    """Advanced public product discovery with safe filters and pagination."""
    q = request.args.get("q", "").strip()[:100]
    category = request.args.get("category", "All")
    sort = request.args.get("sort", "relevance")
    in_stock = request.args.get("in_stock") == "1"
    try:
        min_price = max(0, int(request.args.get("min_price", "0") or 0))
    except ValueError:
        min_price = 0
    try:
        max_price = max(0, int(request.args.get("max_price", "0") or 0))
    except ValueError:
        max_price = 0
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    page_size = 24
    where = ["p.active=1", "s.active=1"]
    args = []
    if q:
        where.append("(p.name LIKE ? OR p.description LIKE ? OR s.name LIKE ? OR s.location LIKE ?)")
        args.extend([f"%{q}%"] * 4)
    if category in CATEGORIES:
        where.append("s.category=?")
        args.append(category)
    if min_price:
        where.append("p.price>=?")
        args.append(min_price)
    if max_price:
        where.append("p.price<=?")
        args.append(max_price)
    if in_stock:
        where.append("p.stock>0")
    where_sql = " AND ".join(where)
    db = get_db()
    total = db.execute("SELECT COUNT(*) FROM products p JOIN shops s ON s.id=p.shop_id WHERE " + where_sql, args).fetchone()[0]
    order_by = {
        "price_low": "p.price ASC, p.id DESC",
        "price_high": "p.price DESC, p.id DESC",
        "popular": "COALESCE((SELECT AVG(r.stars) FROM reviews r WHERE r.shop_id=s.id),0) DESC, p.id DESC",
        "newest": "p.id DESC",
        "relevance": "CASE WHEN p.stock>0 THEN 0 ELSE 1 END, p.id DESC",
    }.get(sort, "p.id DESC")
    pages = max(1, (total + page_size - 1) // page_size)
    page = min(page, pages)
    products = db.execute("SELECT p.*,s.name shop_name,s.category,s.location shop_location,s.id shop_id FROM products p JOIN shops s ON s.id=p.shop_id WHERE " + where_sql + " ORDER BY " + order_by + " LIMIT ? OFFSET ?", args + [page_size, (page-1)*page_size]).fetchall()
    return render_template("discover.html", products=products, q=q, category=category, sort=sort,
                           min_price=min_price, max_price=max_price, in_stock=in_stock,
                           page=page, pages=pages, total=total)

@app.route("/sitemap.xml")
def sitemap():
    base = request.url_root.rstrip("/")
    db = get_db()
    urls = [base + url_for("home"), base + url_for("discover")]
    for row in db.execute("SELECT id FROM shops WHERE active=1 ORDER BY id DESC LIMIT 5000"):
        urls.append(base + url_for("shop_detail", shop_id=row["id"]))
    for row in db.execute("SELECT id FROM products WHERE active=1 ORDER BY id DESC LIMIT 10000"):
        urls.append(base + url_for("product_detail", product_id=row["id"]))
    body = '<?xml version="1.0" encoding="UTF-8"?>' + '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + ''.join('<url><loc>' + __import__('html').escape(u) + '</loc></url>' for u in urls) + '</urlset>'
    return app.response_class(body, mimetype="application/xml")

@app.route("/robots.txt")
def robots_txt():
    return app.response_class("User-agent: *\nAllow: /\nDisallow: /seller\nDisallow: /admin\nDisallow: /customer/account\nSitemap: " + request.url_root.rstrip("/") + "/sitemap.xml\n", mimetype="text/plain")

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

def safe_local_next(target):
    if not target: return None
    parsed = urllib.parse.urlsplit(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"): return None
    return target

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()[:254]
        password = request.form.get("password", "")
        # Persisted rate limiting works across workers/restarts. Never store raw IPs.
        identity = hashlib.sha256((email + "|" + (request.remote_addr or "unknown")).encode()).hexdigest()
        db = get_db()
        attempt = db.execute("SELECT * FROM login_attempts WHERE identity_hash=?", (identity,)).fetchone()
        current = datetime.now(timezone.utc)
        if attempt and attempt["locked_until"]:
            try:
                locked_until = datetime.fromisoformat(attempt["locked_until"])
            except ValueError:
                locked_until = current
            if locked_until > current:
                flash("Too many unsuccessful attempts. Please wait before trying again.", "danger")
                return render_template("auth.html", mode="login"), 429
        user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            db.execute("DELETE FROM login_attempts WHERE identity_hash=?", (identity,))
            db.commit()
            session.clear()
            session["user_id"] = user["id"]
            session.permanent = True
            return redirect(safe_local_next(request.args.get("next")) or url_for("seller_dashboard"))
        # Five failures in a rolling 15-minute window trigger a 15-minute pause.
        window_start = current - timedelta(minutes=15)
        if not attempt or datetime.fromisoformat(attempt["window_started"]) < window_start:
            failures = 1
            db.execute("INSERT INTO login_attempts(identity_hash,failures,window_started,locked_until) VALUES(?,?,?,?) ON CONFLICT(identity_hash) DO UPDATE SET failures=excluded.failures,window_started=excluded.window_started,locked_until=''", (identity, failures, current.isoformat(), ""))
        else:
            failures = int(attempt["failures"]) + 1
            lock = (current + timedelta(minutes=15)).isoformat() if failures >= 5 else ""
            db.execute("UPDATE login_attempts SET failures=?,locked_until=? WHERE identity_hash=?", (failures, lock, identity))
        db.commit()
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

def get_product_recommendations(product, limit=4):
    """Recommend in-stock items from the same marketplace category and similar price range."""
    return get_db().execute("""SELECT p.*,s.name shop_name,s.category,s.location,
        (SELECT COUNT(*) FROM orders o WHERE o.shop_id=s.id AND o.status!='Cancelled') popularity
        FROM products p JOIN shops s ON s.id=p.shop_id
        WHERE p.active=1 AND s.active=1 AND p.stock>0 AND p.id!=?
          AND s.category=(SELECT category FROM shops WHERE id=?)
        ORDER BY CASE WHEN p.shop_id=? THEN 0 ELSE 1 END, ABS(p.price-?), popularity DESC, p.id DESC LIMIT ?""",
        (product["id"],product["shop_id"],product["shop_id"],product["price"],limit)).fetchall()

@app.route("/product/<int:product_id>")
def product_detail(product_id):
    product = get_db().execute("""SELECT p.*,s.name shop_name,s.id shop_id,s.mpesa_till
                                  FROM products p JOIN shops s ON s.id=p.shop_id
                                  WHERE p.id=? AND p.active=1 AND s.active=1""", (product_id,)).fetchone()
    if not product:
        abort(404)
    recommendations = get_product_recommendations(product)
    return render_template("product.html", product=product, recommendations=recommendations)

@app.route("/order/<int:product_id>", methods=["GET", "POST"])
def checkout(product_id):
    db = get_db()
    product = db.execute("""SELECT p.*,s.name shop_name,s.id shop_id,s.mpesa_till,s.whatsapp
                            FROM products p JOIN shops s ON s.id=p.shop_id
                            WHERE p.id=? AND p.active=1 AND s.active=1""", (product_id,)).fetchone()
    if not product:
        abort(404)
    customer_account = db.execute("SELECT * FROM customer_accounts WHERE id=?", (session.get("customer_account_id"),)).fetchone() if session.get("customer_account_id") else None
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
            account_id = customer_account["id"] if customer_account and customer_account["phone"] == phone else None
            cur = db.execute("""INSERT INTO orders(shop_id,customer_name,customer_phone,delivery_location,
                                items_json,total,payment_method,sms_opt_in,created_at,customer_account_id)
                                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                             (product["shop_id"], name, phone, location,
                              json.dumps(items), total,
                              request.form.get("payment_method", "Pay on collection"), sms_opt_in, now(), account_id))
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
    return render_template("checkout.html", product=product, customer_account=customer_account)

@app.route("/order/confirmation/<int:order_id>")
def order_confirmation(order_id):
    order = get_db().execute("""SELECT o.*,s.name shop_name,s.mpesa_till,s.whatsapp
                                FROM orders o JOIN shops s ON s.id=o.shop_id WHERE o.id=?""",
                             (order_id,)).fetchone()
    if not order:
        abort(404)
    # Confirmation page intentionally shows no sensitive customer details.
    return render_template("confirmation.html", order=order)

@app.route("/seller/security", methods=["GET", "POST"])
@login_required
def owner_security():
    user = current_user()
    db = get_db()
    record = db.execute("SELECT owner_pin_hash,password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    has_pin = bool(record["owner_pin_hash"])
    shop = db.execute("SELECT id FROM shops WHERE user_id=?", (user["id"],)).fetchone()
    if request.method == "POST":
        current_pin = request.form.get("current_pin", "")
        password = request.form.get("password", "")
        new_pin = request.form.get("new_pin", "")
        confirm_pin = request.form.get("confirm_pin", "")
        if not check_password_hash(record["password_hash"], password):
            flash("Your account password is incorrect.", "danger")
        elif has_pin and not check_password_hash(record["owner_pin_hash"], current_pin):
            flash("Your current owner PIN is incorrect.", "danger")
        elif not re.fullmatch(r"[0-9]{6,12}", new_pin):
            flash("Your new PIN must contain 6 to 12 digits.", "danger")
        elif new_pin != confirm_pin:
            flash("The new PINs do not match.", "danger")
        else:
            db.execute("UPDATE users SET owner_pin_hash=?,pin_failures=0,pin_locked_until='' WHERE id=?",
                       (generate_password_hash(new_pin), user["id"]))
            db.commit()
            session["owner_pin_verified_for"] = user["id"]
            flash("Your owner PIN has been saved. Your public storefront is unchanged.", "success")
            return redirect(url_for("seller_dashboard") if shop else url_for("shop_setup"))
    return render_template("owner_security.html", has_pin=has_pin, shop_id=shop["id"] if shop else None)

@app.route("/seller/unlock", methods=["GET", "POST"])
@login_required
def owner_unlock():
    user = current_user()
    db = get_db()
    record = db.execute("SELECT owner_pin_hash,pin_failures,pin_locked_until FROM users WHERE id=?", (user["id"],)).fetchone()
    if not record["owner_pin_hash"]:
        return redirect(url_for("owner_security"))
    if request.method == "POST":
        locked_until = record["pin_locked_until"] or ""
        if locked_until and locked_until > now():
            flash("Too many incorrect attempts. Try again after the 15-minute security lockout.", "danger")
        elif check_password_hash(record["owner_pin_hash"], request.form.get("pin", "")):
            db.execute("UPDATE users SET pin_failures=0,pin_locked_until='' WHERE id=?", (user["id"],))
            db.commit()
            session["owner_pin_verified_for"] = user["id"]
            target = safe_local_next(request.args.get("next"))
            return redirect(target or url_for("seller_dashboard"))
        else:
            failures = int(record["pin_failures"] or 0) + 1
            locked = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(timespec="seconds") if failures >= 5 else ""
            db.execute("UPDATE users SET pin_failures=?,pin_locked_until=? WHERE id=?", (0 if locked else failures, locked, user["id"]))
            db.commit()
            flash("Incorrect owner PIN. Access will be temporarily locked after five failed attempts." if not locked else "Too many incorrect attempts. Your owner access is locked for 15 minutes.", "danger")
    return render_template("owner_unlock.html")

@app.post("/seller/lock")
@login_required
def owner_lock():
    session.pop("owner_pin_verified_for", None)
    flash("Your owner dashboard is locked.", "success")
    return redirect(url_for("owner_unlock"))

@app.route("/seller")
@login_required
def seller_dashboard():
    shop=owned_shop(); db=get_db(); today=datetime.now(timezone.utc).date(); month_start=today.replace(day=1).isoformat(); today_s=today.isoformat()
    metrics={}
    metrics["today_sales"]=db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND substr(created_at,1,10)=? AND status!='Cancelled'",(shop["id"],today_s)).fetchone()[0]
    metrics["month_sales"]=db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND substr(created_at,1,10)>=? AND status!='Cancelled'",(shop["id"],month_start)).fetchone()[0]
    metrics["all_sales"]=db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND status!='Cancelled'",(shop["id"],)).fetchone()[0]
    metrics["month_orders"]=db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND substr(created_at,1,10)>=?",(shop["id"],month_start)).fetchone()[0]
    metrics["pending"]=db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND status IN ('Pending','Confirmed','Preparing','Ready')",(shop["id"],)).fetchone()[0]
    metrics["completed"]=db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND status='Completed'",(shop["id"],)).fetchone()[0]
    metrics["customers"]=db.execute("SELECT COUNT(*) FROM customers WHERE shop_id=?",(shop["id"],)).fetchone()[0]
    metrics["products"]=db.execute("SELECT COUNT(*) FROM products WHERE shop_id=? AND active=1",(shop["id"],)).fetchone()[0]
    metrics["low_stock"]=db.execute("SELECT COUNT(*) FROM products WHERE shop_id=? AND active=1 AND stock<=reorder_level",(shop["id"],)).fetchone()[0]
    metrics["month_expenses"]=db.execute("SELECT COALESCE(SUM(amount),0) FROM business_expenses WHERE shop_id=? AND expense_date>=?",(shop["id"],month_start)).fetchone()[0]
    metrics["all_expenses"]=db.execute("SELECT COALESCE(SUM(amount),0) FROM business_expenses WHERE shop_id=?",(shop["id"],)).fetchone()[0]
    labels=[]; sales_values=[]
    for offset in range(29,-1,-1):
        day=(today-timedelta(days=offset)).isoformat(); labels.append(day[5:])
        sales_values.append(db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND substr(created_at,1,10)=? AND status!='Cancelled'",(shop["id"],day)).fetchone()[0])
    statuses=["Pending","Confirmed","Preparing","Ready","Completed","Cancelled"]
    status_values=[db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND status=?",(shop["id"],st)).fetchone()[0] for st in statuses]
    units={}
    for row in db.execute("SELECT items_json FROM orders WHERE shop_id=? AND substr(created_at,1,10)>=? AND status!='Cancelled'",(shop["id"],(today-timedelta(days=29)).isoformat())):
        try:
            for item in json.loads(row["items_json"]):
                key=(item.get("product_id"),item.get("name","Product")); units[key]=units.get(key,0)+max(0,int(item.get("quantity",0)))
        except (ValueError,TypeError,AttributeError): pass
    top_products=[]
    for (pid,name),qty in sorted(units.items(),key=lambda x:x[1],reverse=True)[:6]:
        pr=db.execute("SELECT stock FROM products WHERE id=? AND shop_id=?",(pid,shop["id"])).fetchone() if pid else None
        top_products.append({"name":name,"units":qty,"stock":pr["stock"] if pr else "—"})
    recent_orders=db.execute("SELECT id,customer_name,total,status FROM orders WHERE shop_id=? ORDER BY id DESC LIMIT 7",(shop["id"],)).fetchall()
    alerts=[]
    if metrics["pending"]: alerts.append(f"{metrics['pending']} orders are awaiting action.")
    if metrics["low_stock"]: alerts.append(f"{metrics['low_stock']} products are at or below reorder level.")
    if metrics["month_expenses"]>metrics["month_sales"]: alerts.append("Recorded expenses exceed recorded order value this month; reconcile your records.")
    if not metrics["products"]: alerts.append("Add your first active product or service listing.")
    return render_template("business_dashboard.html",shop=shop,metrics=metrics,labels=labels,sales_values=sales_values,status_labels=statuses,status_values=status_values,top_products=top_products,recent_orders=recent_orders,alerts=alerts)

@app.route("/seller/expenses",methods=["GET","POST"])
@login_required
def seller_expenses():
    shop=owned_shop(); db=get_db(); today=datetime.now(timezone.utc).date(); month_start=today.replace(day=1).isoformat()
    if request.method=="POST":
        title=request.form.get("title","").strip(); category=request.form.get("category","Other").strip(); note=request.form.get("note","").strip()
        try: amount=int(request.form.get("amount","0"))
        except (TypeError,ValueError): amount=0
        expense_date=request.form.get("expense_date","").strip()
        try: parsed=datetime.strptime(expense_date,"%Y-%m-%d").date()
        except ValueError: parsed=None
        allowed={"Stock / supplies","Transport","Rent","Utilities","Marketing","Packaging","Wages","Repairs","Other"}
        if not title or len(title)>100 or amount<1 or amount>100000000 or parsed is None or parsed>today or category not in allowed or len(note)>240:
            flash("Check the expense details. Use a valid date and a positive whole KSh amount.","danger")
        else:
            db.execute("INSERT INTO business_expenses(shop_id,title,category,amount,expense_date,note,created_at) VALUES(?,?,?,?,?,?,?)",(shop["id"],title,category,amount,expense_date,note,now())); db.commit()
            flash("Expense recorded.","success"); return redirect(url_for("seller_expenses"))
    expenses=db.execute("SELECT * FROM business_expenses WHERE shop_id=? ORDER BY expense_date DESC,id DESC LIMIT 100",(shop["id"],)).fetchall()
    month_total=db.execute("SELECT COALESCE(SUM(amount),0) FROM business_expenses WHERE shop_id=? AND expense_date>=?",(shop["id"],month_start)).fetchone()[0]
    all_total=db.execute("SELECT COALESCE(SUM(amount),0) FROM business_expenses WHERE shop_id=?",(shop["id"],)).fetchone()[0]
    return render_template("seller_expenses.html",shop=shop,expenses=expenses,month_total=month_total,all_total=all_total,today=today.isoformat())

@app.post("/seller/expenses/<int:expense_id>/delete")
@login_required
def delete_expense(expense_id):
    shop=owned_shop(); db=get_db(); cur=db.execute("DELETE FROM business_expenses WHERE id=? AND shop_id=?",(expense_id,shop["id"])); db.commit()
    flash("Expense deleted." if cur.rowcount else "Expense not found.","success" if cur.rowcount else "warning")
    return redirect(url_for("seller_expenses"))

@app.route("/seller/workspace")
@login_required
def seller_dashboard_legacy():
    shop = owned_shop()
    db = get_db()
    products = db.execute("SELECT * FROM products WHERE shop_id=? ORDER BY id DESC", (shop["id"],)).fetchall()
    orders = db.execute("SELECT * FROM orders WHERE shop_id=? ORDER BY id DESC LIMIT 50", (shop["id"],)).fetchall()
    total_revenue = db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND status!='Cancelled'",
                               (shop["id"],)).fetchone()[0]
    order_count = db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=?", (shop["id"],)).fetchone()[0]
    rating = shop_rating(shop["id"])
    pending_orders = db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND status IN ('Pending','Confirmed','Preparing','Ready')", (shop["id"],)).fetchone()[0]
    low_stock_products = [p for p in products if p["active"] and p["stock"] <= p["reorder_level"]]
    completed_orders = db.execute("SELECT COUNT(*) FROM orders WHERE shop_id=? AND status='Completed'", (shop["id"],)).fetchone()[0]
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat(timespec="seconds")
    month_order_value = db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE shop_id=? AND created_at>=? AND status!='Cancelled'", (shop["id"], month_start)).fetchone()[0]
    insights = []
    if pending_orders:
        insights.append({"kind": "warn", "icon": "📦", "title": f"{pending_orders} order(s) need attention", "text": "Review the latest orders and update their status so customers know what happens next."})
    if low_stock_products:
        names = ", ".join(p["name"] for p in low_stock_products[:3])
        extra = f" and {len(low_stock_products)-3} more" if len(low_stock_products) > 3 else ""
        insights.append({"kind": "warn", "icon": "⚠️", "title": f"{len(low_stock_products)} low-stock item(s)", "text": f"Check reorder levels for {names}{extra}. Update stock after confirming supplier quantities."})
    if not products:
        insights.append({"kind": "good", "icon": "✨", "title": "Set up your first listing", "text": "Add a clear product photo, accurate price, stock quantity and a useful description."})
    elif not pending_orders and not low_stock_products:
        insights.append({"kind": "good", "icon": "✓", "title": "Your shop is looking organised", "text": "Keep product information current and review orders regularly."})
    insights.append({"kind": "good", "icon": "📊", "title": "Monthly order value", "text": f"KSh {month_order_value:,.0f} recorded this month. This is order value, not verified cash received or profit."})
    return render_template("seller.html", shop=shop, products=products, orders=orders,
                           total_revenue=total_revenue, order_count=order_count, rating=rating,
                           pending_orders=pending_orders, low_stock_count=len(low_stock_products),
                           completed_orders=completed_orders, month_order_value=month_order_value,
                           insights=insights)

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
    delivery_status = request.form.get("delivery_status", "Not dispatched")
    allowed_delivery = {"Not dispatched", "Preparing", "Dispatched", "Out for delivery", "Delivered", "Collection ready"}
    if delivery_status not in allowed_delivery:
        abort(400)
    courier = request.form.get("courier_name", "").strip()[:80]
    tracking = request.form.get("tracking_reference", "").strip()[:80]
    estimated = request.form.get("estimated_delivery", "").strip()[:10]
    if estimated and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", estimated):
        abort(400)
    db.execute("UPDATE orders SET status=?,delivery_status=?,courier_name=?,tracking_reference=?,estimated_delivery=? WHERE id=? AND shop_id=?",
               (status, delivery_status, courier, tracking, estimated, order_id, shop["id"]))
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


@app.route("/customer/register", methods=["GET", "POST"])
def customer_register():
    if request.method == "POST":
        name=request.form.get("name","").strip(); email=request.form.get("email","").strip().lower(); password=request.form.get("password","")
        try:
            phone=clean_phone(request.form.get("phone",""))
            if len(name)<2 or len(name)>80: raise ValueError("Enter a name between 2 and 80 characters.")
            if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email): raise ValueError("Enter a valid email address.")
            if len(password)<10: raise ValueError("Use a password with at least 10 characters.")
            db=get_db(); cur=db.execute("INSERT INTO customer_accounts(name,email,phone,password_hash,created_at) VALUES(?,?,?,?,?)",(name,email,phone,generate_password_hash(password),now())); db.commit()
            session["customer_account_id"]=cur.lastrowid
            flash("Customer account created. Orders placed with your account phone number will appear here.","success")
            return redirect(url_for("customer_account"))
        except ValueError as exc: flash(str(exc),"danger")
        except sqlite3.IntegrityError: flash("That email or phone number is already registered. Please sign in.","danger")
    return render_template("customer_auth.html",mode="register")

@app.route("/customer/login", methods=["GET", "POST"])
def customer_login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower(); password=request.form.get("password","")
        customer=get_db().execute("SELECT * FROM customer_accounts WHERE email=?",(email,)).fetchone()
        if customer and check_password_hash(customer["password_hash"],password):
            cart = session.get("cart", {})
            session.clear()
            session["cart"] = cart
            session["customer_account_id"] = customer["id"]
            session.permanent = True
            return redirect(safe_local_next(request.args.get("next")) or url_for("customer_account"))
        flash("Email or password is incorrect.","danger")
    return render_template("customer_auth.html",mode="login")

@app.post("/customer/logout")
def customer_logout():
    session.pop("customer_account_id",None); flash("You have signed out of your customer account.","success"); return redirect(url_for("home"))

@app.route("/customer/account")
def customer_account():
    customer_id=session.get("customer_account_id")
    if not customer_id: return redirect(url_for("customer_login",next=request.path))
    db=get_db(); customer=db.execute("SELECT * FROM customer_accounts WHERE id=?",(customer_id,)).fetchone()
    if not customer: session.pop("customer_account_id",None); return redirect(url_for("customer_login"))
    orders=db.execute("SELECT o.*,s.name shop_name FROM orders o JOIN shops s ON s.id=o.shop_id WHERE o.customer_account_id=? ORDER BY o.id DESC LIMIT 100",(customer_id,)).fetchall()
    recommendations=db.execute("""SELECT p.*,s.name shop_name,s.category,s.location FROM products p JOIN shops s ON s.id=p.shop_id
      WHERE p.active=1 AND p.stock>0 AND s.active=1 ORDER BY (SELECT COUNT(*) FROM orders o WHERE o.shop_id=s.id AND o.status!='Cancelled') DESC,p.id DESC LIMIT 6""").fetchall()
    return render_template("customer_account.html",customer=customer,orders=orders,recommendations=recommendations)


@app.route("/seller/export/orders.csv")
@login_required
def export_seller_orders():
    """Export only the signed-in owner's orders; seller PIN middleware still applies."""
    shop = owned_shop()
    rows = get_db().execute("SELECT id,created_at,customer_name,customer_phone,delivery_location,total,status,payment_method,payment_status,delivery_status FROM orders WHERE shop_id=? ORDER BY id DESC", (shop["id"],)).fetchall()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Order ID", "Created", "Customer", "Phone", "Delivery location", "Total KSh", "Order status", "Payment method", "Payment status", "Delivery status"])
    for row in rows:
        writer.writerow([row[k] for k in row.keys()])
    response = app.response_class(output.getvalue(), mimetype="text/csv")
    response.headers["Content-Disposition"] = 'attachment; filename="biashara-buddy-orders.csv"'
    response.headers["Cache-Control"] = "no-store"
    return response

@app.route("/seller/analytics")
@login_required
def seller_analytics():
    shop=owned_shop(); db=get_db(); labels=[]; sales_values=[]; order_values=[]; today=datetime.now(timezone.utc).date()
    for offset in range(29,-1,-1):
        day=(today-timedelta(days=offset)).isoformat(); labels.append(day[5:])
        row=db.execute("SELECT COALESCE(SUM(total),0) value,COUNT(*) orders FROM orders WHERE shop_id=? AND substr(created_at,1,10)=? AND status!='Cancelled'",(shop["id"],day)).fetchone()
        sales_values.append(int(row["value"])); order_values.append(int(row["orders"]))
    start=(today-timedelta(days=29)).isoformat()
    summary=db.execute("SELECT COALESCE(SUM(total),0) value,COUNT(*) orders,SUM(CASE WHEN status='Completed' THEN 1 ELSE 0 END) completed FROM orders WHERE shop_id=? AND substr(created_at,1,10)>=? AND status!='Cancelled'",(shop["id"],start)).fetchone()
    units={}
    for row in db.execute("SELECT items_json FROM orders WHERE shop_id=? AND substr(created_at,1,10)>=? AND status!='Cancelled'",(shop["id"],start)):
        try:
            for item in json.loads(row["items_json"]):
                key=(item.get("product_id"),item.get("name","Product")); units[key]=units.get(key,0)+int(item.get("quantity",0))
        except (ValueError,TypeError,AttributeError): pass
    top_products=[]
    for (pid,name),qty in sorted(units.items(),key=lambda item:item[1],reverse=True)[:8]:
        pr=db.execute("SELECT stock FROM products WHERE id=? AND shop_id=?",(pid,shop["id"])).fetchone() if pid else None
        top_products.append({"name":name,"units":qty,"stock":pr["stock"] if pr else "—"})
    count=int(summary["orders"] or 0); value=int(summary["value"] or 0)
    return render_template("seller_analytics.html",shop=shop,labels=labels,sales_values=sales_values,order_values=order_values,total_value=value,order_total=count,completed=int(summary["completed"] or 0),avg_order=round(value/count) if count else 0,top_products=top_products)

@app.route("/admin/analytics")
@admin_required
def admin_analytics():
    db=get_db(); today=datetime.now(timezone.utc).date(); labels=[]; sales_values=[]
    for offset in range(29,-1,-1):
        day=(today-timedelta(days=offset)).isoformat(); labels.append(day[5:])
        val=db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE substr(created_at,1,10)=? AND status!='Cancelled'",(day,)).fetchone()[0]; sales_values.append(int(val or 0))
    stats={"users":db.execute("SELECT COUNT(*) FROM users WHERE role='seller'").fetchone()[0],"customers":db.execute("SELECT COUNT(*) FROM customer_accounts").fetchone()[0],"shops":db.execute("SELECT COUNT(*) FROM shops WHERE active=1").fetchone()[0],"orders":db.execute("SELECT COUNT(*) FROM orders").fetchone()[0],"revenue":db.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status!='Cancelled'").fetchone()[0],"pending":db.execute("SELECT COUNT(*) FROM orders WHERE status IN ('Pending','Confirmed','Preparing','Ready')").fetchone()[0]}
    status_rows=db.execute("SELECT status,COUNT(*) count FROM orders GROUP BY status ORDER BY count DESC").fetchall()
    category_rows=db.execute("SELECT category,COUNT(*) count FROM shops WHERE active=1 GROUP BY category ORDER BY count DESC").fetchall()
    top_shops=db.execute("""SELECT s.name,COUNT(o.id) orders,COALESCE(SUM(CASE WHEN o.status!='Cancelled' THEN o.total ELSE 0 END),0) value FROM shops s LEFT JOIN orders o ON o.shop_id=s.id GROUP BY s.id ORDER BY value DESC LIMIT 8""").fetchall()
    recent_orders=db.execute("SELECT o.*,s.name shop_name FROM orders o JOIN shops s ON s.id=o.shop_id ORDER BY o.id DESC LIMIT 30").fetchall()
    return render_template("admin_analytics.html",stats=stats,labels=labels,sales_values=sales_values,status_labels=[r["status"] for r in status_rows],status_values=[r["count"] for r in status_rows],category_labels=[r["category"] for r in category_rows],category_values=[r["count"] for r in category_rows],top_shops=top_shops,recent_orders=recent_orders)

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


@app.route("/cart")
def cart_view():
    cart = session.get("cart", {})
    items=[]; total=0; db=get_db()
    for raw_id, raw_qty in list(cart.items()):
        try: pid=int(raw_id); qty=max(1,min(100,int(raw_qty)))
        except (TypeError,ValueError): continue
        product=db.execute("SELECT p.*,s.name shop_name,s.category FROM products p JOIN shops s ON s.id=p.shop_id WHERE p.id=? AND p.active=1 AND p.stock>0 AND s.active=1",(pid,)).fetchone()
        if not product: continue
        subtotal=product["price"]*qty; total+=subtotal
        items.append({"product":product,"quantity":qty,"subtotal":subtotal})
    customer=db.execute("SELECT name,phone FROM customer_accounts WHERE id=?",(session.get("customer_account_id"),)).fetchone() if session.get("customer_account_id") else None
    return render_template("cart.html",items=items,total=total,customer=customer)

@app.post("/cart/add/<int:product_id>")
def cart_add(product_id):
    product=get_db().execute("SELECT id,stock FROM products WHERE id=? AND active=1",(product_id,)).fetchone()
    if not product: abort(404)
    try: qty=int(request.form.get("quantity","1"))
    except ValueError: qty=0
    if qty<1 or qty>100: flash("Choose a quantity between 1 and 100.","danger"); return redirect(url_for("product_detail",product_id=product_id))
    cart=session.get("cart",{}); key=str(product_id); new_qty=int(cart.get(key,0))+qty
    if new_qty>product["stock"]: flash("The cart quantity exceeds available stock.","danger")
    else:
        cart[key]=new_qty; session["cart"]=cart; session.modified=True; flash("Added to your cart.","success")
    return redirect(url_for("cart_view"))

@app.post("/cart/update/<int:product_id>")
def cart_update(product_id):
    cart=session.get("cart",{})
    if str(product_id) not in cart: return redirect(url_for("cart_view"))
    try: qty=int(request.form.get("quantity","1"))
    except ValueError: qty=0
    product=get_db().execute("SELECT stock FROM products WHERE id=? AND active=1",(product_id,)).fetchone()
    if not product or qty<1 or qty>min(100,product["stock"]): flash("That quantity is not available.","danger")
    else: cart[str(product_id)]=qty; session["cart"]=cart; session.modified=True; flash("Cart updated.","success")
    return redirect(url_for("cart_view"))

@app.post("/cart/remove/<int:product_id>")
def cart_remove(product_id):
    cart=session.get("cart",{}); cart.pop(str(product_id),None); session["cart"]=cart; session.modified=True
    return redirect(url_for("cart_view"))

@app.post("/cart/checkout")
def cart_checkout():
    db=get_db(); cart=session.get("cart",{})
    name=request.form.get("customer_name","").strip(); location=request.form.get("delivery_location","").strip()[:180]
    try:
        phone=clean_phone(request.form.get("customer_phone",""))
        if not name or len(name)>80 or not cart: raise ValueError("Enter your name and add products to your cart.")
        rows=[]
        for raw_id,raw_qty in cart.items():
            pid=int(raw_id); qty=int(raw_qty)
            product=db.execute("SELECT p.*,s.name shop_name,s.whatsapp FROM products p JOIN shops s ON s.id=p.shop_id WHERE p.id=? AND p.active=1 AND p.stock>=? AND s.active=1",(pid,qty)).fetchone()
            if not product or qty<1 or qty>100: raise ValueError("A cart item is no longer available in the requested quantity. Review your cart.")
            rows.append((product,qty))
        account=db.execute("SELECT id,phone FROM customer_accounts WHERE id=?",(session.get("customer_account_id"),)).fetchone() if session.get("customer_account_id") else None
        account_id=account["id"] if account and account["phone"]==phone else None
        optin=1 if request.form.get("sms_opt_in")=="yes" else 0
        # Recheck and reserve all stock in one transaction; no partial cart orders.
        db.execute("BEGIN IMMEDIATE")
        grouped={}
        for product,qty in rows: grouped.setdefault(product["shop_id"],[]).append((product,qty))
        created=[]
        for shop_id,lines in grouped.items():
            total=sum(p["price"]*q for p,q in lines)
            items=[{"product_id":p["id"],"name":p["name"],"quantity":q,"unit_price":p["price"]} for p,q in lines]
            cur=db.execute("""INSERT INTO orders(shop_id,customer_name,customer_phone,delivery_location,items_json,total,payment_method,sms_opt_in,created_at,customer_account_id) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (shop_id,name,phone,location,json.dumps(items),total,request.form.get("payment_method","Pay on collection")[:60],optin,now(),account_id))
            oid=cur.lastrowid; created.append(oid)
            for p,q in lines:
                changed=db.execute("UPDATE products SET stock=stock-? WHERE id=? AND shop_id=? AND stock>=?",(q,p["id"],shop_id,q)).rowcount
                if changed!=1: raise ValueError("Stock changed while checking out. Please review your cart.")
                db.execute("INSERT INTO inventory_movements(shop_id,product_id,quantity_change,reason,note,created_at) VALUES(?,?,?,?,?,?)",(shop_id,p["id"],-q,"Sale",f"Order #{oid}",now()))
            db.execute("""INSERT INTO customers(shop_id,name,phone,sms_opt_in,created_at) VALUES(?,?,?,?,?) ON CONFLICT(shop_id,phone) DO UPDATE SET name=excluded.name,sms_opt_in=MAX(customers.sms_opt_in,excluded.sms_opt_in)""",(shop_id,name,phone,optin,now()))
        db.commit(); session["cart"]={}; session.modified=True
        flash(f"Your cart was placed successfully. Order number(s): {', '.join('#'+str(x) for x in created)}. Sellers will confirm payment and delivery.","success")
        return redirect(url_for("customer_account") if account_id else url_for("home"))
    except (ValueError,TypeError) as exc:
        db.rollback(); flash(str(exc),"danger"); return redirect(url_for("cart_view"))

@app.route("/customer/wishlist")
def wishlist():
    cid=session.get("customer_account_id")
    if not cid: return redirect(url_for("customer_login",next=request.path))
    products=get_db().execute("SELECT p.*,s.name shop_name,s.category FROM wishlists w JOIN products p ON p.id=w.product_id JOIN shops s ON s.id=p.shop_id WHERE w.customer_account_id=? AND p.active=1 AND s.active=1 ORDER BY w.created_at DESC",(cid,)).fetchall()
    return render_template("wishlist.html",products=products)

@app.post("/customer/wishlist/<int:product_id>")
def wishlist_toggle(product_id):
    cid=session.get("customer_account_id")
    if not cid: return redirect(url_for("customer_login",next=url_for("product_detail",product_id=product_id)))
    db=get_db(); product=db.execute("SELECT id FROM products WHERE id=? AND active=1",(product_id,)).fetchone()
    if not product: abort(404)
    existing=db.execute("SELECT id FROM wishlists WHERE customer_account_id=? AND product_id=?",(cid,product_id)).fetchone()
    if existing: db.execute("DELETE FROM wishlists WHERE id=?",(existing["id"],)); flash("Removed from wishlist.","success")
    else: db.execute("INSERT OR IGNORE INTO wishlists(customer_account_id,product_id,created_at) VALUES(?,?,?)",(cid,product_id,now())); flash("Saved to your wishlist.","success")
    db.commit(); return redirect(request.referrer or url_for("wishlist"))

@app.route("/customer/order/<int:order_id>/tracking")
def order_tracking(order_id):
    cid=session.get("customer_account_id")
    if not cid: return redirect(url_for("customer_login",next=request.path))
    order=get_db().execute("SELECT o.*,s.name shop_name FROM orders o JOIN shops s ON s.id=o.shop_id WHERE o.id=? AND o.customer_account_id=?",(order_id,cid)).fetchone()
    if not order: abort(404)
    return render_template("tracking.html",order=order)

@app.route("/health")
def health():
    return {"status": "ok", "service": "Biashara Buddy"}

@app.after_request
def security_headers(response):
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' https: data:; style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; "
        "font-src 'self' https://fonts.gstatic.com; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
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
