"""Generate the three comprehensive PDF guides for StyleKart using ReportLab."""

import os
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DOCS_DIR = r"C:\Users\Pravachana\.gemini\antigravity\scratch\StyleKart\docs"
PINK = colors.HexColor("#C93B67")
SOFT_PINK = colors.HexColor("#FDE8EF")
PURPLE = colors.HexColor("#7C4D79")
DARK = colors.HexColor("#241B26")
MUTED = colors.HexColor("#5C4F60")
CODE_BG = colors.HexColor("#F7F2F6")


def build_styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="SKTitle",
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=28,
            textColor=PINK,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SKSubtitle",
            fontName="Helvetica",
            fontSize=11,
            leading=16,
            textColor=MUTED,
            spaceAfter=14,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SKH1",
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=19,
            textColor=PURPLE,
            spaceBefore=12,
            spaceAfter=5,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SKBody",
            fontName="Helvetica",
            fontSize=10,
            leading=15,
            textColor=DARK,
            spaceAfter=5,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SKBullet",
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            leftIndent=14,
            textColor=DARK,
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SKCode",
            fontName="Courier",
            fontSize=8.8,
            leading=12.5,
            backColor=CODE_BG,
            borderPadding=6,
            leftIndent=6,
            rightIndent=6,
            textColor=DARK,
            spaceBefore=3,
            spaceAfter=7,
        )
    )
    return styles


def add_header_footer(canvas, doc, title_text):
    canvas.saveState()
    canvas.setStrokeColor(PINK)
    canvas.setLineWidth(1)
    canvas.line(18 * mm, A4[1] - 14 * mm, A4[0] - 18 * mm, A4[1] - 14 * mm)
    canvas.setFont("Helvetica-Bold", 8.5)
    canvas.setFillColor(PURPLE)
    canvas.drawString(18 * mm, A4[1] - 12 * mm, f"StyleKart Documentation — {title_text}")
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(A4[0] - 18 * mm, 12 * mm, f"Page {doc.page}")
    canvas.drawString(18 * mm, 12 * mm, "StyleKart Full-Stack E-Commerce (Flask + MySQL)")
    canvas.restoreState()


def make_table(data, col_widths):
    t = Table(data, colWidths=col_widths)
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), PURPLE),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT_PINK]),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E6CBD6")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return t


def build_pdf(filename, doc_title, subtitle, sections):
    os.makedirs(DOCS_DIR, exist_ok=True)
    path = os.path.join(DOCS_DIR, filename)
    styles = build_styles()
    doc = SimpleDocTemplate(
        path,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
    )
    story = [
        Paragraph(doc_title, styles["SKTitle"]),
        Paragraph(subtitle, styles["SKSubtitle"]),
        Spacer(1, 4),
    ]
    for sec_title, items in sections:
        story.append(Paragraph(sec_title, styles["SKH1"]))
        for kind, content in items:
            if kind == "p":
                story.append(Paragraph(content, styles["SKBody"]))
            elif kind == "b":
                story.append(Paragraph(f"&bull; {content}", styles["SKBullet"]))
            elif kind == "c":
                story.append(Paragraph(content.replace("\n", "<br/>"), styles["SKCode"]))
            elif kind == "t":
                story.append(Spacer(1, 3))
                story.append(make_table(content[0], content[1]))
                story.append(Spacer(1, 6))
            elif kind == "pb":
                story.append(PageBreak())
    doc.build(
        story,
        onFirstPage=lambda c, d: add_header_footer(c, d, doc_title),
        onLaterPages=lambda c, d: add_header_footer(c, d, doc_title),
    )
    return path


