"""Admin authentication, dashboard, product, inventory, and order management routes & APIs."""

import uuid
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

from database.db import execute_query, query_all, query_one, transaction
from routes.helpers import (
    FALLBACK_IMAGE_URL,
    admin_login_required,
    enrich_products,
    save_uploaded_image,
    slugify,
    to_float,
)

admin_bp = Blueprint("admin", __name__)

DEFAULT_COLOR_HEX = {
    "blush pink": "#F4A8B8",
    "rose pink": "#E87A90",
    "pastel pink": "#F6C1CC",
    "pink": "#E75480",
    "plum": "#7C4D79",
    "lavender": "#C8B6E2",
    "lilac": "#B89AD9",
    "ivory": "#FAF5F0",
    "cream": "#F7F1EB",
    "white": "#F8F9FA",
    "black": "#1C1C21",
    "charcoal": "#2E2E38",
    "navy": "#1D3557",
    "indigo": "#3A506B",
    "sky blue": "#8AB4D8",
    "olive": "#556B2F",
    "gold": "#D4AF37",
    "rose gold": "#E0A899",
    "mauve": "#B388A4",
}


def _parse_color_specs(raw_colors):
    """Parse 'Blush Pink:#F4A8B8, Ivory' into [(name, hex), ...]."""
    specs = []
    for token in (raw_colors or "").split(","):
        cleaned = token.strip()
        if not cleaned:
            continue
        if ":" in cleaned:
            name, hex_val = cleaned.split(":", 1)
            name = name.strip()
            hex_val = hex_val.strip()
        else:
            name = cleaned
            hex_val = DEFAULT_COLOR_HEX.get(name.lower(), "#D63384")
        if name:
            if not hex_val.startswith("#"):
                hex_val = "#" + hex_val
            specs.append((name[:50], hex_val[:16]))
    return specs or [("Classic Pink", "#E75480")]


def _parse_sizes(raw_sizes):
    sizes = [s.strip()[:30] for s in (raw_sizes or "").split(",") if s.strip()]
    return sizes or ["One Size"]


def _resolve_category_id(section, category_id=None):
    """Ensure category_id belongs to the given section or fallback to top-level section category."""
    if category_id:
        cat = query_one(
            "SELECT id, section FROM categories WHERE id = %s AND section = %s",
            (category_id, section),
        )
        if cat:
            return cat["id"]
    top = query_one(
        "SELECT id FROM categories WHERE section = %s ORDER BY (parent_id IS NULL) DESC, id ASC LIMIT 1",
        (section,),
    )
    return top["id"] if top else None


def _get_dashboard_metrics():
    prod_count = query_one("SELECT COUNT(*) AS cnt FROM products WHERE is_active = 1") or {"cnt": 0}
    cust_count = query_one("SELECT COUNT(*) AS cnt FROM users WHERE is_active = 1") or {"cnt": 0}
    order_stats = query_one(
        """
        SELECT COUNT(*) AS total_orders,
               SUM(CASE WHEN status IN ('Pending', 'Confirmed', 'Packed', 'Shipped') THEN 1 ELSE 0 END) AS pending_orders,
               SUM(CASE WHEN status = 'Delivered' THEN 1 ELSE 0 END) AS completed_orders,
               COALESCE(SUM(CASE WHEN status != 'Cancelled' THEN total_amount ELSE 0 END), 0) AS total_revenue
        FROM orders
        """
    ) or {}
    return {
        "total_products": int(prod_count["cnt"] or 0),
        "total_customers": int(cust_count["cnt"] or 0),
        "total_orders": int(order_stats.get("total_orders") or 0),
        "pending_orders": int(order_stats.get("pending_orders") or 0),
        "completed_orders": int(order_stats.get("completed_orders") or 0),
        "total_revenue": to_float(order_stats.get("total_revenue"), 0.0),
    }


