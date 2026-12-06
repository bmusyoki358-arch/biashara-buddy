import os
import base64
from flask import Flask, request, redirect, url_for, session
from urllib.parse import quote_plus
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'biashara-buddy-secret-123')

# --- Data ---
DEFAULT_IMG = "https://images.unsplash.com/photo-1441986300917-64674bd600d8?w=800"
IMGS = {
    "Beauty": "https://images.unsplash.com/photo-1560066984-138dadb4c035?w=800",
    "Food": "https://images.unsplash.com/photo-1540420773420-3366772f4999?w=800",
    "Fashion": "https://images.unsplash.com/photo-1445205170230-053b83016050?w=800",
    "Services": "https://images.unsplash.com/photo-1581292777908-2c1e5b4b2e2a?w=800"
}
APP_ICON_SVG = "data:image/svg+xml,[STRIPPED]"

shops = [
    {"id": 1, "name": "Neema Salon", "cat": "Beauty", "owner": "Neema", "whatsapp": "254712345678", "till": "123456", "pin_hash": generate_password_hash("1234"), "location": "Ruiru Town, Opposite Equity Bank", "desc": "Braiding, nails & makeup in Ruiru Town", "emoji": "💇🏾‍♀️", "img": IMGS["Beauty"], "views": 24, "products": [{"name": "Braiding", "price": 500, "img": "https://images.unsplash.com/photo-1620331311520-246422fd82f9?w=800"}, {"name": "Manicure", "price": 300, "img": "https://images.unsplash.com/photo-1604654894610-df63bc536371?w=800"}, {"name": "Makeup", "price": 800, "img": "https://images.unsplash.com/photo-1487412947147-5cebf100ffc2?w=800"}]},
    {"id": 2, "name": "Mama Mboga Fresh", "cat": "Food", "owner": "Mama Njeri", "whatsapp": "254722111222", "till": "234567", "pin_hash": generate_password_hash("1234"), "location": "Ruiru Market, Stall 12", "desc": "Fresh vegetables daily, Ruiru Market", "emoji": "🥬", "img": IMGS["Food"], "views": 41, "products": [{"name": "Sukuma Wiki", "price": 50, "img": IMGS["Food"]}, {"name": "Tomatoes 1kg", "price": 120, "img": "https://images.unsplash.com/photo-1592924357228-91a4daadcfea?w=800"}, {"name": "Onions 1kg", "price": 100, "img": "https://images.unsplash.com/photo-1587049352846-4a222e784d38?w=800"}]},
    {"id": 3, "name": "Kipchoge Shoes", "cat": "Fashion", "owner": "Kipchoge", "whatsapp": "254733333444", "till": "345678", "pin_hash": generate_password_hash("1234"), "location": "Kamakwa Market, Ruiru", "desc": "Quality shoes, Kamakwa Market", "emoji": "👟", "img": IMGS["Fashion"], "views": 18, "products": [{"name": "Sneakers", "price": 1500, "img": IMGS["Fashion"]}, {"name": "Official Shoes", "price": 2000, "img": "https://images.unsplash.com/photo-1614252235316-8c857d38b5f4?w=800"}, {"name": "Sandals", "price": 700, "img": "https://images.unsplash.com/photo-1603487742131-4160ec999306?w=800"}]},
    {"id": 4, "name": "Mama Oliech Chapati", "cat": "Food", "owner": "Mama Oliech", "whatsapp": "254744555666", "till": "456789", "pin_hash": generate_password_hash("1234"), "location": "Ruiru Stage, Near Stage", "desc": "Hot chapatis & mandazi, Ruiru Stage", "emoji": "🫓", "img": "https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=800", "views": 35, "products": [{"name": "Chapati x2", "price": 100, "img": "https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=800"}, {"name": "Mandazi x3", "price": 60, "img": "https://images.unsplash.com/photo-1509440159596-0249088772ff?w=800"}, {"name": "Tea + Chapati", "price": 150, "img": "https://images.unsplash.com/photo-1544787219-7f47ccb76574?w=800"}]},
    {"id": 6, "name": "Zawadi Mitumba", "cat": "Fashion", "owner": "Zawadi", "whatsapp": "254766777888", "till": "678901", "pin_hash": generate_password_hash("1234"), "location": "Githurai, Near Market", "desc": "Trendy mitumba, Githurai side", "emoji": "👗", "img": "https://images.unsplash.com/photo-1445205170230-053b83016050?w=800", "views": 29, "products": [{"name": "Denim Jacket", "price": 800, "img": "https://images.unsplash.com/photo-1551028719-00167b16eac5?w=800"}, {"name": "Dress", "price": 500, "img": "https://images.unsplash.com/photo-1595777457583-95e059d581b8?w=800"}, {"name": "T-Shirt", "price": 300, "img": "https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?w=800"}]},
]
sales = [
    {"shop_id": 2, "shop": "Mama Mboga Fresh", "product": "Tomatoes 1kg", "price": 120, "date": "Today", "buyer": "Customer from Ruiru"},
    {"shop_id": 1, "shop": "Neema Salon", "product": "Braiding", "price": 500, "date": "Today", "buyer": "Customer from Githurai"},
    {"shop_id": 3, "shop": "Kipchoge Shoes", "product": "Sneakers", "price": 1500, "date": "Today", "buyer": "Customer from Ruiru"},
    {"shop_id": 4, "shop": "Mama Oliech Chapati", "product": "Chapati x2", "price": 100, "date": "Yesterday", "buyer": "Customer from Ruiru"},
]
reviews = [
    {"shop_id": 1, "name": "Achieng", "stars": 5, "comment": "Best braiding in Ruiru! Neema is so good."},
    {"shop_id": 1, "name": "Kevin", "stars": 4, "comment": "Good nails, price fair."},
    {"shop_id": 2, "name": "Wanjiru", "stars": 5, "comment": "Fresh mboga every morning, I love it."},
    {"shop_id": 4, "name": "Otis", "stars": 5, "comment": "Chapati soft and hot. 10/10"},
    {"shop_id": 3, "name": "Brian", "stars": 4, "comment": "Shoes are original, good price."},
]

