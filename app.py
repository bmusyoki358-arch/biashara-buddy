import os
from flask import Flask, request, redirect, url_for
app = Flask(__name__)

DEFAULT_IMG = "https://images.unsplash.com/photo-1441986300917-64674bd600d8?w=800"
IMGS = {
 "Beauty": "https://images.unsplash.com/photo-1560066984-138dadb4c035?w=800",
 "Food": "https://images.unsplash.com/photo-1540420773420-3366772f4999?w=800",
 "Fashion": "https://images.unsplash.com/photo-1445205170230-053b83016050?w=800",
 "Services": "https://images.unsplash.com/photo-1581292777908-2c1e5b4b2e2a?w=800",
}

shops = [
 {"id":1,"name":"Neema Salon","cat":"Beauty","owner":"Neema","whatsapp":"254712345678","till":"123456","desc":"Braiding, nails & makeup in Ruiru Town","emoji":"💇🏾‍♀️","img":IMGS["Beauty"],"products":[{"name":"Braiding","price":500,"img":"https://images.unsplash.com/photo-1620331311520-246422fd82f9?w=800"},{"name":"Manicure","price":300,"img":"https://images.unsplash.com/photo-1604654894610-df63bc536371?w=800"}]},
 {"id":2,"name":"Mama Mboga Fresh","cat":"Food","owner":"Mama Njeri","whatsapp":"254722111222","till":"234567","desc":"Fresh vegetables daily, Ruiru Market","emoji":"🥬","img":IMGS["Food"],"products":[{"name":"Sukuma Wiki","price":50,"img":"https://images.unsplash.com/photo-1540420773420-3366772f4999?w=800"},{"name":"Tomatoes 1kg","price":120,"img":"https://images.unsplash.com/photo-1592924357228-91a4daadcfea?w=800"}]},
 {"id":3,"name":"Kipchoge Shoes","cat":"Fashion","owner":"Kipchoge","whatsapp":"254733333444","till":"345678","desc":"Quality shoes, Kamakwa Market","emoji":"👟","img":IMGS["Fashion"],"products":[{"name":"Sneakers","price":1500,"img":"https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=800"},{"name":"Official Shoes","price":2000,"img":"https://images.unsplash.com/photo-1614252235316-8c857d38b5f4?w=800"}]},
 {"id":4,"name":"Mama Oliech Chapati","cat":"Food","owner":"Mama Oliech","whatsapp":"254744555666","till":"456789","desc":"Hot chapatis & mandazi, Ruiru Stage","emoji":"🫓","img":IMGS["Food"],"products":[{"name":"Chapati x2","price":100,"img":"https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=800"},{"name":"Mandazi x3","price":60,"img":"https://images.unsplash.com/photo-1509440159596-0249088772ff?w=800"}]},
 {"id":5,"name":"Ruiru Cyber Hub","cat":"Services","owner":"Brian","whatsapp":"254755666777","till":"567890","desc":"Printing, KRA, HELB & CVs in 10 mins","emoji":"🖨️","img":IMGS["Services"],"products":[{"name":"Printing 10 pages","price":100,"img":"https://images.unsplash.com/photo-1562654501-a0ccc0fc3a56?w=800"},{"name":"CV Design","price":300,"img":"https://images.unsplash.com/photo-1586281380349-632531db7ed4?w=800"}]},
 {"id":6,"name":"Zawadi Mitumba","cat":"Fashion","owner":"Zawadi","whatsapp":"254766777888","till":"678901","desc":"Trendy mitumba, Githurai side","emoji":"👗","img":IMGS["Fashion"],"products":[{"name":"Denim Jacket","price":800,"img":"https://images.unsplash.com/photo-1551028719-00167b16eac5?w=800"},{"name":"Dress","price":500,"img":"https://images.unsplash.com/photo-1595777457583-95e059d581b8?w=800"}]},
]
sales = [
 {"shop":"Mama Mboga Fresh","product":"Tomatoes 1kg","price":120,"date":"Today"},
 {"shop":"Neema Salon","product":"Braiding","price":500,"date":"Today"},
 {"shop":"Kipchoge Shoes","product":"Sneakers","price":1500,"date":"Today"},
 {"shop":"Mama Oliech Chapati","product":"Chapati x2","price":100,"date":"Yesterday"},
 {"shop":"Zawadi Mitumba","product":"Dress","price":500,"date":"Yesterday"},
]

