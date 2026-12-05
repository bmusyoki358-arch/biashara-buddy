import os
from flask import Flask, request, redirect, url_for
app = Flask(__name__)
shops = [
    {"id": 1, "name": "Neema Salon", "cat": "Beauty", "owner": "Neema", "whatsapp": "254712345678", "till": "123456", "desc": "Braiding, nails & makeup in Ruiru Town", "emoji": "💇🏾‍♀️", "products": [{"name": "Braiding", "price": 500}, {"name": "Manicure", "price": 300}]},
    {"id": 2, "name": "Mama Mboga Fresh", "cat": "Food", "owner": "Mama Njeri", "whatsapp": "254722111222", "till": "234567", "desc": "Fresh vegetables daily, Ruiru Market", "emoji": "🥬", "products": [{"name": "Sukuma Wiki", "price": 50}, {"name": "Tomatoes 1kg", "price": 120}]},
    {"id": 3, "name": "Kipchoge Shoes", "cat": "Fashion", "owner": "Kipchoge", "whatsapp": "254733333444", "till": "345678", "desc": "Quality shoes, Kamakwa Market", "emoji": "👟", "products": [{"name": "Sneakers", "price": 1500}, {"name": "Official Shoes", "price": 2000}]},
    {"id": 4, "name": "Mama Oliech Chapati", "cat": "Food", "owner": "Mama Oliech", "whatsapp": "254744555666", "till": "456789", "desc": "Hot chapatis & mandazi, Ruiru Stage", "emoji": "🫓", "products": [{"name": "Chapati x2", "price": 100}, {"name": "Mandazi x3", "price": 60}]},
    {"id": 5, "name": "Ruiru Cyber Hub", "cat": "Services", "owner": "Brian", "whatsapp": "254755666777", "till": "567890", "desc": "Printing, KRA, HELB & CVs in 10 mins", "emoji": "🖨️", "products": [{"name": "Printing 10 pages", "price": 100}, {"name": "CV Design", "price": 300}]},
    {"id": 6, "name": "Zawadi Mitumba", "cat": "Fashion", "owner": "Zawadi", "whatsapp": "254766777888", "till": "678901", "desc": "Trendy mitumba, Githurai side", "emoji": "👗", "products": [{"name": "Denim Jacket", "price": 800}, {"name": "Dress", "price": 500}]}
]
CSS = "<style>*{box-sizing:border-box}body{font-family:Arial,sans-serif;margin:0;background:#f0f4f0;color:#111}header{background:linear-gradient(90deg,#0a7a3d,#12b76a);color:white;padding:20px}header a{color:white;text-decoration:none;font-weight:bold}.top{max-width:900px;margin:0 auto;display:flex;justify-content:space-between;align-items:center}.hero{max-width:900px;margin:20px auto;padding:0 15px}.hero h1{font-size:32px;margin:5px 0}.hero p{color:#555}.search{width:100%;padding:14px;border:1px solid #ddd;border-radius:12px;font-size:16px;margin:15px 0}.cats{display:flex;gap:8px;flex-wrap:wrap}.cat{background:white;padding:10px 16px;border-radius:20px;text-decoration:none;color:#111;font-weight:bold;border:1px solid #ddd}.cat.active{background:#111;color:white}.container{max-width:900px;margin:20px auto;padding:0 15px;display:grid;grid-template-columns:1fr 1fr;gap:15px}@media(max-width:600px){.container{grid-template-columns:1fr}}.card{background:white;padding:20px;border-radius:16px;box-shadow:0 2px 10px rgba(0,0,0,0.07)}.card h2{margin:5px 0}.badge{background:#e6f7ee;color:#0a7a3d;padding:4px 10px;border-radius:20px;font-size:12px;font-weight:bold}.btn{background:#25D366;color:white;padding:12px 16px;border-radius:10px;text-decoration:none;display:block;text-align:center;font-weight:bold;margin-top:10px}.btn-dark{background:#111}.btn-mpesa{background:#fff;border:2px solid #4CAF50;color:#2e7d32}.btn-mpesa b{color:#111}input,textarea,select{width:100%;padding:13px;margin:8px 0;border:1px solid #ddd;border-radius:10px}footer{text-align:center;padding:20px;color:#888}</style>"
HEADER = "<header><div class='top'><a href='/'>🛍️ Biashara Buddy</a><a href='/create'>+ Create Shop</a></div></header>"
FOOTER = "<footer>Made in Ruiru, Kenya 🇰🇪 | Biashara Buddy</footer>"
def page(content):
    return "<!DOCTYPE html><html><head><meta name='viewport' content='width=device-width, initial-scale=1'><title>Biashara Buddy</title>" + CSS + "</head><body>" + HEADER + content + FOOTER + "</body></html>"