# --- NEW: BUSINESS IDEAS + MOTIVATIONS ---
BUSINESS_IDEAS = [
    {"emoji":"🫓","title":"Chapati & Mandazi Stall","cost":"Ksh 2,000","profit":"Ksh 800-1,500 / day","why":"Everyone in Ruiru eats chapati for breakfast & lunch. Low cost, fast selling.","start":"Buy unga, mafuta, jiko. Start at stage in morning."},
    {"emoji":"🥬","title":"Mama Mboga - Fresh Vegetables","cost":"Ksh 3,000","profit":"Ksh 1,000-2,000 / day","why":"Every home needs mboga daily. Buy from Marikiti early, sell in estate.","start":"Start with sukuma, tomatoes, onions. Keep fresh."},
    {"emoji":"💇🏾‍♀️","title":"Braiding & Nails at Home","cost":"Ksh 5,000","profit":"Ksh 1,500-3,000 / day","why":"Girls in Ruiru braid every 2 weeks. No shop needed, start at home.","start":"Buy braids, nail polish. Post photos on WhatsApp Status."},
    {"emoji":"👗","title":"Mitumba - Clothes & Shoes","cost":"Ksh 10,000","profit":"Ksh 2,000-4,000 / day","why":"Mitumba is trending. Buy bale, pick best pieces, sell on Biashara Buddy.","start":"Start with T-shirts & dresses. Take clear photos."},
    {"emoji":"🍳","title":"Smocha - Smokie + Chapati","cost":"Ksh 1,500","profit":"Ksh 700-1,200 / day","why":"Students & workers love smocha for lunch. Very cheap to start.","start":"Buy smokies, chapati. Sell near school / stage."},
    {"emoji":"📱","title":"Phone Accessories & Airtime","cost":"Ksh 5,000","profit":"Ksh 500-1,500 / day","why":"Everyone needs charger, cover, bundles. Small shop, big demand.","start":"Buy covers, chargers from Nairobi. Sell + M-Pesa."},
    {"emoji":"🧃","title":"Fresh Juice & Fruit Salad","cost":"Ksh 4,000","profit":"Ksh 1,000-2,500 / day","why":"Hot weather in Ruiru, people want fresh juice. Healthy = more customers.","start":"Buy blender, fruits. Sell near market / stage."},
    {"emoji":"🧺","title":"Laundry & Ironing Service","cost":"Ksh 2,000","profit":"Ksh 800-2,000 / day","why":"Working people have no time to wash. Pick, wash, return same day.","start":"Start in your estate. Charge per bucket. Use WhatsApp."},
]
MOTIVATIONS = [
    {"quote":"Usikate tamaa. Kila biashara kubwa ilianza na mteja mmoja.","by":"Biashara Buddy","tip":"Today: Message 5 old customers and say 'Karibu tena!'"},
    {"quote":"Customer akirudi mara ya pili, hapo ndio biashara inaanza.","by":"Mama Mboga, Ruiru","tip":"Today: Reply fast on WhatsApp. Fast reply = more sales."},
    {"quote":"Hata kama leo mauzo ni kidogo, kesho inaweza kuwa kubwa. Endelea!","by":"Neema Salon","tip":"Today: Post 1 photo on WhatsApp Status of your best product."},
    {"quote":"Your shop is not small. Your dream is big. Keep showing up every day.","by":"Biashara Buddy","tip":"Today: Add 1 new product or lower price by Ksh 50 to attract buyers."},
    {"quote":"Pesa kidogo kila siku ni bora kuliko pesa kubwa mara moja.","by":"Ruiru Business Tip","tip":"Today: Save Ksh 100 from sales. Small savings build big business."},
]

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

def check_pin(shop, pin):
    if not shop or not pin:
        return False
    if "pin_hash" in shop and shop["pin_hash"]:
        try:
            return check_password_hash(shop["pin_hash"], str(pin))
        except Exception:
            pass
    return str(shop.get("pin", "1234")) == str(pin)

def avg_stars(sid):
    rs = [r for r in reviews if r['shop_id'] == sid]
    if not rs:
        return "⭐ New - No ratings yet"
    avg = sum(r['stars'] for r in rs) / len(rs)
    return f"⭐ {avg:.1f} ({len(rs)} reviews)"

def maps_link(loc):
    return "https://www.google.com/maps/search/?api=1&query=" + loc.replace(' ', '+').replace(',', '%2C')

def ai_tip(sid, s):
    my_sales = [x for x in sales if x.get('shop_id') == sid]
    views = s.get('views', 0)
    if views > 30 and len(my_sales) < 2:
        return "🤖 AI Tip: Many people view your shop but few buy. Try adding better photos, or lower price by Ksh 50-100. Share on WhatsApp Status today!"
    if len(my_sales) >= 3:
        return "🤖 AI Tip: Great! You are selling well. Add 1 more product this week to sell even more."
    if views < 10:
        return "🤖 AI Tip: Few views. Share your shop link on WhatsApp Status + ask 3 friends to share. Add a clear photo."
    return "🤖 AI Tip: Good start! Reply fast on WhatsApp when customers message. Fast replies = more sales."

# --- NEW: SMART NOTIFICATIONS ---
def get_notifications(sid, s):
    my_sales = [x for x in sales if x.get('shop_id') == sid]
    today_sales = [x for x in my_sales if x.get('date') == 'Today']
    total_today = sum(x['price'] for x in today_sales)
    views = s.get('views', 0)
    notifs = []
    # GOOD SALE
    if len(today_sales) >= 3 or total_today >= 1000:
        notifs.append({"type":"good","icon":"🎉","title":"Great Sales Today!","msg":f"You made Ksh {total_today} from {len(today_sales)} sales today! Keep going — share your shop again on Status to sell even more!"})
    # LOW SALE
    if views > 20 and len(today_sales) <= 1:
        notifs.append({"type":"low","icon":"⚠️","title":"Low Sales Alert!","msg":f"{views} people viewed your shop but only {len(today_sales)} bought. Action: Lower price by Ksh 50, add better photo, reply fast on WhatsApp!"})
    if len(today_sales) == 0:
        notifs.append({"type":"low","icon":"📉","title":"No Sales Yet Today","msg":"No sales yet today. Don't worry! Post your shop link on WhatsApp Status + ask 3 friends to share now."})
    # NO VIEWS
    if views < 10:
        notifs.append({"type":"low","icon":"👀","title":"Low Views","msg":"Few people saw your shop. Add a clear photo and share link in 2 estate WhatsApp groups."})
    # GOOD VIEWS
    if views >= 30:
        notifs.append({"type":"good","icon":"👀","title":"Many People Are Watching!","msg":f"{views} people viewed your shop! They are interested — make sure your prices and photos are clear."})
    if not notifs:
        notifs.append({"type":"info","icon":"💡","title":"Keep Going!","msg":"You are doing well. Check Business Ideas page for new ways to grow."})
    return notifs