CSS = "<style>@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap');*{box-sizing:border-box}body{font-family:Inter,Arial,sans-serif;margin:0;background:#f6f7fb;color:#0f172a}header{position:sticky;top:0;z-index:10;background:rgba(255,255,255,0.9);backdrop-filter:blur(12px);border-bottom:1px solid #e2e8f0;padding:14px 0}header a{color:#0f172a;text-decoration:none;font-weight:800}.top{max-width:1100px;margin:0 auto;padding:0 16px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}.logo{font-size:20px}.logo span{color:#16a34a}.pill{background:#0f172a;color:white!important;padding:10px 16px;border-radius:999px;font-size:14px}.hero{max-width:1100px;margin:0 auto;padding:28px 16px 10px}.hero-card{background:linear-gradient(135deg,#0f172a,#14532d 60%,#16a34a);color:white;border-radius:24px;padding:28px;box-shadow:0 20px 40px rgba(0,0,0,0.15)}.hero-card h1{font-size:34px;line-height:1.1;margin:0}.hero-card p{opacity:0.85}.search{width:100%;padding:15px 16px;border:1px solid #e2e8f0;border-radius:999px;font-size:16px;margin:18px 0;background:white;box-shadow:0 4px 14px rgba(0,0,0,0.05)}.cats{display:flex;gap:8px;flex-wrap:wrap}.cat{background:white;padding:10px 18px;border-radius:999px;text-decoration:none;color:#0f172a;font-weight:600;border:1px solid #e2e8f0;box-shadow:0 2px 6px rgba(0,0,0,0.04)}.cat.active{background:#0f172a;color:white}.grid{max-width:1100px;margin:18px auto;padding:0 16px;display:grid;grid-template-columns:1fr 1fr 1fr;gap:18px}@media(max-width:800px){.grid{grid-template-columns:1fr 1fr}}@media(max-width:500px){.grid{grid-template-columns:1fr}.hero-card h1{font-size:26px}}.card{background:white;border-radius:22px;overflow:hidden;box-shadow:0 8px 24px rgba(0,0,0,0.06);transition:0.2s}.card:hover{transform:translateY(-4px);box-shadow:0 16px 32px rgba(0,0,0,0.1)}.card img{width:100%;height:190px;object-fit:cover;display:block}.card-body{padding:16px}.badge{background:#dcfce7;color:#166534;padding:5px 11px;border-radius:999px;font-size:12px;font-weight:700}.price{font-size:20px;font-weight:800}.btn{background:#25D366;color:white;padding:13px 16px;border-radius:14px;text-decoration:none;display:block;text-align:center;font-weight:700;margin-top:10px}.btn-dark{background:#0f172a}.btn-outline{background:white;border:2px solid #0f172a;color:#0f172a}.btn-mpesa{background:#f0fdf4;border:2px solid #22c55e;color:#166534}.stat-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin:15px 0}@media(max-width:500px){.stat-grid{grid-template-columns:1fr}}.stat{background:white;padding:20px;border-radius:18px;text-align:center;box-shadow:0 4px 12px rgba(0,0,0,0.05)}.stat b{font-size:26px;display:block}.bar{height:16px;background:#e2e8f0;border-radius:999px;margin:6px 0;overflow:hidden}.bar-fill{height:100%;background:linear-gradient(90deg,#22c55e,#0f172a)}input,textarea,select{width:100%;padding:14px;margin:8px 0;border:1px solid #e2e8f0;border-radius:14px;font-size:15px}label{font-weight:600;font-size:14px}small{color:#64748b}footer{text-align:center;padding:24px;color:#94a3b8}</style>"
HEADER = "<header><div class='top'><a class='logo' href='/'>🛍️ Biashara <span>Buddy</span></a><div style='display:flex;gap:8px;align-items:center'><a href='/dashboard'>📊 Dashboard</a><a class='pill' href='/create'>+ Create Shop</a></div></div></header>"
FOOTER = "<footer>Made in Ruiru, Kenya 🇰🇪 • Biashara Buddy • WhatsApp + M-Pesa for every business</footer>"
def page(c):
    return "<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width, initial-scale=1'><title>Biashara Buddy - Ruiru Shops</title>" + CSS + "</head><body>" + HEADER + c + FOOTER + "</body></html>"