def generate_localhost_guide():
    sections = [
        ("1. Required Software Installation (Windows 11)", [
            ("p", "Before running StyleKart locally on Windows 11, install the following tools:"),
            ("b", "Python 3.11 or 3.12 (from python.org — check 'Add python.exe to PATH' during setup)."),
            ("b", "MySQL Server 8.0 / 8.4 and MySQL Workbench 8.0 CE (via MySQL Installer for Windows)."),
            ("b", "Visual Studio Code or Antigravity IDE for editing code and running terminal commands."),
            ("b", "Git for Windows (optional, recommended for version control)."),
        ]),
        ("2. Python Installation & Verification", [
            ("p", "Open Windows Terminal or PowerShell and verify Python is available on your PATH:"),
            ("c", "py --version\npython --version\npip --version"),
            ("p", "Expected output shows Python 3.12.x (or 3.11.x). If 'py' is not recognized, re-run the Python installer and enable 'Add Python to PATH'."),
        ]),
        ("3. MySQL Installation & MySQL Workbench Setup", [
            ("p", "Launch MySQL Installer -> choose 'Server only' or 'Full' (includes MySQL Server 8.4 + MySQL Workbench 8.0 CE)."),
            ("b", "During configuration, leave port at 3306, set a strong MySQL root password, and keep MySQL running as a Windows Service (MySQL84)."),
            ("b", "Open MySQL Workbench 8.0 CE and click your 'Local instance MySQL80/MySQL84' connection card, entering your root password."),
        ]),
        ("4. Creating & Importing the Database (stylekart_db)", [
            ("p", "The SQL file database/stylekart_database.sql creates the database stylekart_db, all 13 tables, categories, and 24 fashion products."),
            ("b", "Method A (MySQL Workbench): Click File -> Open SQL Script..., select StyleKart/database/stylekart_database.sql, and click the Lightning Bolt (Execute) icon."),
            ("b", "Refresh the Schemas panel in the left sidebar to confirm 'stylekart_db' appears with 13 tables."),
            ("b", "Method B (Command Line): Run the following command from inside the StyleKart folder:"),
            ("c", "mysql -u root -p < database\\stylekart_database.sql"),
        ]),
        ("5. Opening the Project & Creating the Virtual Environment", [
            ("p", "Open the StyleKart folder in VS Code or Antigravity (File -> Open Folder -> StyleKart). Open the integrated terminal inside StyleKart and run:"),
            ("c", "py -m venv venv\nvenv\\Scripts\\activate"),
            ("p", "When activated, your terminal prompt begins with (venv)."),
            ("p", "If PowerShell blocks Activate.ps1 with an execution policy error, run in Command Prompt (cmd) or allow local scripts:"),
            ("c", "Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned"),
        ]),
        ("6. Installing Python Dependencies", [
            ("p", "With (venv) active, install Flask, PyMySQL, cryptography, Pillow, python-dotenv, and pytest:"),
            ("c", "pip install -r requirements.txt"),
        ]),
        ("7. Configuring the .env File & Connecting Flask to MySQL", [
            ("p", "Create your local .env file from .env.example inside the StyleKart root folder:"),
            ("c", "copy .env.example .env"),
            ("p", "Open .env and fill in your real values (never commit .env to GitHub):"),
            ("c", "FLASK_APP=app.py\nFLASK_ENV=development\nFLASK_DEBUG=True\nSECRET_KEY=your-long-random-secret-key-32-chars\nMYSQL_HOST=127.0.0.1\nMYSQL_PORT=3306\nMYSQL_USER=root\nMYSQL_PASSWORD=YOUR_MYSQL_ROOT_PASSWORD\nMYSQL_DB=stylekart_db"),
        ]),
        ("8. Initializing Your First Admin Account Safely", [
            ("p", "StyleKart never stores default admin passwords in SQL. Create your first admin account interactively:"),
            ("c", "python scripts/create_admin.py"),
            ("p", "Enter your Admin full name, email, username, and a strong password (minimum 8 characters)."),
        ]),
        ("9. Running the Flask Application & Opening the Website", [
            ("p", "Start the local development server from the StyleKart root directory:"),
            ("c", "python app.py"),
            ("b", "Open your browser to http://127.0.0.1:5000 for the customer storefront."),
            ("b", "Open http://127.0.0.1:5000/admin/login to sign in to the Admin Dashboard."),
            ("b", "To stop the Flask server cleanly, press Ctrl + C in the terminal."),
        ]),
        ("10. Troubleshooting Common Windows 11 Errors", [
            ("t", [
                [["Error", "Cause & Fix"],
                 ["Access denied for user 'root'@'localhost'", "Verify MYSQL_PASSWORD in .env matches your MySQL Workbench password."],
                 ["Can't connect to MySQL server on 127.0.0.1:3306", "Open Windows Services (services.msc) and start the MySQL80/MySQL84 service."],
                 ["cryptography package is required for sha256_password", "Ensure venv is active and run: pip install cryptography"],
                 ["Port 5000 already in use", "Close any background Python process or set PORT=5050 before running python app.py."],
                 ["No module named flask", "Virtual environment is not activated. Run: venv\\Scripts\\activate"]]
            , [62 * mm, 112 * mm]]),
        ]),
    ]
    return build_pdf(
        "StyleKart_Localhost_Setup_Guide.pdf",
        "StyleKart Localhost Setup Guide",
        "Complete Windows 11 step-by-step installation, MySQL Workbench import, and Flask launch instructions.",
        sections,
    )