# --- UPGRADED CSS + LAYOUT ---
CSS = "<style>@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800;900&display=swap');*{box-sizing:border-box}body{font-family:Inter,Arial,sans-serif;margin:0;background:#f6f7fb;color:#0f172a}header{position:sticky;top:0;z-index:20;background:rgba(255,255,255,0.95);backdrop-filter:blur(12px);border-bottom:1px solid #e2e8f0;padding:12px 0}header a{color:#0f172a;text-decoration:none;font-weight:700}.top{max-width:1100px;margin:0 auto;padding:0 16px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}.logo{font-size:20px;font-weight:800;display:flex;align-items:center;gap:8px}.logo span{color:#16a34a}.logo-icon{width:36px;height:36px;background:#16a34a;border-radius:10px;display:inline-flex;align-items:center;justify-content:center;font-size:20px}.menu{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.menu a{padding:9px 14px;border-radius:999px;font-size:14px}.menu a.active{background:#0f172a;color:white}.hero{max-width:1100px;margin:0 auto;padding:22px 16px 10px}.hero-card{background:linear-gradient(135deg,#0f172a,#14532d 60%,#16a34a);color:white;border-radius:24px;padding:26px;box-shadow:0 16px 40px rgba(22,163,74,.25)}.hero-card h1{font-size:32px;line-height:1.1;margin:0;font-weight:900}.hero-card p{opacity:0.9}.search{width:100%;padding:15px 16px;border:1px solid #e2e8f0;border-radius:999px;font-size:16px;margin:16px 0;background:white}.cats{display:flex;gap:8px;flex-wrap:wrap}.cat{background:white;padding:10px 18px;border-radius:999px;text-decoration:none;color:#0f172a;font-weight:600;border:1px solid #e2e8f0}.cat.active{background:#0f172a;color:white}.grid{max-width:1100px;margin:16px auto;padding:0 16px;display:grid;grid-template-columns:1fr 1fr 1fr;gap:16px}@media(max-width:800px){.grid{grid-template-columns:1fr 1fr}}@media(max-width:500px){.grid{grid-template-columns:1fr}.hero-card h1{font-size:26px}}.card{background:white;border-radius:20px;overflow:hidden;box-shadow:0 8px 24px rgba(0,0,0,0.06)}.card img{width:100%;height:180px;object-fit:cover;display:block}.card-body{padding:16px}.badge{background:#dcfce7;color:#166534;padding:5px 11px;border-radius:999px;font-size:12px;font-weight:700}.price{font-size:20px;font-weight:800}.btn{background:#25D366;color:white;padding:13px 16px;border-radius:14px;text-decoration:none;display:block;text-align:center;font-weight:700;margin-top:10px;border:none;width:100%;cursor:pointer}.btn-dark{background:#0f172a}.btn-outline{background:white;border:2px solid #0f172a;color:#0f172a}.btn-mpesa{background:#f0fdf4;border:2px solid #22c55e;color:#166534}.btn-red{background:#ef4444}.upload-box{border:2px dashed #cbd5e1;border-radius:16px;padding:16px;text-align:center;background:#f8fafc}.upload-btn{display:inline-block;background:#0f172a;color:white;padding:12px 18px;border-radius:999px;font-weight:700;margin:6px;cursor:pointer}.upload-btn.green{background:#16a34a}.stat-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin:15px 0}@media(max-width:500px){.stat-grid{grid-template-columns:1fr}}.stat{background:white;padding:18px;border-radius:18px;text-align:center;box-shadow:0 4px 14px rgba(0,0,0,.05)}.stat b{font-size:24px;display:block}.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0}.tab{background:white;padding:12px 18px;border-radius:999px;text-decoration:none;color:#0f172a;font-weight:700;border:1px solid #e2e8f0}.tab.active{background:#0f172a;color:white}.review{background:#f8fafc;padding:14px;border-radius:14px;margin:10px 0}.lock{background:#fef3c7;border:2px solid #f59e0b;padding:14px;border-radius:14px}.catchy{background:linear-gradient(90deg,#0f172a,#16a34a);color:white;text-align:center;padding:22px 16px;border-radius:20px;margin:20px 16px;font-weight:800;font-size:18px}.ai-box{background:#f0fdf4;border:2px solid #22c55e;padding:16px;border-radius:14px;margin:12px 0}input,textarea,select{width:100%;padding:14px;margin:8px 0;border:1px solid #e2e8f0;border-radius:14px;font-size:15px}label{font-weight:600;font-size:14px}small{color:#64748b}footer{text-align:center;padding:10px 16px 24px;color:#64748b}footer a{color:#16a34a;font-weight:700}#preview{width:100%;max-height:220px;object-fit:cover;border-radius:14px;display:none;margin-top:10px}.install-box{background:#0f172a;color:white;padding:16px;border-radius:16px;margin:12px 0}.chat-wrap{max-height:420px;overflow-y:auto;padding:10px;background:#eef2f7;border-radius:16px;display:flex;flex-direction:column;gap:10px}.bubble{max-width:85%;padding:12px 14px;border-radius:16px;font-size:15px;line-height:1.45}.bubble.user{align-self:flex-end;background:#16a34a;color:white;border-bottom-right-radius:4px}.bubble.ai{align-self:flex-start;background:white;border:1px solid #e2e8f0;border-bottom-left-radius:4px}.quick{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.quick button{background:white;border:1px solid #cbd5e1;padding:9px 14px;border-radius:999px;cursor:pointer;font-weight:600}.bar{height:12px;background:#e2e8f0;border-radius:999px;overflow:hidden}.bar-fill{height:100%;background:linear-gradient(90deg,#16a34a,#22c55e);border-radius:999px}.loader{position:fixed;inset:0;background:white;display:none;align-items:center;justify-content:center;z-index:99;font-weight:800}.spinner{width:44px;height:44px;border:4px solid #dcfce7;border-top-color:#16a34a;border-radius:50%;animation:spin 0.8s linear infinite;margin:0 auto 10px}@keyframes spin{to{transform:rotate(360deg)}}.tour-overlay{position:fixed;inset:0;background:rgba(0,0,0,.7);z-index:100;display:none;align-items:flex-end;justify-content:center;padding:16px}.tour-card{background:white;border-radius:20px;padding:22px;max-width:420px;width:100%;text-align:center}.tour-card h2{margin:0 0 8px;font-size:22px}.tour-card p{color:#475569;line-height:1.5}.tour-btns{display:flex;gap:10px;margin-top:16px}.tour-highlight{outline:4px solid #16a34a !important;outline-offset:4px;border-radius:16px !important;position:relative;z-index:101}.tour-fab{position:fixed;bottom:20px;right:20px;z-index:90;background:#16a34a;color:white;border:none;padding:14px 18px;border-radius:999px;font-weight:800;font-size:15px;box-shadow:0 10px 25px rgba(22,163,74,.4);cursor:pointer}.notif-good{background:#f0fdf4;border:2px solid #22c55e;padding:14px;border-radius:14px;margin:10px 0}.notif-low{background:#fef2f2;border:2px solid #ef4444;padding:14px;border-radius:14px;margin:10px 0}.notif-info{background:#eff6ff;border:2px solid #3b82f6;padding:14px;border-radius:14px;margin:10px 0}.idea-card{background:white;border-radius:20px;padding:18px;box-shadow:0 8px 24px rgba(0,0,0,.06)}.idea-card h3{margin:6px 0}.mot-card{background:linear-gradient(135deg,#0f172a,#16a34a);color:white;border-radius:20px;padding:22px;text-align:center}.section-title{font-size:22px;font-weight:900;margin:18px 0 8px}</style>"

def MENU(active):
    def a(url, txt):
        cls = ' active' if active == txt else ''
        return f"<a class='{cls}' href='{url}'>{txt}</a>"
    return f"<header><div class='top'><a class='logo' href='/'><span class='logo-icon'>🛍️</span> Biashara <span>Buddy</span></a><nav class='menu'>{a('/','🏠 Home')}{a('/ai','🤖 AI')}{a('/ideas','💡 Ideas')}{a('/motivation','🔥 Motivation')}{a('/dashboard','🔒 My Dashboard')}{a('/create','+ Create Shop')}{a('/settings','⚙️ Settings')}</nav></div></header>"

FOOTER = "<div class='catchy'>✨ Biashara Buddy — Where Ruiru Shops Shine, Customers Trust, and Business Grows! 🇰🇪<br><small style='color:white;opacity:0.85'>Shop Local. Support Local. Grow Local.</small></div><footer><a href='/privacy'>📜 Privacy</a> • <a href='/ideas'>💡 Business Ideas</a> • <a href='/motivation'>🔥 Motivation</a> • <a href='/ai'>🤖 AI Assistant</a> • Made in Ruiru, Kenya 🇰🇪</footer>"
JS = "<script>function showPreview(input){var f=input.files[0];if(!f)return;var r=new FileReader();r.onload=function(e){var img=document.getElementById('preview');img.src=e.target.result;img.style.display='block';};r.readAsDataURL(f);}var chat=document.getElementById('chatWrap');if(chat){chat.scrollTop=chat.scrollHeight;}var tourSteps=[{title:'👋 Karibu Biashara Buddy!',text:'Let me show you around in 30 seconds. This is where Ruiru shops live. Click Next!',target:null},{title:'🔍 1. Search & Categories',text:'Search for chapati, braiding, viatu... Or tap Food, Beauty, Fashion to filter.',target:'.search'},{title:'🏪 2. View a Shop',text:'Click any shop to see prices, photos, location and ratings.',target:'.grid'},{title:'🤖 3. Ask AI',text:'Our AI speaks English, Swahili & Sheng! Tap AI and type Sasa or Nataka chapati.',target:'.menu'},{title:'💡 4. Ideas & Motivation',text:'New! Check Business Ideas & Motivation for owners. Grow your shop!',target:'.menu'},{title:'💬 5. Order on WhatsApp',text:'Inside a shop, tap Order on WhatsApp. Pay with M-Pesa Till!',target:'.grid'},{title:'🔒 6. Owner Dashboard',text:'Owners login with PIN 1234 to see views, sales, notifications & charts.',target:'.menu'},{title:'✅ You Are Ready!',text:'Asante! Now explore by yourself. Tap Take a Tour anytime at bottom right.',target:null}];var tourIndex=0;function startTour(){tourIndex=0;showTourStep();}function showTourStep(){var step=tourSteps[tourIndex];document.querySelectorAll('.tour-highlight').forEach(e=>e.classList.remove('tour-highlight'));if(step.target){var el=document.querySelector(step.target);if(el){el.classList.add('tour-highlight');el.scrollIntoView({behavior:'smooth',block:'center'});}}document.getElementById('tourTitle').innerText=step.title;document.getElementById('tourText').innerText=step.text;document.getElementById('tourCount').innerText=(tourIndex+1)+' / '+tourSteps.length;document.getElementById('tourOverlay').style.display='flex';document.getElementById('tourNext').innerText=(tourIndex===tourSteps.length-1)?'Finish ✅':'Next →';document.getElementById('tourBack').style.display=(tourIndex===0)?'none':'block';}function tourNext(){if(tourIndex<tourSteps.length-1){tourIndex++;showTourStep();}else{closeTour();}}function tourBack(){if(tourIndex>0){tourIndex--;showTourStep();}}function closeTour(){document.getElementById('tourOverlay').style.display='none';document.querySelectorAll('.tour-highlight').forEach(e=>e.classList.remove('tour-highlight'));localStorage.setItem('bb_tour_seen','1');}setTimeout(function(){if(!localStorage.getItem('bb_tour_seen')){startTour();}},1000);</script><div id='loader' class='loader'><div style='text-align:center'><div class='spinner'></div>Loading Biashara Buddy... 🇰🇪</div></div>"