@app.route('/')
def home():
    q = request.args.get('q','').lower()
    cat = request.args.get('cat','All')
    f = shops
    if cat != 'All':
        f = [s for s in f if s['cat']==cat]
    if q:
        f = [s for s in f if q in s['name'].lower() or q in s['desc'].lower() or any(q in p['name'].lower() for p in s['products'])]
    h = "<div class='hero'><div class='hero-card'><h1>Shop Ruiru.<br>Order on WhatsApp.<br>Pay with M-Pesa.</h1><p>Real photos. Real owners. No app needed. Trusted shops near you.</p><form method='GET'><input class='search' name='q' placeholder='🔍 Search braiding, tomatoes, shoes, chapati...' value='"+request.args.get('q','')+"'></form><div class='cats'>"
    for c in ['All','Food','Beauty','Fashion','Services']:
        a = ' active' if c==cat else ''
        h += "<a class='cat"+a+"' href='/?cat="+c+"'>"+c+"</a>"
    h += "</div></div><p style='margin-top:16px'><b>"+str(len(f))+" shops found</b> • ⭐ 4.8 rating • 🚀 Free delivery in Ruiru Town</p></div><div class='grid'>"
    if not f:
        h += "<div class='card'><div class='card-body'><h3>No shops found</h3></div></div>"
    for s in f:
        h += "<div class='card'><img src='"+s.get('img',DEFAULT_IMG)+"'><div class='card-body'><span class='badge'>"+s['cat']+"</span> <span style='float:right'>⭐ 4.9</span><h2>"+s['emoji']+" "+s['name']+"</h2><p>"+s['desc']+"</p><p><small>Owner: "+s['owner']+" • M-Pesa Till: "+s['till']+"</small></p><a class='btn' href='/shop/"+str(s['id'])+"'>View Products →</a></div></div>"
    h += "</div><div class='hero'><div class='card'><div class='card-body'><h3>Have a business in Ruiru?</h3><p>Create your shop, add your products + photos, and get WhatsApp orders today.</p><a class='btn btn-dark' href='/create'>Create My Shop - FREE</a></div></div></div>"
    return page(h)

@app.route('/shop/<int:shop_id>')
def shop_page(shop_id):
    s = next((x for x in shops if x['id']==shop_id), None)
    if not s:
        return "Shop not found"
    h = "<div class='hero'><div class='hero-card'><h1>"+s['emoji']+" "+s['name']+"</h1><p>"+s['desc']+"</p><p><b>Owner:</b> "+s['owner']+" • <b>Till:</b> "+s['till']+"</p><a class='btn' href='/shop/"+str(s['id'])+"/add-product' style='max-width:300px'>+ Add My Product & Photo</a></div><h3 style='margin-top:20px'>Products ("+str(len(s['products']))+")</h3><p><small>Are you the owner? Click Add Product to add your own photo & price.</small></p></div><div class='grid'>"
    for p in s['products']:
        link = '/order/'+str(s['id'])+'/'+p['name'].replace(' ','-')
        h += "<div class='card'><img src='"+p.get('img',DEFAULT_IMG)+"'><div class='card-body'><b>"+p['name']+"</b><div class='price'>Ksh "+str(p['price'])+"</div><a class='btn' href='"+link+"'>💬 Order on WhatsApp</a><div class='btn btn-mpesa'>M-PESA Till: <b>"+s['till']+"</b></div></div></div>"
    h += "</div><div class='hero'><a class='btn btn-outline' href='/'>← Back to all shops</a> <a class='btn btn-dark' href='/dashboard'>📊 View My Dashboard</a></div>"
    return page(h)

@app.route('/shop/<int:shop_id>/add-product', methods=['GET','POST'])
def add_product(shop_id):
    s = next((x for x in shops if x['id']==shop_id), None)
    if not s:
        return redirect('/')
    if request.method == 'POST':
        name = request.form.get('name','New Product')
        try:
            price = int(request.form.get('price','100'))
        except:
            price = 100
        img = request.form.get('img','').strip()
        if not img:
            img = s.get('img', DEFAULT_IMG)
        s['products'].append({"name":name,"price":price,"img":img})
        return redirect(url_for('shop_page', shop_id=shop_id))
    h = "<div class='hero'><h1>➕ Add Product to "+s['name']+"</h1><div class='card'><div class='card-body'><form method='POST'><label>Product Name</label><input name='name' placeholder='e.g. Jumbo Braiding' required><label>Price (Ksh)</label><input name='price' type='number' placeholder='500' required><label>Photo Link (Paste Image Link)</label><input name='img' placeholder='https://... paste your photo link here'><small>How to get link: Google -> Search your product -> Hold photo -> Copy Image Link -> Paste here. Or leave empty to use shop photo.</small><br><br><label>Or choose a sample photo:</label><select onchange=\"document.querySelector('[name=img]').value=this.value\"><option value=''>-- Choose --</option><option value='https://images.unsplash.com/photo-1560066984-138dadb4c035?w=800'>Salon / Beauty</option><option value='https://images.unsplash.com/photo-1540420773420-3366772f4999?w=800'>Vegetables / Food</option><option value='https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=800'>Shoes</option><option value='https://images.unsplash.com/photo-1509440159596-0249088772ff?w=800'>Bread / Chapati</option><option value='https://images.unsplash.com/photo-1445205170230-053b83016050?w=800'>Clothes / Mitumba</option></select><button class='btn btn-dark' type='submit'>Add Product - Show to Customers</button></form></div></div></div>"
    return page(h)

