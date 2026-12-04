import zipfile

app_py_content = '''from flask import Flask, request, redirect, url_for
from urllib.parse import quote

app = Flask(__name__)

# In-memory store for businesses
businesses = {
    'neema-salon': {
        'name': 'Neema Salon',
        'whatsapp': '254700000000',
        'description': 'Professional hair and beauty salon.',
        'location': 'Ruiru Town',
        'products': [
            {'name': 'Haircut', 'price': 500},
            {'name': 'Manicure', 'price': 700},
            {'name': 'Facial', 'price': 1000},
        ],
    },
    'mama-mboga-fresh': {
        'name': 'Mama Mboga Fresh',
        'whatsapp': '254711111111',
        'description': 'Fresh fruits and vegetables straight from the farm.',
        'location': 'Kiambu Road, Ruiru',
        'products': [
            {'name': 'Tomatoes (kg)', 'price': 150},
            {'name': 'Spinach (bundle)', 'price': 80},
            {'name': 'Avocados (each)', 'price': 100},
        ],
    },
    'kipchoge-shoes': {
        'name': 'Kipchoge Shoes',
        'whatsapp': '254722222222',
        'description': 'Quality footwear for all ages.',
        'location': 'Kamakwa Market, Ruiru',
        'products': [
            {'name': 'Running Shoes', 'price': 3000},
            {'name': 'Casual Shoes', 'price': 2500},
            {'name': 'Kids Shoes', 'price': 1500},
        ],
    },
}

def slugify(name):
    return name.lower().replace(' ', '-')


@app.route('/')
def home():
    return '''
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Biashara Buddy - Kenyan Small Business Websites</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@400;700&display=swap');
  * {
    box-sizing: border-box;
  }
  body {
    margin: 0; font-family: 'Montserrat', sans-serif; background-color: #f6f9f4; color: #222;
    display: flex; flex-direction: column; min-height: 100vh;
  }
  header {
    background: linear-gradient(90deg, #3c6e47, #225522);
    color: #d1f2d1;
    padding: 2rem 1rem; text-align: center;
  }
  header h1 {
    font-size: 2.4rem;
    margin-bottom: 0.5rem;
  }
  header p {
    font-size: 1.2rem;
    margin-top: 0;
    margin-bottom: 1.5rem;
  }
  .whatsapp-btn {
    background-color: #25d366; 
    color: white; 
    font-weight: 700; 
    font-size: 1.3rem;
    padding: 12px 24px;
    border: none; 
    border-radius: 50px;
    cursor: pointer;
    box-shadow: 0 6px 8px rgba(37, 211, 102, 0.5);
    text-decoration:none;
    display: inline-flex; 
    align-items:center;
    justify-content:center;
  }
  .whatsapp-btn svg {
    width: 24px; height: 24px;
    margin-right: 8px;
  }
  main {
    flex-grow: 1;
    padding: 2rem 1rem;
    max-width: 960px;
    margin: 0 auto;
  }
  section.features {
    margin-top: 3rem;
  }
  .feature-list {
    display: flex;
    flex-wrap: wrap;
    gap: 1.5rem;
    justify-content: center;
  }
  .feature {
    background: white; 
    box-shadow: 0 2px 6px rgba(0,0,0,0.1);
    flex: 1 1 280px;
    padding: 1.5rem;
    border-radius: 12px;
    text-align: center;
  }
  .feature h3 {
    color: #225522;
    margin-bottom: 0.8rem;
  }
  section.examples {
    margin-top: 4rem;
  }
  .business-examples {
    display: flex;
    flex-wrap: wrap;
    gap: 1.5rem;
    justify-content: center;
  }
  .business-card {
    background: white;
    border-radius: 12px;
    padding: 1rem;
    flex: 1 1 280px;
    box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .business-card h4 {
    color: #225522;
    margin-top: 0; margin-bottom: 0.5rem;
  }
  .business-card p {
    margin: 0.3rem 0;
    flex-grow: 1;
  }
  .nav-links {
    text-align: center;
    margin-top: 3rem;
  }
  .nav-links a {
    background-color: #225522;
    color: #d1f2d1;
    font-weight: 700;
    padding: 0.8rem 1.8rem;
    margin: 0 0.6rem;
    border-radius: 30px;
    text-decoration: none;
    display: inline-block;
    transition: background-color 0.3s ease;
  }
  .nav-links a:hover {
    background-color: #3c6e47;
  }
  footer {
    background-color: #222;
    color: #a2a2a2;
    text-align: center;
    padding: 1rem;
    font-size: 0.9rem;
    margin-top: auto;
  }
  @media (max-width: 600px) {
    .feature-list, .business-examples {
      flex-direction: column;
      align-items: center;
    }
  }
</style>
</head>
<body>

<header>
  <h1>Create Your Business Website in 1 Minute</h1>
  <p>Your local Kenyan business website builder in Ruiru</p>
  <a class="whatsapp-btn" href="https://wa.me/254700000000" target="_blank" rel="noopener noreferrer" aria-label="WhatsApp Contact">
    <svg aria-hidden="true" focusable="false" viewBox="0 0 24 24" fill="white" xmlns="http://www.w3.org/2000/svg"><path d="M20.52 3.48A11.973 11.973 0 0012 0C5.373 0 0 5.373 0 12c0 2.11.552 4.108 1.52 5.863L0 24l6.373-1.48A11.973 11.973 0 0012 24c6.627 0 12-5.373 12-12 0-3.217-1.28-6.172-3.48-8.52zM12 22.08c-2.21 0-4.266-.722-5.908-1.933l-.423-.267-3.79.878.903-3.7-.276-.425A9.994 9.994 0 012.08 12c0-5.481 4.439-9.92 9.92-9.92s9.92 4.439 9.92 9.92-4.439 9.92-9.92 9.92zm5.286-6.35c-.27-.135-1.598-.79-1.846-.88-.247-.09-.427-.135-.607.135-.18.27-.7.88-.86 1.06-.16.18-.32.202-.59.068a7.18 7.18 0 01-2.11-1.3 7.02 7.02 0 01-1.3-1.61c-.135-.27 0-.41.095-.54.1-.135.23-.32.34-.48.11-.16.15-.27.23-.45.08-.18.04-.34-.02-.48-.068-.135-.607-1.47-.827-2.05-.22-.54-.435-.47-.607-.48l-.52-.01c-.18 0-.47.068-.72.34-.25.27-.95.92-.95 2.24s.97 2.59 1.11 2.77c.14.18 1.88 2.89 4.56 4.05a9.53 9.53 0 002.53 1.01c.34.14.65.12.89.07.27-.053 1.59-.65 1.82-1.28.23-.63.23-1.18.16-1.28-.068-.09-.25-.135-.52-.27z"/></svg>
    Chat on WhatsApp
  </a>
</header>

<main>
  <section class="features" aria-labelledby="features-title">
    <h2 id="features-title" style="text-align:center; color:#225522;">Features</h2>
    <div class="feature-list">
      <article class="feature" role="region" aria-label="Easy to use">
        <h3>Easy to Use</h3>
        <p>Create your business website quickly with a simple form and no tech skills required.</p>
      </article>
      <article class="feature" role="region" aria-label="Mobile Friendly">
        <h3>Mobile Friendly</h3>
        <p>Your customers can browse and order easily on any device, anytime.</p>
      </article>
      <article class="feature" role="region" aria-label="WhatsApp Ordering">
        <h3>Order on WhatsApp</h3>
        <p>Customers contact you directly via WhatsApp with pre-filled messages for convenience.</p>
      </article>
    </div>
  </section>

  <section class="examples" aria-labelledby="examples-title">
    <h2 id="examples-title" style="text-align:center; color:#225522; margin-top:3rem;">Example Businesses</h2>
    <div class="business-examples">
      <div class="business-card" role="article" tabindex="0" aria-label="Neema Salon business example">
        <h4>Neema Salon</h4>
        <p>Professional hair and beauty salon located in Ruiru Town.</p>
        <p><strong>Products:</strong></p>
        <ul>
          <li>Haircut - Ksh 500</li>
          <li>Manicure - Ksh 700</li>
          <li>Facial - Ksh 1000</li>
        </ul>
        <a href="/shop/neema-salon" style="color:#