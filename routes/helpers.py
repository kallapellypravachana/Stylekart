"""Shared validation, authentication, file upload, and catalog hydration helpers."""

from decimal import Decimal
from functools import wraps
import os
import re
import uuid
from PIL import Image
from flask import current_app, flash, jsonify, redirect, request, session, url_for
from werkzeug.utils import secure_filename

from database.db import query_all

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_REGEX = re.compile(r"^[0-9+\-\s]{10,15}$")
PIN_REGEX = re.compile(r"^[0-9]{5,6}$")
FALLBACK_IMAGE_URL = "/static/images/banners/product-placeholder.png"


def is_api_request():
    """Return True if the current request targets a /api/ endpoint or expects JSON."""
    if request.path.startswith("/api/"):
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return (
        best == "application/json"
        and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]
    )


def customer_login_required(view_func):
    """Protect customer routes and API endpoints."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            if is_api_request():
                return jsonify({"error": "Authentication required. Please log in."}), 401
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path))
        return view_func(*args, **kwargs)

    return wrapped


def admin_login_required(view_func):
    """Protect admin routes and admin API endpoints."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("admin_id"):
            if is_api_request():
                return jsonify({"error": "Admin authentication required."}), 401
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("admin.login"))
        return view_func(*args, **kwargs)

    return wrapped


def validate_email(email):
    return bool(email and EMAIL_REGEX.match(email.strip()))


def validate_phone(phone):
    if not phone:
        return False
    digits = re.sub(r"\D", "", phone)
    return bool(PHONE_REGEX.match(phone.strip()) and 10 <= len(digits) <= 13)


def validate_pin(pin_code):
    return bool(pin_code and PIN_REGEX.match(str(pin_code).strip()))


def slugify(text):
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", (text or "").strip().lower()).strip("-")
    return slug or f"item-{uuid.uuid4().hex[:8]}"


def to_float(value, default=0.0):
    if value is None:
        return default
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def calculate_final_price(price, discount_percent):
    price_val = to_float(price, 0.0)
    discount_val = to_float(discount_percent, 0.0)
    if discount_val <= 0:
        return round(price_val, 2)
    return round(price_val * (1.0 - min(discount_val, 95.0) / 100.0), 2)


def save_uploaded_image(file_storage, subfolder=""):
    """Validate and save an uploaded image securely, returning its /static URL."""
    if not file_storage or not file_storage.filename:
        return None

    filename = secure_filename(file_storage.filename)
    if "." not in filename:
        raise ValueError("Uploaded file must have an image extension.")
    ext = filename.rsplit(".", 1)[1].lower()
    allowed = current_app.config.get("ALLOWED_IMAGE_EXTENSIONS", {"png", "jpg", "jpeg", "webp"})
    if ext not in allowed:
        raise ValueError(f"Unsupported image format '.{ext}'. Allowed: {', '.join(sorted(allowed))}.")

    # Verify image binary integrity with Pillow
    file_storage.stream.seek(0)
    try:
        with Image.open(file_storage.stream) as img:
            img.verify()
    except Exception as exc:
        raise ValueError("Invalid or corrupted image file.") from exc

    file_storage.stream.seek(0)
    target_dir = current_app.config["UPLOAD_FOLDER"]
    if subfolder:
        target_dir = os.path.join(target_dir, secure_filename(subfolder))
    os.makedirs(target_dir, exist_ok=True)

    unique_name = f"{uuid.uuid4().hex}.{ext}"
    save_path = os.path.join(target_dir, unique_name)
    file_storage.save(save_path)

    rel_parts = ["static", "uploads"]
    if subfolder:
        rel_parts.append(secure_filename(subfolder))
    rel_parts.append(unique_name)
    return "/" + "/".join(rel_parts)


def enrich_products(products):
    """Attach images, variants, stock totals, sizes, colors, and ratings to product dicts."""
    if not products:
        return []

    product_ids = [p["id"] for p in products]
    placeholders = ",".join(["%s"] * len(product_ids))

    images = query_all(
        f"""
        SELECT id, product_id, image_url, alt_text, is_primary, display_order
        FROM product_images
        WHERE product_id IN ({placeholders})
        ORDER BY is_primary DESC, display_order ASC, id ASC
        """,
        tuple(product_ids),
    )

    variants = query_all(
        f"""
        SELECT pv.id, pv.product_id, pv.size, pv.color, pv.color_hex, pv.sku,
               COALESCE(i.stock_quantity, 0) AS stock_quantity,
               COALESCE(i.low_stock_threshold, 5) AS low_stock_threshold
        FROM product_variants pv
        LEFT JOIN inventory i ON i.variant_id = pv.id
        WHERE pv.product_id IN ({placeholders})
        ORDER BY pv.id ASC
        """,
        tuple(product_ids),
    )

    ratings = query_all(
        f"""
        SELECT product_id,
               ROUND(AVG(rating), 1) AS avg_rating,
               COUNT(*) AS review_count
        FROM reviews
        WHERE product_id IN ({placeholders})
        GROUP BY product_id
        """,
        tuple(product_ids),
    )

    images_by_pid = {}
    for img in images:
        images_by_pid.setdefault(img["product_id"], []).append(img)

    variants_by_pid = {}
    for var in variants:
        variants_by_pid.setdefault(var["product_id"], []).append(var)

    ratings_by_pid = {
        r["product_id"]: {
            "avg_rating": to_float(r["avg_rating"], 0.0),
            "review_count": int(r["review_count"]),
        }
        for r in ratings
    }

    enriched = []
    for prod in products:
        p = dict(prod)
        pid = p["id"]
        p["price"] = to_float(p["price"], 0.0)
        p["discount_percent"] = to_float(p.get("discount_percent"), 0.0)
        p["final_price"] = calculate_final_price(p["price"], p["discount_percent"])

        p_imgs = images_by_pid.get(pid, [])
        p["images"] = p_imgs if p_imgs else [{"image_url": FALLBACK_IMAGE_URL, "alt_text": p["name"], "is_primary": 1}]
        p["primary_image"] = p["images"][0]["image_url"]

        p_vars = variants_by_pid.get(pid, [])
        p["variants"] = p_vars
        p["total_stock"] = sum(int(v.get("stock_quantity") or 0) for v in p_vars)
        p["in_stock"] = p["total_stock"] > 0

        seen_sizes = []
        seen_colors = {}
        for v in p_vars:
            if v["size"] not in seen_sizes:
                seen_sizes.append(v["size"])
            if v["color"] not in seen_colors:
                seen_colors[v["color"]] = v["color_hex"]

        p["sizes"] = seen_sizes
        p["colors"] = [{"name": k, "hex": val} for k, val in seen_colors.items()]

        rating_info = ratings_by_pid.get(pid, {"avg_rating": 0.0, "review_count": 0})
        p["avg_rating"] = rating_info["avg_rating"]
        p["review_count"] = rating_info["review_count"]
        enriched.append(p)

    return enriched


def compute_cart_totals(items, free_shipping_threshold=999.0, shipping_fee=79.0):
    """Compute subtotal, shipping, and grand total for a list of cart items."""
    subtotal = round(sum(to_float(item["line_total"]) for item in items), 2)
    if subtotal <= 0:
        shipping = 0.0
    elif subtotal >= free_shipping_threshold:
        shipping = 0.0
    else:
        shipping = round(shipping_fee, 2)
    total = round(subtotal + shipping, 2)
    return {
        "subtotal": subtotal,
        "shipping": shipping,
        "total": total,
        "free_shipping_threshold": free_shipping_threshold,
    }