TOUR_HTML = """
<div id='tourOverlay' class='tour-overlay'><div class='tour-card'><h2 id='tourTitle'>👋 Karibu!</h2><p id='tourText'>Let me show you around...</p><small id='tourCount' style='color:#16a34a;font-weight:700'>1 / 8</small><div class='tour-btns'><button id='tourBack' class='btn btn-outline' onclick='tourBack()' style='margin:0'>← Back</button><button class='btn btn-outline' onclick='closeTour()' style='margin:0'>Skip</button><button id='tourNext' class='btn btn-dark' onclick='tourNext()' style='margin:0'>Next →</button></div></div></div>
<button class='tour-fab' onclick='startTour()'>🧭 Take a Tour</button>
"""

def page(c, active='🏠 Home'):
    head = f"<head><meta name='viewport' content='width=device-width, initial-scale=1'><title>Biashara Buddy - Shop Ruiru</title><meta name='theme-color' content='#16a34a'><meta name='description' content='Biashara Buddy - Shop Ruiru, Order on WhatsApp, Pay with M-Pesa. AI understands English, Swahili & Sheng.'><link rel='icon' href=\"{APP_ICON_SVG}\"><link rel='apple-touch-icon' href=\"{APP_ICON_SVG}\"><link rel='manifest' href='/manifest.json'>{CSS}</head>"
    return "<!DOCTYPE html><html>" + head + "<body>" + MENU(active) + c + TOUR_HTML + FOOTER + JS + "</body></html>"

@app.after_request
def add_cache(resp):
    if request.path in ['/', '/ai']:
        resp.headers['Cache-Control'] = 'public, max-age=30'
    return resp

@app.route('/manifest.json')
def manifest():
    return {"name": "Biashara Buddy", "short_name": "Biashara Buddy", "description": "Shop Ruiru, Order on WhatsApp, Pay with M-Pesa", "start_url": "/", "display": "standalone", "background_color": "#ffffff", "theme_color": "#16a34a", "icons": [{"src": APP_ICON_SVG, "sizes": "512x512", "type": "image/svg+xml", "purpose": "any maskable"}]}, 200, {"Content-Type": "application/json"}

# ===== AI =====
def ai_answer(question):
    q = question.lower().strip()
    q_clean = q.replace('!','').replace('?','').replace('.','').strip()
    greetings = {
        'hi': "Hi! 👋 Karibu Biashara Buddy! Unataka nini leo? Chakula, nywele, nguo, ama kitu ingine?",
        'hello': "Hello! 👋 Welcome to Biashara Buddy! What are you looking for today? Food, hair, clothes, or something else?",
        'hey': "Hey! 👋 Sasa! Uko poa? Niambie unataka nini - natakusaidia kupata duka bora Ruiru!",
        'yo': "Yo! 👋 Mambo! Unadai nini leo? Chakula, braiding, viatu?",
        'sasa': "Sasa! 👋 Poa sana! Karibu Biashara Buddy. Unataka nini leo? Nataka chapati? Braiding? Viatu?",
        'mambo': "Mambo! 👋 Poa! Mimi ni Biashara Buddy AI. Niambie unataka nini - chakula, nywele, nguo?",
        'vipi': "Vipi! 👋 Uko fiti? Unataka nikusaidie kupata nini leo Ruiru?",
        'niaje': "Niaje! 👋 Poa! Unadai nini leo? Food, hair, ama clothes?",
        'habari': "Habari! 👋 Karibu! Unataka chakula, kusuka nywele, nguo, ama kitu ingine?",
        'good morning': "Good morning! ☀️ Karibu! Umeamka poa? Unataka breakfast kama chapati na chai, ama kitu ingine?",
        'poa': "Poa! 👋 Sawa kabisa! Unataka nini leo? Niambie - chakula, nywele, viatu?",
        'asante': "Karibu sana! 😊 Asante kwa kutumia Biashara Buddy. Kama unataka kitu ingine, niambie tu!",
        'thank you': "You're welcome! 😊 Karibu sana! Need anything else? Chakula, nywele, nguo?",
        'thanks': "Karibu! 😊 Anytime! Unataka kitu ingine?",
        'bye': "Bye bye! 👋 Asante kwa kutembelea Biashara Buddy. Karibu tena! Shop Local, Support Local! 🇰🇪",
        'kwaheri': "Kwaheri! 👋 Asante sana! Karibu tena Biashara Buddy!",
    }
    if q_clean in greetings:
        return greetings[q_clean]
    help_phrases = ['help', 'help me', 'saidia', 'nisaidie', 'unisaidie', 'i need help', 'i dont know', "i don't know", 'sijui', 'nataka kusaidiwa', 'help please', 'need help', 'can you help']
    if q_clean in help_phrases or 'nisaidie' in q or 'saidia' in q:
        return "Sawa, nikuhelp aje? 🤔<br><br>Niambie unataka nini:<br>1️⃣ 🍲 <b>Chakula</b><br>2️⃣ 💇🏾‍♀️ <b>Nywele / Beauty</b><br>3️⃣ 👟 <b>Nguo / Viatu</b><br>4️⃣ 💰 <b>Cheap / Bei poa</b><br><br>Andika: <i>'Nataka chapati'</i> ama <i>'Nadai braiding'</i>"
    swahili_map = {'nataka': '', 'nadai': '', 'naomba': '', 'nywele': 'braiding', 'kusuka': 'braiding', 'chakula': 'food', 'njaa': 'food', 'bei': 'price', 'rahisi': 'cheap', 'viatu': 'shoes', 'nguo': 'dress', 'kucha': 'manicure', 'duka': 'shop'}
    q_translated = q
    for sw, en in swahili_map.items():
        if sw in q_translated:
            q_translated = q_translated.replace(sw, en)
    for s in shops:
        for p in s['products']:
            if p['name'].lower() in q or p['name'].lower() in q_translated or q_translated.strip() in p['name'].lower():
                return f"✅ Ndio! {s['name']} iko na {p['name']} kwa Ksh {p['price']}. 📍 {s.get('location','Ruiru')} • {avg_stars(s['id'])} • Till: {s['till']} • Bonyeza View Shop ku-order! Unataka kitu ingine?"
    if 'braiding' in q_translated or 'hair' in q_translated or 'salon' in q_translated or 'beauty' in q_translated:
        return "💇🏾‍♀️ Kwa nywele / beauty, jaribu Neema Salon - Braiding Ksh 500, Manicure Ksh 300, Makeup Ksh 800. Ruiru Town, Opposite Equity Bank. Karibu!"
    if 'food' in q_translated or 'chapati' in q_translated or 'mboga' in q_translated or 'eat' in q_translated:
        return "🍲 Kwa chakula: Mama Oliech - Chapati x2 Ksh 100, Mandazi Ksh 60. Ama Mama Mboga - Tomatoes 1kg Ksh 120. Zote ziko Ruiru!"
    if 'shoes' in q_translated or 'sneaker' in q_translated or 'dress' in q_translated or 'clothes' in q_translated:
        return "👟 Kwa nguo / viatu: Kipchoge Shoes - Sneakers Ksh 1500. Zawadi Mitumba - Dress Ksh 500, Denim Jacket Ksh 800. Bei poa sana!"
    if 'cheap' in q_translated or 'price' in q_translated:
        return "💰 Cheap kabisa: Sukuma Wiki Ksh 50 kwa Mama Mboga, na Chapati x2 Ksh 100 kwa Mama Oliech."
    return "Nimepata maduka mengi! Jaribu: 'nataka braiding', 'nataka chapati', 'nadai viatu', 'cheap food'. Unataka nini leo?"