def generate_postman_guide():
    sections = [
        ("1. What Postman Is & Installation", [
            ("p", "Postman is a graphical API client used to send HTTP requests (GET, POST, PUT, DELETE) to REST APIs and inspect status codes, headers, cookies, and JSON responses."),
            ("b", "Download Postman for Windows 64-bit from https://www.postman.com/downloads/ and run the installer."),
        ]),
        ("2. Importing the StyleKart Collection", [
            ("b", "Open Postman -> click Import (top-left) -> choose File -> select StyleKart/postman/StyleKart_API_Collection.json."),
            ("b", "You will see 7 organized folders: Authentication, Products, Cart, Wishlist, Orders, Reviews, and Admin."),
        ]),
        ("3. Configuring Variables & Session Cookies", [
            ("p", "Click the StyleKart collection -> Variables tab and verify:"),
            ("t", [
                [["Variable", "Default Value", "Purpose"],
                 ["base_url", "http://127.0.0.1:5000", "Local Flask server base URL"],
                 ["product_id", "1", "Target product ID for detail/cart/review calls"],
                 ["variant_id", "1", "Target variant ID for cart and inventory calls"],
                 ["cart_item_id", "1", "Auto-captured by Add Item to Cart test script"],
                 ["wishlist_item_id", "1", "Auto-captured by Add Item to Wishlist test script"],
                 ["order_id", "1", "Auto-captured by Place Cash on Delivery Order test script"]]
            , [38 * mm, 48 * mm, 88 * mm]]),
            ("p", "Flask uses signed HTTP-only session cookies. Postman automatically captures the 'session' cookie from Login/Register responses and sends it on subsequent Cart, Wishlist, Orders, Reviews, and Admin requests for 127.0.0.1."),
        ]),
        ("4. Starting the Flask Backend", [
            ("p", "Before sending requests in Postman, activate your venv and start Flask:"),
            ("c", "venv\\Scripts\\activate\npython app.py"),
            ("p", "Run 'Authentication -> Health Check' (GET {{base_url}}/api/health) to verify 200 OK."),
        ]),
        ("5. Testing Customer Authentication APIs", [
            ("p", "POST {{base_url}}/api/auth/register (201 Created) — registers customer & sets session cookie:"),
            ("c", "{\n  \"full_name\": \"Ananya Sharma\",\n  \"email\": \"ananya.test@example.com\",\n  \"phone\": \"9876543210\",\n  \"password\": \"StyleKart@123\",\n  \"confirm_password\": \"StyleKart@123\"\n}"),
            ("p", "POST {{base_url}}/api/auth/login (200 OK) — invalid credentials return 401 Unauthorized."),
            ("p", "GET {{base_url}}/api/auth/profile (200 OK) — returns logged-in customer profile."),
        ]),
        ("6. Testing Product, Cart & Wishlist APIs", [
            ("b", "GET {{base_url}}/api/products/category/women — returns all Women products with images, sizes, colours, and stock."),
            ("b", "GET {{base_url}}/api/products/search?q=Chiffon — searches by keyword."),
            ("b", "POST {{base_url}}/api/cart — body: {\"product_id\": 1, \"variant_id\": 1, \"quantity\": 2} (201 Created)."),
            ("b", "PUT {{base_url}}/api/cart/{{cart_item_id}} — body: {\"quantity\": 3} (200 OK; exceeding stock returns 400)."),
            ("b", "POST {{base_url}}/api/wishlist — body: {\"product_id\": 2} (201 Created; duplicate returns 200 without duplicating)."),
        ]),
        ("7. Testing COD Order & Verified Review APIs", [
            ("p", "POST {{base_url}}/api/orders — places a Cash on Delivery order inside a MySQL transaction and decrements inventory:"),
            ("c", "{\n  \"customer_name\": \"Ananya Sharma\",\n  \"customer_phone\": \"9876543210\",\n  \"delivery_address\": \"42 Blossom Residency, Indiranagar\",\n  \"city\": \"Bengaluru\",\n  \"state\": \"Karnataka\",\n  \"pin_code\": \"560038\",\n  \"payment_method\": \"Cash on Delivery\"\n}"),
            ("p", "Note: Passing any payment_method other than 'Cash on Delivery' returns 400 Bad Request."),
            ("p", "POST {{base_url}}/api/reviews — returns 201 Created only if the logged-in customer has a non-cancelled order for that product_id (otherwise 403 Forbidden)."),
        ]),
        ("8. Testing Admin APIs", [
            ("b", "POST {{base_url}}/api/admin/login — authenticate using your created admin username/email and password."),
            ("b", "GET {{base_url}}/api/admin/dashboard — returns total_products, total_customers, total_orders, pending_orders, completed_orders."),
            ("b", "POST {{base_url}}/api/admin/products — creates a new product (JSON or multipart/form-data with 'images' files)."),
            ("b", "PUT {{base_url}}/api/admin/inventory/{{variant_id}} — updates stock_quantity."),
            ("b", "PUT {{base_url}}/api/admin/orders/{{order_id}}/status — updates status (Pending, Confirmed, Packed, Shipped, Delivered, Cancelled)."),
        ]),
        ("9. Understanding HTTP Status Codes & Troubleshooting", [
            ("t", [
                [["Code", "Meaning in StyleKart"],
                 ["200 OK", "Request succeeded (GET, PUT, DELETE, login)."],
                 ["201 Created", "New user, cart item, wishlist item, order, review, or product created."],
                 ["400 Bad Request", "Validation failed (invalid PIN, insufficient stock, non-COD payment)."],
                 ["401 Unauthorized", "Session cookie missing or invalid credentials."],
                 ["403 Forbidden", "Authenticated user lacks permission (e.g., reviewing unpurchased product)."],
                 ["404 Not Found", "Resource ID does not exist or belongs to a different customer."],
                 ["409 Conflict", "Duplicate email registration or duplicate product review."]]
            , [32 * mm, 142 * mm]]),
        ]),
    ]
    return build_pdf(
        "StyleKart_Postman_API_Testing_Guide.pdf",
        "StyleKart Postman API Testing Guide",
        "Importing the collection, managing Flask session cookies, and testing every REST endpoint.",
        sections,
    )