@app.route('/order/<int:shop_id>/<prod>')
def order(shop_id, prod):
    s = next((x for x in shops if x['id']==shop_id), None)
    if not s:
        return redirect('/')
    pn = prod.replace('-',' ')
    p = next((x for x in s['products'] if x['name']==pn), None)
    if p:
        sales.append({"shop":s['name'],"product":p['name'],"price":p['price'],"date":"Today"})
    wa = 'https://wa.me/'+s['whatsapp']+'?text=Hi%20'+s['name'].replace(' ','%20')+'%20I%20want%20'+pn.replace(' ','%20')
    return redirect(wa)

@app.route('/dashboard')
def dashboard():
    today = [x for x in sales if x['date']=='Today']
    total_today = sum(x['price'] for x in today)
    total_all = sum(x['price'] for x in sales)
    per = {}
    for x in sales:
        per[x['shop']] = per.get(x['shop'],0)+x['price']
    h = "<div class='hero'><h1>📊 Owner Dashboard</h1><p>Your daily sales from Biashara Buddy</p><div class='stat-grid'><div class='stat'><b>Ksh "+str(total_today)+"</b>Today's Sales</div><div class='stat'><b>Ksh "+str(total_all)+"</b>Total Revenue</div><div class='stat'><b>"+str(len(sales))+"</b>Total Orders</div></div><div class='card'><div class='card-body'><h3>Sales By Shop</h3>"
    mx = max(per.values()) if per else 1
    for k,v in sorted(per.items(), key=lambda x:-x[1]):
        h += "<p><b>"+k+"</b> - Ksh "+str(v)+"</p><div class='bar'><div class='bar-fill' style='width:"+str(int(v*100/mx))+"%'></div></div>"
    h += "</div></div><br><div class='card'><div class='card-body'><h3>Recent Orders</h3>"
    for x in reversed(sales):
        h += "<p>🛒 "+x['shop']+" - "+x['product']+" - <b>Ksh "+str(x['price'])+"</b> • "+x['date']+"</p>"
    h += "</div></div></div>"
    return page(h)

@app.route('/create', methods=['GET','POST'])
def create():
    if request.method=='POST':
        nid = max([x['id'] for x in shops])+1 if shops else 1
        name = request.form.get('name','My Shop')
        whatsapp = request.form.get('whatsapp','254700000000')
        desc = request.form.get('desc','')
        cat = request.form.get('cat','Food')
        till = request.form.get('till','000000')
        pn = request.form.get('product','Product')
        try:
            pp = int(request.form.get('price','100'))
        except:
            pp = 100
        img = request.form.get('img','').strip() or IMGS.get(cat, DEFAULT_IMG)
        shops.append({"id":nid,"name":name,"cat":cat,"owner":name,"whatsapp":whatsapp,"till":till,"desc":desc,"emoji":"🏪","img":img,"products":[{"name":pn,"price":pp,"img":img}]})
        return redirect(url_for('shop_page', shop_id=nid))
    h = "<div class='hero'><h1>Create Your Shop</h1><div class='card'><div class='card-body'><form method='POST'><label>Business Name</label><input name='name' placeholder='e.g. Neema Salon' required><label>Category</label><select name='cat'><option>Food</option><option>Beauty</option><option>Fashion</option><option>Services</option></select><label>WhatsApp Number</label><input name='whatsapp' placeholder='254...' required><label>M-Pesa Till</label><input name='till' placeholder='e.g. 123456'><label>Shop Photo Link (optional)</label><input name='img' placeholder='Paste photo link - or leave empty'><label>Describe business</label><textarea name='desc' placeholder='What do you sell? Where in Ruiru?'></textarea><label>First Product</label><input name='product' placeholder='e.g. Braiding' required><label>Price</label><input name='price' type='number' placeholder='500' required><button class='btn btn-dark' type='submit'>Create My Shop - FREE</button></form></div></div></div>"
    return page(h)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