def ai_description(business, product):
    b = business.lower()
    if 'salon' in b or 'braid' in b or 'beauty' in b:
        return f"✨ {business} - Best {product} in Ruiru! Quality service, fair prices, friendly staff. Walk-ins welcome. Book on WhatsApp today!"
    if 'mboga' in b or 'food' in b or 'chapati' in b:
        return f"🍲 {business} - Fresh & hot {product} daily in Ruiru! Clean, tasty, affordable. Order now on WhatsApp!"
    if 'shoe' in b or 'mitumba' in b or 'fashion' in b:
        return f"👗 {business} - Trendy {product} at best prices in Ruiru! Original quality, new stock every week. Order on WhatsApp!"
    return f"🏪 {business} - Best {product} in Ruiru! Quality, affordable prices, fast service. Order now on WhatsApp!"

# ===== NEW PAGES: IDEAS + MOTIVATION =====
@app.route('/ideas')
def ideas_page():
    cards = ""
    for it in BUSINESS_IDEAS:
        cards += f"<div class='idea-card'><div style='font-size:32px'>{it['emoji']}</div><h3>{it['title']}</h3><p><b>Start:</b> {it['cost']} • <b>Profit:</b> {it['profit']}</p><p>{it['why']}</p><p style='background:#f0fdf4;padding:10px;border-radius:10px'><b>How to start:</b> {it['start']}</p><a class='btn btn-dark' href='/create'>Start This Business →</a></div>"
    h = f"<div class='hero'><div class='hero-card'><h1>💡 Business Ideas for Ruiru</h1><p>Don't know what to sell? Start with these — low cost, high demand, proven in Ruiru!</p></div><div class='grid'>{cards}</div><div class='card'><div class='card-body'><h3>🎯 How to choose?</h3><p>1. Pick what you love<br>2. Start small — Ksh 2,000 is enough<br>3. Create your shop FREE on Biashara Buddy<br>4. Share on WhatsApp Status every morning</p><a class='btn btn-dark' href='/create'>Create My Shop FREE →</a></div></div></div>"
    return page(h, '💡 Ideas')

@app.route('/motivation')
def motivation_page():
    cards = ""
    for m in MOTIVATIONS:
        cards += f"<div class='mot-card'><p style='font-size:20px;line-height:1.5'>\"{m['quote']}\"</p><p><small style='color:white;opacity:.8'>— {m['by']}</small></p><div style='background:rgba(255,255,255,.15);padding:12px;border-radius:12px;margin-top:10px'>✅ <b>Today's Action:</b> {m['tip']}</div></div>"
    h = f"<div class='hero'><div class='hero-card'><h1>🔥 Motivation for Business Owners</h1><p>Biashara ni safari, si sprint. Read one every morning before you open your shop!</p></div><div class='grid'>{cards}</div><div class='card'><div class='card-body'><h3>💪 Remember:</h3><p>• 1 customer today is better than 0<br>• Every big shop in Ruiru started small<br>• Post on WhatsApp Status daily<br>• Reply fast — customers love fast replies</p><a class='btn btn-dark' href='/dashboard'>Check My Dashboard →</a></div></div></div>"
    return page(h, '🔥 Motivation')

@app.route('/privacy')
def privacy():
    h = "<div class='hero'><h1>📜 Privacy Policy</h1><div class='card'><div class='card-body'><p><b>Last Updated:</b> December 2026</p><h3>1. What We Collect</h3><p>Business name, WhatsApp, location, product photos, prices, M-Pesa Till. Customers give name + comment when rating.</p><h3>2. What We NEVER Share</h3><p>Your private dashboard, sales, views, PIN are NEVER shown to others. Only you with PIN can see them. PINs are stored hashed.</p><h3>3. Your Control</h3><p>You can edit or delete your shop in Settings at any time. Keep PIN secret like M-Pesa PIN.</p><a class='btn btn-dark' href='/create'>I Agree - Create My Shop</a></div></div></div>"
    return page(h, '📜 Privacy')

WELCOME_MSG = "Karibu Biashara Buddy! 👋 Mimi ni msaidizi wako. Unataka nini leo?<br><br>🍲 Chakula • 💇🏾‍♀️ Nywele • 👟 Viatu / Nguo<br><br>Andika kama: <b>'Sasa'</b> ama <b>'Nataka chapati'</b> — nitakusaidia!"

@app.route('/ai', methods=['GET', 'POST'])
def ai_page():
    if request.args.get('clear') == '1':
        session.pop('ai_history', None)
        return redirect('/ai')
    if 'ai_history' not in session:
        session['ai_history'] = [{"role": "ai", "text": WELCOME_MSG}]
    if request.method == 'POST':
        q = request.form.get('q', '').strip()
        if q:
            hist = session.get('ai_history', [])
            hist.append({"role": "user", "text": q})
            hist.append({"role": "ai", "text": ai_answer(q)})
            session['ai_history'] = hist[-30:]
        return redirect('/ai')
    hist = session.get('ai_history', [{"role": "ai", "text": WELCOME_MSG}])
    bubbles = ""
    for m in hist:
        cls = "user" if m['role'] == 'user' else "ai"
        label = "🧑 You" if m['role'] == 'user' else "🤖 Biashara Buddy"
        bubbles += f"<div class='bubble {cls}'><b>{label}:</b><br>{m['text']}</div>"
    h = f"<div class='hero'><h1>🤖 Biashara Buddy AI</h1><p>Ask in English, Swahili or Sheng — Chat stays here like WhatsApp!</p><div class='card'><div class='card-body'><div class='chat-wrap' id='chatWrap'>{bubbles}</div><div class='quick'><button onclick=\"document.getElementById('qInput').value='Sasa';document.getElementById('aiForm').submit();\">👋 Sasa</button><button onclick=\"document.getElementById('qInput').value='Nataka chapati';document.getElementById('aiForm').submit();\">🍲 Nataka chapati</button><button onclick=\"document.getElementById('qInput').value='Nadai braiding';document.getElementById('aiForm').submit();\">💇🏾‍♀️ Nadai braiding</button><button onclick=\"document.getElementById('qInput').value='Cheap food';document.getElementById('aiForm').submit();\">💰 Cheap food</button></div><form method='POST' id='aiForm'><input id='qInput' name='q' placeholder='e.g. Sasa / Help / Nataka chapati' required><button class='btn btn-dark' type='submit'>Send ✨</button></form><a class='btn btn-outline' href='/ai?clear=1' style='margin-top:10px'>🗑️ Clear Chat / Start New</a><br><a class='btn btn-outline' href='/ai-description'>✍️ AI Description Writer for Owners →</a></div></div></div>"
    return page(h, '🤖 AI')

