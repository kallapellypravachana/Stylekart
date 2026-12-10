# StyleKart — Full-Stack Fashion E-Commerce Platform

StyleKart is a responsive, full-stack fashion e-commerce web application built with **HTML5, CSS3, JavaScript, Python (Flask), and MySQL**. Designed in a pink, white, light-pink, and subtle purple fashion palette, StyleKart includes customer shopping across **Women**, **Men**, and **Accessories**, shopping cart, wishlist, **Cash on Delivery (COD)** checkout, verified-buyer ratings & reviews, a separate **Admin Dashboard**, a full **REST API**, a **Postman collection**, automated tests, and three step-by-step PDF guides.

---

## Project Structure

```text
StyleKart/
├── app.py
├── config.py
├── requirements.txt
├── .env.example
├── .gitignore
├── Procfile
├── render.yaml
├── README.md
│
├── database/
│   ├── __init__.py
│   ├── db.py
│   └── stylekart_database.sql
│
├── routes/
│   ├── __init__.py
│   ├── helpers.py
│   ├── auth.py
│   ├── products.py
│   ├── cart.py
│   ├── wishlist.py
│   ├── orders.py
│   ├── reviews.py
│   └── admin.py
│
├── scripts/
│   └── create_admin.py
│
├── templates/
│   ├── base.html
│   ├── _product_card.html
│   ├── _catalog_layout.html
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── women.html
│   ├── men.html
│   ├── accessories.html
│   ├── product_details.html
│   ├── cart.html
│   ├── checkout.html
│   ├── order_confirmation.html
│   ├── my_orders.html
│   ├── wishlist.html
│   ├── admin_login.html
│   ├── admin_dashboard.html
│   └── 404.html
│
├── static/
│   ├── css/style.css
│   ├── js/main.js
│   ├── images/
│   │   ├── women/
│   │   ├── men/
│   │   ├── accessories/
│   │   └── banners/
│   └── uploads/
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_stylekart_app.py
│   └── test_web_pages.py
│
├── postman/
│   └── StyleKart_API_Collection.json
│
└── docs/
    ├── StyleKart_Localhost_Setup_Guide.pdf
    ├── StyleKart_Postman_API_Testing_Guide.pdf
    └── StyleKart_Deployment_Guide.pdf
```

---

## Quick Start on Windows 11

### 1. Verify Python & Create Virtual Environment
Open PowerShell or Command Prompt inside the `StyleKart` folder:

```powershell
py --version
py -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Import the MySQL Database (`stylekart_db`)
1. Open **MySQL Workbench 8.0 CE** and connect to your local MySQL 8.x instance.
2. Go to **File -> Open SQL Script...** and choose `database/stylekart_database.sql`.
3. Click the **Execute (Lightning)** icon to create `stylekart_db`, all 13 tables, categories, and 24 seeded fashion products.

Or via MySQL CLI:
```powershell
mysql -u root -p < database\stylekart_database.sql
```

### 3. Configure `.env`
Copy `.env.example` to `.env` and update your `SECRET_KEY` and `MYSQL_*` credentials:
```powershell
copy .env.example .env
```

### 4. Create Your First Admin Account Safely
StyleKart never hardcodes default admin passwords in SQL or code. Run:
```powershell
python scripts/create_admin.py
```

### 5. Run the Flask Server
```powershell
python app.py
```
Open your browser to:
- Storefront: `http://127.0.0.1:5000`
- Admin Portal: `http://127.0.0.1:5000/admin/login`

Press `Ctrl + C` in the terminal to stop the Flask server.

---

## Key Features
- **Customer Authentication**: Registration with duplicate-email check, secure `pbkdf2:sha256` password hashing, Flask session login, Show/Hide password, and Remember Me.
- **Storefront & Category Filtering**: Dedicated Women, Men, and Accessories pages with keyword search, category/price/size/colour filters, and sorting.
- **Product Details & Variant Inventory**: Multi-image gallery, interactive size + colour selector linked to variant stock, and verified-buyer reviews.
- **Cart & Wishlist**: Per-customer cart & wishlist stored in MySQL with duplicate prevention and stock guards.
- **Cash on Delivery Checkout**: COD-only order placement inside atomic MySQL transactions with `SELECT ... FOR UPDATE` inventory locking.
- **Admin Dashboard**: Separate admin authentication, KPI metrics, multi-image product uploads, variant inventory updates, and order status management.
- **REST API & Postman**: Full JSON API endpoints documented in `postman/StyleKart_API_Collection.json` and `docs/StyleKart_Postman_API_Testing_Guide.pdf`.

---

## Running Automated Tests
Run the isolated automated test suite (no production data touched):
```powershell
python -m pytest -v
```
To run against a dedicated live MySQL test database (`stylekart_test_db`):
```powershell
$env:TEST_USE_MYSQL="1"
python -m pytest -v
```