def _fetch_all_orders_for_admin():
    orders = query_all(
        """
        SELECT o.*, u.email AS customer_email
        FROM orders o
        LEFT JOIN users u ON u.id = o.user_id
        ORDER BY o.created_at DESC, o.id DESC
        """
    )
    if not orders:
        return []

    order_ids = [o["id"] for o in orders]
    placeholders = ",".join(["%s"] * len(order_ids))
    items = query_all(
        f"SELECT * FROM order_items WHERE order_id IN ({placeholders}) ORDER BY id ASC",
        tuple(order_ids),
    )
    items_by_oid = {}
    for item in items:
        it = dict(item)
        it["unit_price"] = to_float(it["unit_price"])
        it["final_unit_price"] = to_float(it["final_unit_price"])
        it["line_total"] = to_float(it["line_total"])
        if it.get("created_at"):
            it["created_at"] = str(it["created_at"])
        items_by_oid.setdefault(it["order_id"], []).append(it)

    result = []
    for o in orders:
        od = dict(o)
        od["subtotal_amount"] = to_float(od["subtotal_amount"])
        od["shipping_amount"] = to_float(od["shipping_amount"])
        od["total_amount"] = to_float(od["total_amount"])
        if od.get("created_at"):
            od["created_at"] = str(od["created_at"])
        if od.get("updated_at"):
            od["updated_at"] = str(od["updated_at"])
        od["items"] = items_by_oid.get(od["id"], [])
        result.append(od)
    return result