@app.route('/ai-description', methods=['GET', 'POST'])
def ai_desc_page():
    out = ""
    if request.method == 'POST':
        out = ai_description(request.form.get('business', 'My Shop'), request.form.get('product', 'Product'))
    h = f"<div class='hero'><h1>✍️ AI Description Writer</h1><p>For owners - AI writes your shop description!</p><div class='card'><div class='card-body'><form method='POST'><label>Business Name</label><input name='business' placeholder='e.g. Neema Salon'><label>What do you sell?</label><input name='product' placeholder='e.g. Braiding'><button class='btn btn-dark' type='submit'>Generate With AI ✨</button></form>"
    if out:
        h += f"<div class='ai-box'><b>🤖 AI Wrote:</b><br>{out}<br><br><small>Copy this and paste it when you create your shop!</small></div>"
    h += "</div></div></div>"
    return page(h, '🤖 AI')

@app.route('/settings', methods=['GET', 'POST'])
def settings():
    msg = ""
    if request.method == 'POST' and request.form.get('app_setting') == '1':
        app_settings['language'] = request.form.get('language', 'English')
        app_settings['theme'] = request.form.get('theme', 'Light')
        app_settings['notifications'] = request.form.get('notifications', 'On')
        msg = "✅ App Settings Saved!"
    if request.method == 'POST' and request.form.get('shop_setting') == '1':
        try:
            sid = int(request.form.get('shop_id', '0'))
        except:
            sid = 0
        s = find_shop_by_id(sid)
        if s and check_pin(s, request.form.get('pin', '')):
            if request.form.get('action') == 'delete':
                shops.remove(s)
                session.clear()
                return redirect('/')
            if request.form.get('new_name', '').strip():
                s['name'] = request.form.get('new_name')
            if request.form.get('new_location', '').strip():
                s['location'] = request.form.get('new_location')
            if request.form.get('new_till', '').strip():
                s['till'] = request.form.get('new_till')
            if request.form.get('new_pin', '').strip():
                s['pin_hash'] = generate_password_hash(request.form.get('new_pin'))
            msg = f"✅ Shop Settings Saved for {s['name']}!"
        else:
            msg = "❌ Wrong PIN - Shop Settings NOT saved."
    opts = ""
    for s in shops:
        opts += f"<option value='{s['id']}'>{s['name']} - {s['owner']}</option>"
    h = f"<div class='hero'><h1>⚙️ Settings</h1><p style='color:green;font-weight:700'>{msg}</p>"
    h += f"<div class='card'><div class='card-body'><h3>📱 App Settings</h3><form method='POST'><input type='hidden' name='app_setting' value='1'><label>Language</label><select name='language'><option {'selected' if app_settings['language']=='English' else ''}>English</option><option {'selected' if app_settings['language']=='Swahili' else ''}>Swahili</option><option {'selected' if app_settings['language']=='Sheng' else ''}>Sheng</option></select><label>Theme</label><select name='theme'><option {'selected' if app_settings['theme']=='Light' else ''}>Light</option><option {'selected' if app_settings['theme']=='Dark' else ''}>Dark</option><option {'selected' if app_settings['theme']=='Green' else ''}>Green</option></select><label>Notifications</label><select name='notifications'><option {'selected' if app_settings['notifications']=='On' else ''}>On</option><option {'selected' if app_settings['notifications']=='Off' else ''}>Off</option></select><button class='btn btn-dark' type='submit'>Save App Settings</button></form></div></div>"
    h += f"<div class='card' style='margin-top:16px'><div class='card-body'><h3>🏪 My Shop Settings (Private - PIN Required)</h3><form method='POST'><input type='hidden' name='shop_setting' value='1'><label>Choose Your Shop</label><select name='shop_id'>{opts}</select><label>Enter Your PIN</label><input name='pin' type='password' placeholder='Your PIN' required><label>New Shop Name</label><input name='new_name' placeholder='Leave blank if no change'><label>New Location</label><input name='new_location' placeholder='Leave blank if no change'><label>New M-Pesa Till</label><input name='new_till' placeholder='Leave blank if no change'><label>Change PIN</label><input name='new_pin' placeholder='e.g. 7777' maxlength='4'><button class='btn btn-dark' type='submit' name='action' value='save'>💾 Save Shop Settings</button><button class='btn btn-red' type='submit' name='action' value='delete' onclick=\"return confirm('Are you sure? This will DELETE your shop forever!')\">🗑️ Delete My Shop</button></form></div></div></div>"
    return page(h, '⚙️ Settings')

@app.route('/')
def home():
    q = request.args.get('q', '').lower(); cat = request.args.get('cat', 'All'); f = shops
    if cat != 'All':
        f = [s for s in f if s['cat'] == cat]
    if q:
        f = [s for s in f if q in s['name'].lower() or q in s['desc'].lower() or any(q in p['name'].lower() for p in s['products'])]
    h = "<div class='hero'><div class='hero-card'><h1>Shop Ruiru.<br>Order on WhatsApp.<br>Pay with M-Pesa.</h1><p>🤖 AI (English + Swahili + Sheng) + 💡 Business Ideas + 🔥 Motivation + 🔔 Sale Alerts + Private Dashboard</p><form method='GET'><input class='search' name='q' placeholder='🔍 Search shops, food, braiding...' value='" + request.args.get('q', '') + "'></form><div class='cats'>"
    for c in ['All', 'Food', 'Beauty', 'Fashion', 'Services']:
        a = ' active' if c == cat else ''
        h += "<a class='cat" + a + "' href='/?cat=" + c + "'>" + c + "</a>"
    h += "</div></div><div style='display:flex;gap:10px;flex-wrap:wrap;margin-top:14px'><a class='btn btn-dark' href='/ai' style='max-width:220px;margin:0'>🤖 Ask AI →</a><a class='btn btn-outline' href='/ideas' style='max-width:220px;margin:0'>💡 Business Ideas</a><a class='btn btn-outline' href='/motivation' style='max-width:220px;margin:0'>🔥 Motivation</a></div><div class='install-box'><b>📱 Add Biashara Buddy to your phone like an App!</b><br><small>Android: Tap ⋮ menu → Add to Home Screen • iPhone: Tap Share → Add to Home Screen</small></div><p><b>" + str(len(f)) + " shops</b> • 📍 Locations • ⭐ Ratings • 📸 Photos • 🤖 AI</p></div><div class='grid'>"
    for s in f:
        h += "<div class='card'><img loading='lazy' src='" + s.get('img', DEFAULT_IMG) + "'><div class='card-body'><span class='badge'>" + s['cat'] + "</span> <span style='float:right'>" + avg_stars(s['id']) + "</span><h2>" + s['emoji'] + " " + s['name'] + "</h2><p>" + s['desc'] + "</p><p>📍 " + s.get('location', 'Ruiru') + "</p><p><small>👀 " + str(s.get('views', 0)) + " views • Till: " + s['till'] + "</small></p><a class='btn' href='/shop/" + str(s['id']) + "'>View Shop →</a></div></div>"
    h += "</div>"
    # NEW: Ideas + Motivation preview on Home for good layout
    h += "<div class='hero'><h2 class='section-title'>💡 Start a Business? Ideas for You</h2><div class='grid'>"
    for it in BUSINESS_IDEAS[:3]:
        h += f"<div class='idea-card'><div style='font-size:28px'>{it['emoji']}</div><h3>{it['title']}</h3><p><b>{it['cost']}</b> • {it['profit']}</p><p>{it['why']}</p></div>"
    h += "</div><a class='btn btn-dark' href='/ideas' style='max-width:320px'>See All 8 Ideas →</a><h2 class='section-title'>🔥 Today's Motivation</h2><div class='mot-card'><p style='font-size:19px'>\"{MOTIVATIONS[0]['quote']}\"</p><p>{MOTIVATIONS[0]['tip']}</p></div><a class='btn btn-outline' href='/motivation' style='max-width:320px'>More Motivation →</a></div>"
    return page(h, '🏠 Home')