def generate_deployment_guide():
    sections = [
        ("1. Preparing the Project for Deployment", [
            ("p", "StyleKart includes production-ready deployment files in the project root:"),
            ("b", "requirements.txt — includes Flask, PyMySQL, cryptography, Pillow, python-dotenv, and gunicorn."),
            ("b", "Procfile — defines the web process: web: gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120"),
            ("b", "render.yaml — Infrastructure-as-Code blueprint for Render Web Services."),
            ("b", ".gitignore — guarantees .env, venv/, __pycache__/, and local runtime uploads are never committed."),
        ]),
        ("2. Creating a GitHub Repository & Uploading Code", [
            ("p", "Create a free account at https://github.com and create a new repository named 'StyleKart' (do not initialize with README). Then run inside your StyleKart folder:"),
            ("c", "git init\ngit add .\ngit status\ngit commit -m \"Initial StyleKart full-stack release\"\ngit branch -M main\ngit remote add origin https://github.com/YOUR_USERNAME/StyleKart.git\ngit push -u origin main"),
            ("p", "Verify .env is NOT listed in git status before committing."),
        ]),
        ("3. Preparing a Cloud MySQL Database", [
            ("p", "Render hosts Python web services, not managed MySQL servers. Choose a cloud MySQL 8.x provider:"),
            ("b", "Aiven for MySQL (free tier available for MySQL 8), Railway MySQL (trial/usage-based), DigitalOcean Managed MySQL, or AWS RDS MySQL."),
            ("b", "Obtain your cloud MySQL Host, Port, Database Name, Username, and Password."),
            ("b", "Connect MySQL Workbench (or mysql CLI) to your cloud MySQL host and execute database/stylekart_database.sql to create tables and seed all 24 fashion products."),
            ("b", "Note: If your managed MySQL provider uses a pre-created database name (e.g., defaultdb), update USE stylekart_db or set MYSQL_DB to that database name."),
        ]),
        ("4. Deploying on Render & Configuring Environment Variables", [
            ("b", "Sign in to https://render.com -> Click New + -> Web Service -> Connect your GitHub StyleKart repository."),
            ("b", "Runtime: Python 3 | Build Command: pip install -r requirements.txt | Start Command: gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 120"),
            ("p", "Add these Environment Variables under Render -> Environment:"),
            ("t", [
                [["Environment Variable", "Recommended Production Value"],
                 ["FLASK_ENV", "production"],
                 ["FLASK_DEBUG", "False"],
                 ["SESSION_COOKIE_SECURE", "True (HTTPS enabled automatically by Render)"],
                 ["SECRET_KEY", "Long random 64-char secret string (generate via Render or secrets.token_hex(32))"],
                 ["MYSQL_HOST", "Your cloud MySQL hostname"],
                 ["MYSQL_PORT", "Your cloud MySQL port (usually 3306 or provider port)"],
                 ["MYSQL_USER", "Your cloud MySQL username"],
                 ["MYSQL_PASSWORD", "Your cloud MySQL password"],
                 ["MYSQL_DB", "stylekart_db (or your managed DB name)"]]
            , [54 * mm, 120 * mm]]),
        ]),
        ("5. Initializing Admin Account & Production Considerations", [
            ("p", "Point your local .env temporarily to the cloud MySQL host (or run in Render Shell on paid plans) and execute python scripts/create_admin.py once to securely insert your production admin account."),
            ("b", "Hosting Limitations: Render's Free Web Service spins down after 15 minutes of inactivity (first request takes ~30-50 seconds to wake) and uses an ephemeral filesystem — any runtime files uploaded to static/uploads/ reset on redeploy unless you connect cloud object storage (e.g. AWS S3 or Cloudinary)."),
            ("b", "Pre-seeded product images under static/images/ are committed in Git and load reliably across every deploy."),
        ]),
        ("6. Testing & Troubleshooting the Deployed Website", [
            ("b", "Check GET https://<your-render-service>.onrender.com/api/health returns {\"status\": \"ok\"}."),
            ("b", "Verify Homepage, Women, Men, and Accessories load with all product images."),
            ("b", "Register a customer account, place a test Cash on Delivery order, and verify Admin Dashboard updates."),
            ("b", "502 Bad Gateway / Crash: Check Render Logs tab — most commonly caused by incorrect MYSQL_* credentials or missing port number."),
        ]),
    ]
    return build_pdf(
        "StyleKart_Deployment_Guide.pdf",
        "StyleKart Cloud Deployment Guide",
        "Preparing GitHub, managed MySQL, Render environment variables, and production verification.",
        sections,
    )


if __name__ == "__main__":
    p1 = generate_localhost_guide()
    p2 = generate_postman_guide()
    p3 = generate_deployment_guide()
    print("Generated PDFs:", p1, p2, p3)
