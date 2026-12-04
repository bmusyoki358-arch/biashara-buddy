import os
from flask import Flask, request, redirect, url_for
app = Flask(__name__)
shops = [
    {"id": 1, "name": "Neema Salon", "owner": "Neema", "whatsapp": "254712345678", "desc": "Braiding, nails & makeup in Ruiru", "products": [{"name": "Braiding", "price": 500}]},
    {"id": 2, "name": "Mama Mboga Fresh", "owner": "Mama Njeri", "whatsapp": "254722111222", "desc": "Fresh vegetables daily, Ruiru Market", "products": [{"name": "Sukuma Wiki", "price": 50}]},
    {"id": 3, "name": "Kipchoge Shoes", "owner": "Kipchoge", "whatsapp": "254733333444", "desc": "Quality second-hand shoes", "products": [{"name": "Sneakers", "price": 1500}]}
]
BASE = '<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><title>Biashara Buddy</title><style>body{font-family:Arial;margin:0;background:#f6f6f6}header{background:#111;color:white;padding:18px;display:flex;justify-content:space-between}header a{color:white;text-decoration:none;font-weight:bold}.container{max-width:800px;margin:20px auto;padding:0 15px}.card{background:white;padding:20px;border-radius:12px;margin-bottom:15px}.btn{background:#25D366;color:white;padding:12px 18px;border-radius:8px;text-decoration:none;display:inline-block;font-weight:bold}input,textarea{width:100%;padding:12px;margin:8px 0;border:1px solid #ddd;border-radius:8px;box-sizing:border-box}</style></head><body><header><a href="/">Biashara Buddy</a><a href="/create">+ Create Shop</a></header><div class="container">'
FOOTER = '</div><footer style="text-align:center;padding:20px;color:#666">Made in Ruiru, Kenya</footer></body></html>'
@app.route('/')
def home():
    html = BASE + '<h1>Find Shops in Ruiru</h1><p>Order directly on WhatsApp.</p>'
    for s in shops:
        html += '<div class="card"><h2>' + s["name"] + '</h2><p>' + s["desc"] + '</p><a class="btn" href="/shop/' + str(s["id"]) + '">View Shop</a></div>'
    html += '<div class="card"><h3>Have a business?</h3><a class="btn" href="/create">Create My Shop</a></div>'
    return html + FOOTER
@app.route('/shop/<int:shop_id>')
def shop_page(shop_id):
    s = next((x for x in shops if x["id"] == shop_id), None)
    if not s:
        return "Shop not found"
    html = BASE + '<h1>' + s["name"] + '</h1><p>' + s["desc"] + '</p><h3>Products</h3>'
    for p in s["products"]:
        link = 'https://wa.me/' + s["whatsapp"] + '?text=Hi%20I%20want%20' + p["name"].replace(" ", "%20")
        html += '<div class="card"><b>' + p["name"] + '</b> - Ksh ' + str(p["price"]) + '<br><br><a class="btn" href="' + link + '" target="_blank">Order on WhatsApp</a></div>'
    return html + FOOTER + '<a href="/">Back</a>'
@app.route('/create', methods=['GET', 'POST'])
def create():
    if request.method == 'POST':
        new_id = max([x["id"] for x in shops]) + 1 if shops else 1
        name = request.form.get('name', 'My Shop')
        whatsapp = request.form.get('whatsapp', '254700000000')
        desc = request.form.get('desc', '')
        prod_name = request.form.get('product', 'Product')
        try:
            prod_price = int(request.form.get('price', '100'))
        except:
            prod_price = 100
        shops.append({"id": new_id, "name": name, "owner": name, "whatsapp": whatsapp, "desc": desc, "products": [{"name": prod_name, "price": prod_price}]})
        return redirect(url_for('shop_page', shop_id=new_id))
    html = BASE + '<h1>Create Your Shop</h1><div class="card"><form method="POST"><label>Business Name</label><input name="name" placeholder="e.g. Neema Salon" required><label>WhatsApp Number</label><input name="whatsapp" placeholder="254..." required><label>Describe your business</label><textarea name="desc"></textarea><label>Product Name</label><input name="product" placeholder="e.g. Braiding" required><label>Price (Ksh)</label><input name="price" type="number" placeholder="500" required><button class="btn" type="submit">Create My Shop - FREE</button></form></div>'
    return html + FOOTER
if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