@app.route('/shop/<int:shop_id>', methods=['GET', 'POST'])
def shop_page(shop_id):
    s = find_shop_by_id(shop_id)
    if not s:
        return "Shop not found"
    if request.method == 'POST':
        name = request.form.get('rname', 'Customer')
        try:
            stars = int(request.form.get('stars', '5'))
        except:
            stars = 5
        comment = request.form.get('comment', '')
        if comment:
            reviews.append({"shop_id": shop_id, "name": name, "stars": stars, "comment": comment})
        return redirect(url_for('shop_page', shop_id=shop_id))
    s['views'] = s.get('views', 0) + 1
    h = "<div class='hero'><div class='hero-card'><h1>" + s['emoji'] + " " + s['name'] + "</h1><p>" + s['desc'] + "</p><p>📍 <b>" + s.get('location', 'Ruiru') + "</b> • 👀 " + str(s.get('views', 0)) + " views</p><p>" + avg_stars(s['id']) + "</p><p><a href='" + maps_link(s.get('location', 'Ruiru')) + "' target='_blank' style='color:white;text-decoration:underline'>📍 Get Directions →</a></p><a class='btn' href='/dashboard?shop_id=" + str(s['id']) + "' style='max-width:320px'>🔒 Owner Login - Add Product / View Sales</a><a class='btn btn-dark' href='/settings' style='max-width:320px'>⚙️ Settings - Edit / Change PIN</a></div><h3>Products (" + str(len(s['products'])) + ") - All with Photos 📸</h3></div><div class='grid'>"
    for p in s['products']:
        link = '/order/' + str(s['id']) + '/' + p['name'].replace(' ', '-')
        h += "<div class='card'><img loading='lazy' src='" + p.get('img', DEFAULT_IMG) + "'><div class='card-body'><b>" + p['name'] + "</b><div class='price'>Ksh " + str(p['price']) + "</div><a class='btn' href='" + link + "'>💬 Order on WhatsApp</a><div class='btn btn-mpesa'>M-PESA Till: <b>" + s['till'] + "</b></div></div></div>"
    h += "</div><div class='hero'><h2>⭐ Ratings & Comments</h2>"
    rs = [r for r in reviews if r['shop_id'] == shop_id]
    if not rs:
        h += "<p>No reviews yet. Be the first!</p>"
    for r in rs:
        h += "<div class='review'><b>" + r['name'] + "</b> - " + "⭐" * r['stars'] + "<br>" + r['comment'] + "</div>"
    h += "<div class='card'><div class='card-body'><h3>Leave Rating & Comment</h3><form method='POST'><label>Your Name</label><input name='rname' placeholder='e.g. Wanjiru' required><label>Stars</label><select name='stars'><option value='5'>⭐⭐⭐⭐⭐ 5 - Excellent</option><option value='4'>⭐⭐⭐⭐ 4 - Good</option><option value='3'>⭐⭐⭐ 3 - Okay</option><option value='2'>⭐⭐ 2 - Bad</option><option value='1'>⭐ 1 - Poor</option></select><label>Comment</label><textarea name='comment' placeholder='How was it?' required></textarea><button class='btn btn-dark' type='submit'>Post Rating</button></form></div></div></div>"
    return page(h, '🏠 Home')

@app.route('/shop/<int:shop_id>/add-product', methods=['GET', 'POST'])
def add_product(shop_id):
    s = find_shop_by_id(shop_id)
    if not s:
        return redirect('/')
    pin = request.args.get('pin', '') or request.form.get('pin', '') or session.get('pin', '')
    if not check_pin(s, pin):
        h = "<div class='hero'><h1>🔒 Private - Add Product</h1><div class='lock'><b>Only owner can add products.</b> Enter PIN.</div><div class='card'><div class='card-body'><form method='GET'><label>Enter PIN for " + s['name'] + "</label><input name='pin' type='password' placeholder='e.g. 1234' required><button class='btn btn-dark' type='submit'>🔓 Unlock Add Product</button></form></div></div></div>"
        return page(h, '🔒 My Dashboard')
    if request.method == 'POST' and request.form.get('name'):
        name = request.form.get('name', 'New Product')
        try:
            price = int(request.form.get('price', '100'))
        except:
            price = 100
        img = get_img('photo', s.get('img', DEFAULT_IMG))
        s['products'].append({"name": name, "price": price, "img": img})
        return redirect(url_for('shop_page', shop_id=shop_id))
    h = "<div class='hero'><h1>➕ Add Product to " + s['name'] + " (Private)</h1><p>✅ PIN verified.</p><div class='card'><div class='card-body'><form method='POST' enctype='multipart/form-data'><input type='hidden' name='pin' value='" + str(pin) + "'><label>Product Name</label><input name='name' placeholder='e.g. Knotless Braids' required><label>Price</label><input name='price' type='number' placeholder='500' required><label>Photo</label><div class='upload-box'><label class='upload-btn green' for='cam'>📸 Take Photo</label><input id='cam' type='file' name='photo' accept='image/*' capture='environment' onchange='showPreview(this)' style='display:none'><label class='upload-btn' for='file'>📁 Upload From Files</label><input id='file' type='file' name='photo' accept='image/*' onchange='showPreview(this)' style='display:none'><img id='preview'><input name='img' placeholder='OR paste link'></div><button class='btn btn-dark' type='submit'>Add Product</button></form></div></div></div>"
    return page(h, '🔒 My Dashboard')

@app.route('/order/<int:shop_id>/<prod>')
def order(shop_id, prod):
    s = find_shop_by_id(shop_id)
    if not s:
        return redirect('/')
    pn = prod.replace('-', ' ')
    p = next((x for x in s['products'] if x['name'] == pn), None)
    if p:
        sales.append({"shop_id": shop_id, "shop": s['name'], "product": p['name'], "price": p['price'], "date": "Today", "buyer": "Customer from Ruiru"})
    wa = 'https://wa.me/' + s['whatsapp'] + '?text=Hi%20' + quote_plus(s['name']) + '%20I%20want%20' + quote_plus(pn)
    return redirect(wa)