def _create_product_record(data, uploaded_files):
    """Validate and insert product, images, variants, and inventory atomically."""
    name = (data.get("name") or "").strip()
    section = (data.get("section") or "").strip().lower()
    brand = (data.get("brand") or "StyleKart Studio").strip()
    description = (data.get("description") or "").strip()

    if len(name) < 2 or len(name) > 180:
        raise ValueError("Product name must be between 2 and 180 characters.")
    if section not in ("women", "men", "accessories"):
        raise ValueError("Section must be 'women', 'men', or 'accessories'.")
    if len(description) < 10:
        raise ValueError("Product description must be at least 10 characters.")

    try:
        price = round(float(data.get("price", 0)), 2)
        discount_percent = round(float(data.get("discount_percent") or 0), 2)
        stock_quantity = int(data.get("stock_quantity") or 0)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid numeric value for price, discount, or stock quantity.") from exc

    if price <= 0:
        raise ValueError("Price must be greater than 0.")
    if discount_percent < 0 or discount_percent > 90:
        raise ValueError("Discount percentage must be between 0 and 90.")
    if stock_quantity < 0:
        raise ValueError("Stock quantity cannot be negative.")

    raw_cat_id = data.get("category_id")
    cat_id_int = int(raw_cat_id) if raw_cat_id else None
    category_id = _resolve_category_id(section, cat_id_int)
    if not category_id:
        raise ValueError("No matching category found in database.")

    sizes = _parse_sizes(data.get("sizes"))
    colors = _parse_color_specs(data.get("colors"))
    is_featured = 1 if str(data.get("is_featured", "")).lower() in ("1", "true", "on", "yes") else 0
    is_new_arrival = 1 if str(data.get("is_new_arrival", "1")).lower() in ("1", "true", "on", "yes") else 0
    is_best_seller = 1 if str(data.get("is_best_seller", "")).lower() in ("1", "true", "on", "yes") else 0

    saved_image_urls = []
    for file_obj in uploaded_files or []:
        if file_obj and file_obj.filename:
            url = save_uploaded_image(file_obj, subfolder="products")
            if url:
                saved_image_urls.append(url)

    image_url_text = (data.get("image_url") or "").strip()
    if image_url_text:
        for url in image_url_text.split(","):
            cleaned = url.strip()
            if cleaned.startswith("/") or cleaned.startswith("http://") or cleaned.startswith("https://"):
                saved_image_urls.append(cleaned)

    if not saved_image_urls:
        saved_image_urls = [FALLBACK_IMAGE_URL]

    slug = f"{slugify(name)}-{uuid.uuid4().hex[:6]}"

    with transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO products (
                    category_id, section, name, slug, brand, description,
                    price, discount_percent, is_featured, is_new_arrival, is_best_seller, is_active
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 1)
                """,
                (
                    category_id,
                    section,
                    name,
                    slug,
                    brand,
                    description,
                    price,
                    discount_percent,
                    is_featured,
                    is_new_arrival,
                    is_best_seller,
                ),
            )
            product_id = cursor.lastrowid

            for idx, img_url in enumerate(saved_image_urls):
                cursor.execute(
                    """
                    INSERT INTO product_images (product_id, image_url, alt_text, is_primary, display_order)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (product_id, img_url, f"{name} view {idx + 1}", 1 if idx == 0 else 0, idx + 1),
                )

            for size in sizes:
                for color_name, color_hex in colors:
                    sku = f"SK-{product_id}-{slugify(size)[:4].upper()}-{slugify(color_name)[:4].upper()}-{uuid.uuid4().hex[:4].upper()}"
                    cursor.execute(
                        """
                        INSERT INTO product_variants (product_id, size, color, color_hex, sku)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        (product_id, size, color_name, color_hex, sku),
                    )
                    variant_id = cursor.lastrowid
                    cursor.execute(
                        """
                        INSERT INTO inventory (product_id, variant_id, stock_quantity, low_stock_threshold)
                        VALUES (%s, %s, %s, 5)
                        """,
                        (product_id, variant_id, stock_quantity),
                    )

    return product_id


@admin_bp.route("/admin/login", methods=["GET", "POST"])
def login():
    """Separate admin login page."""
    if session.get("admin_id"):
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        identifier = (request.form.get("identifier") or "").strip().lower()
        password = request.form.get("password") or ""

        if not identifier or not password:
            flash("Please enter your admin username/email and password.", "danger")
            return render_template("admin_login.html", identifier=identifier), 400

        admin = query_one(
            """
            SELECT id, full_name, username, email, password_hash, role, is_active
            FROM admins
            WHERE LOWER(email) = %s OR LOWER(username) = %s
            """,
            (identifier, identifier),
        )
        if not admin or not check_password_hash(admin["password_hash"], password):
            flash("Invalid administrator credentials.", "danger")
            return render_template("admin_login.html", identifier=identifier), 401

        if not admin["is_active"]:
            flash("This administrator account is disabled.", "danger")
            return render_template("admin_login.html", identifier=identifier), 403

        execute_query("UPDATE admins SET last_login_at = CURRENT_TIMESTAMP WHERE id = %s", (admin["id"],))
        session["admin_id"] = admin["id"]
        session["admin_name"] = admin["full_name"]
        session["admin_username"] = admin["username"]
        session["admin_role"] = admin["role"]
        flash(f"Signed in as {admin['full_name']}.", "success")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin_login.html", identifier="")


@admin_bp.route("/admin/logout", methods=["GET", "POST"])
def logout():
    """Log out administrator."""
    session.pop("admin_id", None)
    session.pop("admin_name", None)
    session.pop("admin_username", None)
    session.pop("admin_role", None)
    flash("Administrator signed out.", "info")
    return redirect(url_for("admin.login"))


@admin_bp.route("/admin/dashboard")
@admin_login_required
def dashboard():
    """Admin dashboard showing metrics, products, inventory, and orders."""
    metrics = _get_dashboard_metrics()
    raw_products = query_all(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.is_active = 1
        ORDER BY p.created_at DESC, p.id DESC
        """
    )
    products = enrich_products(raw_products)
    categories = query_all(
        "SELECT id, parent_id, section, name, slug FROM categories ORDER BY section ASC, (parent_id IS NULL) DESC, display_order ASC"
    )
    orders = _fetch_all_orders_for_admin()
    recent_orders = orders[:6]

    return render_template(
        "admin_dashboard.html",
        metrics=metrics,
        products=products,
        categories=categories,
        orders=orders,
        recent_orders=recent_orders,
        allowed_statuses=current_app.config["ALLOWED_ORDER_STATUSES"],
    )


