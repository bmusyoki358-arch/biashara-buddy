import zipfile

app_py_content = """from flask import Flask, request, redirect, url_for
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
    return \"\"\"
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