@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    shop_id = request.args.get('shop_id', ''); pin = request.args.get('pin', ''); tab = request.args.get('tab', 'overview')
    if request.method == 'POST':
        shop_id = request.form.get('shop_id', ''); pin = request.form.get('pin', '')
        return redirect(f"/dashboard?shop_id={shop_id}&pin={pin}&tab=overview")
    if not shop_id or not pin:
        opts = ""
        for s in shops:
            opts += f"<option value='{s['id']}'>{s['name']} - {s['owner']}</option>"
        h = "<div class='hero'><h1>🔒 My Private Dashboard</h1><div class='lock'><b>Privacy:</b> Each owner sees ONLY his own shop.</div><div class='card'><div class='card-body'><h3>Login To Your Shop</h3><form method='POST'><label>1. Choose Your Shop</label><select name='shop_id'>" + opts + "</select><label>2. Enter Your Private PIN</label><input name='pin' type='password' placeholder='Enter your PIN' required><small>Demo PIN = <b>1234</b></small><button class='btn btn-dark' type='submit'>🔓 Open My Private Dashboard</button></form></div></div><a class='btn btn-outline' href='/ideas'>💡 Need Ideas? →</a><a class='btn btn-outline' href='/motivation'>🔥 Need Motivation? →</a></div>"
        return page(h, '🔒 My Dashboard')
    try:
        sid = int(shop_id)
    except:
        return redirect('/dashboard')
    s = find_shop_by_id(sid)
    if not s:
        return redirect('/dashboard')
    if not check_pin(s, pin):
        h = "<div class='hero'><div class='card'><div class='card-body'><h2>❌ Wrong PIN</h2><p>Private to <b>" + s['name'] + "</b>.</p><a class='btn btn-dark' href='/dashboard'>Try Again</a></div></div></div>"
        return page(h, '🔒 My Dashboard')
    session['shop_id'] = sid
    session['pin'] = pin
    my_sales = [x for x in sales if x.get('shop_id') == sid]; my_reviews = [r for r in reviews if r['shop_id'] == sid]
    total_today = sum(x['price'] for x in my_sales if x['date'] == 'Today'); total_all = sum(x['price'] for x in my_sales)
    base = f"/dashboard?shop_id={sid}&pin={pin}"
    # NOTIFICATIONS
    notifs = get_notifications(sid, s)
    notif_html = "<h3>🔔 Notifications For You</h3>"
    for n in notifs:
        cls = "notif-good" if n['type']=='good' else ("notif-low" if n['type']=='low' else "notif-info")
        notif_html += f"<div class='{cls}'><b>{n['icon']} {n['title']}</b><br>{n['msg']}</div>"
    # CHART
    max_val = max([s.get('views',0), len(my_sales)*10, total_all//10 if total_all else 1, 1])
    views_pct = min(100, int(s.get('views',0)/max_val*100)) if max_val else 10
    sales_pct = min(100, int(len(my_sales)/5*100)) if my_sales else 5
    rev_pct = min(100, int(total_all/2000*100)) if total_all else 5
    h = f"<div class='hero'><h1>🔒 {s['name']} - Private Dashboard</h1><p>Welcome <b>{s['owner']}</b> • 📍 {s.get('location','')} • Only YOU can see this.</p><div class='ai-box'><b>{ai_tip(sid,s)}</b></div>{notif_html}<div class='tabs'>"
    for t, label in [('overview', '🏠 My Overview'), ('views', '👀 My Views'), ('sales', '🛒 My Sales'), ('reviews', '⭐ My Reviews')]:
        a = ' active' if t == tab else ''
        h += f"<a class='tab{a}' href='{base}&tab={t}'>{label}</a>"
    h += f"</div><a class='btn' href='/shop/{sid}/add-product?pin={pin}' style='max-width:320px'>➕ Add Product (Private)</a><a class='btn btn-dark' href='/settings' style='max-width:320px'>⚙️ Settings - Change PIN / Edit Shop</a><a class='btn btn-outline' href='/ideas' style='max-width:320px'>💡 Business Ideas To Grow →</a><a class='btn btn-outline' href='/motivation' style='max-width:320px'>🔥 Motivation →</a>"
    if tab == 'overview':
        h += f"<div class='stat-grid'><div class='stat'><b>👀 {s.get('views',0)}</b>My Views</div><div class='stat'><b>🛒 {len(my_sales)}</b>My Orders</div><div class='stat'><b>Ksh {total_all}</b>My Revenue</div></div><div class='card'><div class='card-body'><h3>📊 Performance Chart</h3><p>👀 Views: {s.get('views',0)}</p><div class='bar'><div class='bar-fill' style='width:{views_pct}%'></div></div><p>🛒 Orders: {len(my_sales)}</p><div class='bar'><div class='bar-fill' style='width:{sales_pct}%'></div></div><p>💰 Revenue: Ksh {total_all}</p><div class='bar'><div class='bar-fill' style='width:{rev_pct}%'></div></div></div></div>"
    elif tab == 'views':
        h += f"<div class='card'><div class='card-body'><h3>👀 My Views - {s['name']}</h3><p><b>{s.get('views',0)} people</b> viewed YOUR shop.</p><div class='bar'><div class='bar-fill' style='width:{views_pct}%'></div></div></div></div>"
    elif tab == 'sales':
        h += f"<div class='stat-grid'><div class='stat'><b>Ksh {total_today}</b>Today</div><div class='stat'><b>Ksh {total_all}</b>Total</div><div class='stat'><b>{len(my_sales)}</b>Orders</div></div><div class='card'><div class='card-body'><h3>🛒 My Sales Only</h3>"
        if not my_sales:
            h += "<p>No sales yet. Share your shop link on WhatsApp Status!</p>"
        for x in reversed(my_sales):
            h += f"<p>🛒 {x['product']} - <b>Ksh {x['price']}</b> • {x.get('buyer','Customer')} • {x['date']}</p>"
        h += "</div></div>"
    else:
        h += f"<div class='card'><div class='card-body'><h3>⭐ My Reviews Only</h3><p>{avg_stars(sid)}</p>"
        if not my_reviews:
            h += "<p>No reviews yet.</p>"
        for r in my_reviews:
            h += f"<div class='review'><b>{r['name']}</b> - {'⭐'*r['stars']}<br>{r['comment']}</div>"
        h += "</div></div>"
    h += f"<br><a class='btn btn-outline' href='/dashboard'>🔒 Logout / Switch Shop</a></div>"
    return page(h, '🔒 My Dashboard')

@app.route('/create', methods=['GET', 'POST'])
def create():
    if request.method == 'POST':
        if not request.form.get('agree'):
            return "<h2>Please tick 'I accept Privacy Policy' to continue</h2><a href='/create'>Go Back</a>"
        nid = max([x['id'] for x in shops]) + 1 if shops else 1
        name = request.form.get('name', 'My Shop'); whatsapp = request.form.get('whatsapp', '254700000000'); desc = request.form.get('desc', ''); cat = request.form.get('cat', 'Food'); till = request.form.get('till', '000000'); loc = request.form.get('location', 'Ruiru'); pin = request.form.get('pin', '1234'); pn = request.form.get('product', 'Product')
        try:
            pp = int(request.form.get('price', '100'))
        except:
            pp = 100
        img = get_img('photo', IMGS.get(cat, DEFAULT_IMG))
        shops.append({"id": nid, "name": name, "cat": cat, "owner": name, "whatsapp": whatsapp, "till": till, "pin_hash": generate_password_hash(pin), "location": loc, "desc": desc, "emoji": "🏪", "img": img, "views": 0, "products": [{"name": pn, "price": pp, "img": img}]})
        return redirect(f"/dashboard?shop_id={nid}&pin={pin}&tab=overview")
    h = "<div class='hero'><h1>Create Your Shop</h1><div class='card'><div class='card-body'><form method='POST' enctype='multipart/form-data'><label>Business Name</label><input name='name' placeholder='e.g. Neema Salon' required><label>Category</label><select name='cat'><option>Food</option><option>Beauty</option><option>Fashion</option><option>Services</option></select><label>📍 Business Location</label><input name='location' placeholder='e.g. Ruiru Town, Opposite Equity Bank' required><label>WhatsApp Number</label><input name='whatsapp' placeholder='254...' required><label>M-Pesa Till</label><input name='till' placeholder='e.g. 123456'><label>🔒 Set Your Private Dashboard PIN</label><input name='pin' placeholder='e.g. 1234' maxlength='4' required><small>Only YOU will know this PIN. Stored securely hashed.</small><label>Shop Photo 📸</label><div class='upload-box'><label class='upload-btn green' for='cam2'>📸 Take Photo</label><input id='cam2' type='file' name='photo' accept='image/*' capture='environment' onchange='showPreview(this)' style='display:none'><label class='upload-btn' for='file2'>📁 Upload From Files</label><input id='file2' type='file' name='photo' accept='image/*' onchange='showPreview(this)' style='display:none'><img id='preview'><input name='img' placeholder='OR paste photo link'></div><label>Describe business - Or use <a href='/ai-description'>AI Writer ✨</a></label><textarea name='desc' placeholder='What do you sell?'></textarea><label>First Product</label><input name='product' placeholder='e.g. Braiding' required><label>Price</label><input name='price' type='number' placeholder='500' required><div style='background:#f0fdf4;padding:14px;border-radius:12px;margin:10px 0'><label style='display:flex;gap:8px;align-items:center'><input type='checkbox' name='agree' required style='width:20px;height:20px'> I accept the <a href='/privacy' target='_blank'>Privacy Policy</a></label></div><button class='btn btn-dark' type='submit'>Create My Shop - FREE</button></form></div></div></div>"
    return page(h, '+ Create Shop')

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