@admin_bp.route("/admin/products/add", methods=["POST"])
@admin_login_required
def add_product():
    """Handle admin form submission to create a new product."""
    try:
        uploaded_files = request.files.getlist("images")
        product_id = _create_product_record(request.form, uploaded_files)
        flash(f"Product #{product_id} added successfully and published to storefront!", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    except Exception as exc:
        flash(f"Could not add product: {exc}", "danger")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/admin/products/<int:product_id>/edit", methods=["POST"])
@admin_login_required
def edit_product(product_id):
    """Update product attributes and optionally upload additional images."""
    existing = query_one("SELECT * FROM products WHERE id = %s", (product_id,))
    if not existing:
        flash("Product not found.", "warning")
        return redirect(url_for("admin.dashboard"))

    name = (request.form.get("name") or existing["name"]).strip()
    section = (request.form.get("section") or existing["section"]).strip().lower()
    brand = (request.form.get("brand") or existing["brand"]).strip()
    description = (request.form.get("description") or existing["description"]).strip()

    try:
        price = round(float(request.form.get("price", existing["price"])), 2)
        discount_percent = round(float(request.form.get("discount_percent", existing["discount_percent"])), 2)
    except (TypeError, ValueError):
        flash("Invalid price or discount value.", "danger")
        return redirect(url_for("admin.dashboard"))

    if section not in ("women", "men", "accessories") or price <= 0 or discount_percent < 0 or discount_percent > 90:
        flash("Invalid product section, price, or discount.", "danger")
        return redirect(url_for("admin.dashboard"))

    raw_cat_id = request.form.get("category_id")
    cat_id = _resolve_category_id(section, int(raw_cat_id) if raw_cat_id else None)
    is_featured = 1 if request.form.get("is_featured") else 0
    is_new_arrival = 1 if request.form.get("is_new_arrival") else 0
    is_best_seller = 1 if request.form.get("is_best_seller") else 0

    try:
        uploaded_files = request.files.getlist("images")
        new_urls = []
        for f in uploaded_files:
            if f and f.filename:
                url = save_uploaded_image(f, subfolder="products")
                if url:
                    new_urls.append(url)

        with transaction() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE products
                    SET category_id = %s, section = %s, name = %s, brand = %s,
                        description = %s, price = %s, discount_percent = %s,
                        is_featured = %s, is_new_arrival = %s, is_best_seller = %s
                    WHERE id = %s
                    """,
                    (
                        cat_id,
                        section,
                        name,
                        brand,
                        description,
                        price,
                        discount_percent,
                        is_featured,
                        is_new_arrival,
                        is_best_seller,
                        product_id,
                    ),
                )
                for idx, url in enumerate(new_urls):
                    cursor.execute(
                        """
                        INSERT INTO product_images (product_id, image_url, alt_text, is_primary, display_order)
                        VALUES (%s, %s, %s, 0, %s)
                        """,
                        (product_id, url, f"{name} additional view", 10 + idx),
                    )
        flash(f"Updated '{name}' successfully.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/admin/products/<int:product_id>/delete", methods=["POST"])
@admin_login_required
def delete_product(product_id):
    """Safely delete or archive a product depending on order references."""
    ordered = query_one("SELECT id FROM order_items WHERE product_id = %s LIMIT 1", (product_id,))
    if ordered:
        execute_query("UPDATE products SET is_active = 0 WHERE id = %s", (product_id,))
        flash("Product archived (historical orders preserved).", "info")
    else:
        execute_query("DELETE FROM products WHERE id = %s", (product_id,))
        flash("Product deleted permanently.", "info")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/admin/inventory/update", methods=["POST"])
@admin_login_required
def update_inventory():
    """Update stock quantity for a specific variant."""
    try:
        variant_id = int(request.form.get("variant_id", 0))
        stock_quantity = int(request.form.get("stock_quantity", 0))
    except (TypeError, ValueError):
        flash("Invalid variant or stock quantity.", "danger")
        return redirect(url_for("admin.dashboard"))

    if stock_quantity < 0:
        flash("Stock quantity cannot be negative.", "danger")
        return redirect(url_for("admin.dashboard"))

    res = execute_query(
        "UPDATE inventory SET stock_quantity = %s WHERE variant_id = %s",
        (stock_quantity, variant_id),
    )
    if res["rowcount"]:
        flash("Inventory stock updated.", "success")
    else:
        flash("Variant inventory record not found.", "warning")
    return redirect(url_for("admin.dashboard"))


@admin_bp.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@admin_login_required
def update_order_status(order_id):
    """Update a customer order's fulfilment status."""
    new_status = (request.form.get("status") or "").strip()
    allowed = current_app.config["ALLOWED_ORDER_STATUSES"]
    if new_status not in allowed:
        flash(f"Invalid order status. Allowed: {', '.join(allowed)}.", "danger")
        return redirect(url_for("admin.dashboard"))

    res = execute_query("UPDATE orders SET status = %s WHERE id = %s", (new_status, order_id))
    if res["rowcount"]:
        flash(f"Order #{order_id} status updated to '{new_status}'.", "success")
    else:
        flash("Order not found.", "warning")
    return redirect(url_for("admin.dashboard"))


# ---------------------------------------------------------------------------
# Admin REST APIs
# ---------------------------------------------------------------------------

@admin_bp.route("/api/admin/login", methods=["POST"])
def api_admin_login():
    """REST API: Admin login using email or username."""
    data = request.get_json(silent=True) or {}
    identifier = (data.get("identifier") or data.get("email") or data.get("username") or "").strip().lower()
    password = data.get("password") or ""

    if not identifier or not password:
        return jsonify({"error": "Identifier (email/username) and password are required."}), 400

    admin = query_one(
        """
        SELECT id, full_name, username, email, password_hash, role, is_active
        FROM admins
        WHERE LOWER(email) = %s OR LOWER(username) = %s
        """,
        (identifier, identifier),
    )
    if not admin or not check_password_hash(admin["password_hash"], password):
        return jsonify({"error": "Invalid administrator credentials."}), 401

    if not admin["is_active"]:
        return jsonify({"error": "Administrator account is inactive."}), 403

    execute_query("UPDATE admins SET last_login_at = CURRENT_TIMESTAMP WHERE id = %s", (admin["id"],))
    session["admin_id"] = admin["id"]
    session["admin_name"] = admin["full_name"]
    session["admin_username"] = admin["username"]
    session["admin_role"] = admin["role"]

    return jsonify(
        {
            "message": "Admin login successful.",
            "admin": {
                "id": admin["id"],
                "full_name": admin["full_name"],
                "username": admin["username"],
                "email": admin["email"],
                "role": admin["role"],
            },
        }
    ), 200


@admin_bp.route("/api/admin/logout", methods=["POST"])
def api_admin_logout():
    """REST API: Admin logout."""
    session.pop("admin_id", None)
    session.pop("admin_name", None)
    session.pop("admin_username", None)
    session.pop("admin_role", None)
    return jsonify({"message": "Admin logged out successfully."}), 200


@admin_bp.route("/api/admin/dashboard", methods=["GET"])
@admin_login_required
def api_admin_dashboard():
    """REST API: Summary metrics for admin dashboard."""
    return jsonify({"metrics": _get_dashboard_metrics()}), 200


@admin_bp.route("/api/admin/products", methods=["POST"])
@admin_login_required
def api_admin_add_product():
    """REST API: Create a new product (supports JSON or multipart/form-data)."""
    data = request.get_json(silent=True) or request.form
    uploaded_files = request.files.getlist("images") if request.files else []
    try:
        product_id = _create_product_record(data, uploaded_files)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    row = query_one(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p JOIN categories c ON c.id = p.category_id
        WHERE p.id = %s
        """,
        (product_id,),
    )
    product = enrich_products([row])[0] if row else {"id": product_id}
    return jsonify({"message": "Product created successfully.", "product": product}), 201


@admin_bp.route("/api/admin/products/<int:product_id>", methods=["PUT"])
@admin_login_required
def api_admin_update_product(product_id):
    """REST API: Update an existing product."""
    existing = query_one("SELECT * FROM products WHERE id = %s", (product_id,))
    if not existing:
        return jsonify({"error": "Product not found."}), 404

    data = request.get_json(silent=True) or {}
    name = (data.get("name") or existing["name"]).strip()
    section = (data.get("section") or existing["section"]).strip().lower()
    brand = (data.get("brand") or existing["brand"]).strip()
    description = (data.get("description") or existing["description"]).strip()

    try:
        price = round(float(data.get("price", existing["price"])), 2)
        discount_percent = round(float(data.get("discount_percent", existing["discount_percent"])), 2)
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid price or discount value."}), 400

    if section not in ("women", "men", "accessories") or price <= 0 or discount_percent < 0 or discount_percent > 90:
        return jsonify({"error": "Invalid product section, price, or discount."}), 400

    cat_id = _resolve_category_id(section, data.get("category_id"))
    is_featured = int(bool(data.get("is_featured", existing["is_featured"])))
    is_new_arrival = int(bool(data.get("is_new_arrival", existing["is_new_arrival"])))
    is_best_seller = int(bool(data.get("is_best_seller", existing["is_best_seller"])))

    execute_query(
        """
        UPDATE products
        SET category_id = %s, section = %s, name = %s, brand = %s, description = %s,
            price = %s, discount_percent = %s, is_featured = %s, is_new_arrival = %s, is_best_seller = %s
        WHERE id = %s
        """,
        (
            cat_id,
            section,
            name,
            brand,
            description,
            price,
            discount_percent,
            is_featured,
            is_new_arrival,
            is_best_seller,
            product_id,
        ),
    )
    row = query_one(
        "SELECT p.*, c.name AS category_name, c.slug AS category_slug FROM products p JOIN categories c ON c.id = p.category_id WHERE p.id = %s",
        (product_id,),
    )
    return jsonify({"message": "Product updated successfully.", "product": enrich_products([row])[0]}), 200


@admin_bp.route("/api/admin/products/<int:product_id>", methods=["DELETE"])
@admin_login_required
def api_admin_delete_product(product_id):
    """REST API: Delete or safely archive a product."""
    existing = query_one("SELECT id FROM products WHERE id = %s", (product_id,))
    if not existing:
        return jsonify({"error": "Product not found."}), 404

    ordered = query_one("SELECT id FROM order_items WHERE product_id = %s LIMIT 1", (product_id,))
    if ordered:
        execute_query("UPDATE products SET is_active = 0 WHERE id = %s", (product_id,))
        return jsonify({"message": "Product archived because it has existing orders."}), 200

    execute_query("DELETE FROM products WHERE id = %s", (product_id,))
    return jsonify({"message": "Product deleted successfully."}), 200


@admin_bp.route("/api/admin/products/<int:product_id>/images", methods=["POST"])
@admin_login_required
def api_admin_upload_images(product_id):
    """REST API: Upload one or more product images."""
    product = query_one("SELECT id, name FROM products WHERE id = %s", (product_id,))
    if not product:
        return jsonify({"error": "Product not found."}), 404

    files = request.files.getlist("images") or request.files.getlist("image")
    if not files or all(not f.filename for f in files):
        return jsonify({"error": "At least one image file is required."}), 400

    uploaded_urls = []
    try:
        for idx, file_obj in enumerate(files):
            if file_obj and file_obj.filename:
                url = save_uploaded_image(file_obj, subfolder="products")
                execute_query(
                    """
                    INSERT INTO product_images (product_id, image_url, alt_text, is_primary, display_order)
                    VALUES (%s, %s, %s, 0, %s)
                    """,
                    (product_id, url, f"{product['name']} image", 20 + idx),
                )
                uploaded_urls.append(url)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({"message": "Images uploaded successfully.", "image_urls": uploaded_urls}), 201


@admin_bp.route("/api/admin/inventory/<int:variant_id>", methods=["PUT"])
@admin_login_required
def api_admin_update_inventory(variant_id):
    """REST API: Update stock quantity for a product variant."""
    data = request.get_json(silent=True) or {}
    try:
        stock_quantity = int(data.get("stock_quantity"))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid integer stock_quantity is required."}), 400

    if stock_quantity < 0:
        return jsonify({"error": "stock_quantity cannot be negative."}), 400

    res = execute_query(
        "UPDATE inventory SET stock_quantity = %s WHERE variant_id = %s",
        (stock_quantity, variant_id),
    )
    if not res["rowcount"]:
        return jsonify({"error": "Variant inventory record not found."}), 404

    return jsonify({"message": "Inventory updated.", "variant_id": variant_id, "stock_quantity": stock_quantity}), 200


@admin_bp.route("/api/admin/orders", methods=["GET"])
@admin_login_required
def api_admin_get_orders():
    """REST API: List all customer orders for admin management."""
    orders = _fetch_all_orders_for_admin()
    return jsonify({"count": len(orders), "orders": orders}), 200


@admin_bp.route("/api/admin/orders/<int:order_id>/status", methods=["PUT"])
@admin_login_required
def api_admin_update_order_status(order_id):
    """REST API: Update order status."""
    data = request.get_json(silent=True) or {}
    new_status = (data.get("status") or "").strip()
    allowed = current_app.config["ALLOWED_ORDER_STATUSES"]
    if new_status not in allowed:
        return jsonify({"error": f"Invalid status. Allowed: {', '.join(allowed)}"}), 400

    res = execute_query("UPDATE orders SET status = %s WHERE id = %s", (new_status, order_id))
    if not res["rowcount"]:
        return jsonify({"error": "Order not found."}), 404

    return jsonify({"message": "Order status updated.", "order_id": order_id, "status": new_status}), 200