@app.route('/')
def home():
    q = request.args.get('q', '').lower()
    cat = request.args.get('cat', 'All')
    filtered = shops
    if cat != 'All':
        filtered = [s for s in filtered if s['cat'] == cat]
    if q:
        filtered = [s for s in filtered if q in s['name'].lower() or q in s['desc'].lower() or any(q in p['name'].lower() for p in s['products'])]
    html = "<div class='hero'><h1>Find trusted shops in Ruiru</h1><p>Order on WhatsApp. Pay with M-Pesa. No app needed.</p><form method='GET'><input class='search' name='q' placeholder='🔍 Search braiding, tomatoes, shoes...' value='" + request.args.get('q','') + "'></form><div class='cats'>"
    for c in ['All','Food','Beauty','Fashion','Services']:
        active = ' active' if c == cat else ''
        html += "<a class='cat" + active + "' href='/?cat=" + c + "'>" + c + "</a>"
    html += "</div></div><div class='container'>"
    if not filtered:
        html += "<div class='card'><h3>No shops found</h3><p>Try another search or create your shop.</p></div>"
    for s in filtered:
        html += "<div class='card'><span class='badge'>" + s['cat'] + "</span><h2>" + s['emoji'] + " " + s['name'] + "</h2><p>" + s['desc'] + "</p><p><b>Owner:</b> " + s['owner'] + " • <b>Till:</b> " + s['till'] + "</p><a class='btn' href='/shop/" + str(s['id']) + "'>View Shop →</a></div>"
    html += "</div><div class='hero'><div class='card'><h3>Have a business?</h3><p>Create your free page in 1 minute.</p><a class='btn btn-dark' href='/create'>Create My Shop - FREE</a></div></div>"
    return page(html)
@app.route('/shop/<int:shop_id>')
def shop_page(shop_id):
    s = next((x for x in shops if x['id'] == shop_id), None)
    if not s:
        return "Shop not found"
    html = "<div class='hero'><h1>" + s['emoji'] + " " + s['name'] + "</h1><p>" + s['desc'] + "</p><p><b>Owner:</b> " + s['owner'] + "</p><h3>Products</h3>"
    for p in s['products']:
        link = 'https://wa.me/' + s['whatsapp'] + '?text=Hi%20' + s['name'].replace(' ', '%20') + '%20I%20want%20' + p['name'].replace(' ', '%20')
        html += "<div class='card'><b>" + p['name'] + "</b> - Ksh " + str(p['price']) + "<a class='btn' href='" + link + "' target='_blank'>💬 Order on WhatsApp</a><div class='btn btn-mpesa'>M-PESA Till: <b>" + s['till'] + "</b><br><small>Pay then send screenshot on WhatsApp</small></div></div>"
    html += "<br><a href='/'>← Back to all shops</a></div>"
    return page(html)
@app.route('/create', methods=['GET', 'POST'])
def create():
    if request.method == 'POST':
        new_id = max([x['id'] for x in shops]) + 1 if shops else 1
        name = request.form.get('name', 'My Shop')
        whatsapp = request.form.get('whatsapp', '254700000000')
        desc = request.form.get('desc', '')
        cat = request.form.get('cat', 'Food')
        till = request.form.get('till', '000000')
        prod_name = request.form.get('product', 'Product')
        try:
            prod_price = int(request.form.get('price', '100'))
        except:
            prod_price = 100
        shops.append({"id": new_id, "name": name, "cat": cat, "owner": name, "whatsapp": whatsapp, "till": till, "desc": desc, "emoji": "🏪", "products": [{"name": prod_name, "price": prod_price}]})
        return redirect(url_for('shop_page', shop_id=new_id))
    html = "<div class='hero'><h1>Create Your Shop</h1><div class='card'><form method='POST'><label>Business Name</label><input name='name' placeholder='e.g. Neema Salon' required><label>Category</label><select name='cat'><option>Food</option><option>Beauty</option><option>Fashion</option><option>Services</option></select><label>WhatsApp Number</label><input name='whatsapp' placeholder='254...' required><label>M-Pesa Till Number</label><input name='till' placeholder='e.g. 123456'><label>Describe your business</label><textarea name='desc' placeholder='What do you sell? Where in Ruiru?'></textarea><label>Product Name</label><input name='product' placeholder='e.g. Braiding' required><label>Price (Ksh)</label><input name='price' type='number' placeholder='500' required><button class='btn btn-dark' type='submit'>Create My Shop - FREE</button></form></div></div>"
    return page(html)
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
