"""Shopping cart routes and REST APIs for StyleKart."""

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from database.db import execute_query, query_all, query_one
from routes.helpers import (
    FALLBACK_IMAGE_URL,
    calculate_final_price,
    compute_cart_totals,
    customer_login_required,
    to_float,
)

cart_bp = Blueprint("cart", __name__)


def get_user_cart_data(user_id):
    """Fetch enriched cart items and totals for a logged-in customer."""
    rows = query_all(
        """
        SELECT ci.id AS cart_item_id, ci.quantity, ci.product_id, ci.variant_id,
               p.name AS product_name, p.slug, p.brand, p.section, p.price, p.discount_percent,
               pv.size, pv.color, pv.color_hex, pv.sku,
               COALESCE(i.stock_quantity, 0) AS stock_quantity,
               COALESCE(
                 (SELECT pi.image_url FROM product_images pi
                  WHERE pi.product_id = p.id
                  ORDER BY pi.is_primary DESC, pi.display_order ASC, pi.id ASC LIMIT 1),
                 %s
               ) AS image_url
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        JOIN product_variants pv ON pv.id = ci.variant_id
        LEFT JOIN inventory i ON i.variant_id = pv.id
        WHERE ci.user_id = %s AND p.is_active = 1
        ORDER BY ci.created_at DESC
        """,
        (FALLBACK_IMAGE_URL, user_id),
    )

    items = []
    for row in rows:
        item = dict(row)
        item["price"] = to_float(item["price"])
        item["discount_percent"] = to_float(item["discount_percent"])
        item["final_unit_price"] = calculate_final_price(item["price"], item["discount_percent"])
        item["line_total"] = round(item["final_unit_price"] * int(item["quantity"]), 2)
        items.append(item)

    totals = compute_cart_totals(
        items,
        free_shipping_threshold=current_app.config.get("FREE_SHIPPING_THRESHOLD", 999.0),
        shipping_fee=current_app.config.get("STANDARD_SHIPPING_FEE", 79.0),
    )
    return items, totals


def _resolve_variant(product_id, variant_id=None, size=None, color=None):
    """Resolve the target variant for a product from explicit ID, size/color, or first in-stock."""
    if variant_id:
        return query_one(
            """
            SELECT pv.id, pv.product_id, pv.size, pv.color, COALESCE(i.stock_quantity, 0) AS stock_quantity
            FROM product_variants pv
            LEFT JOIN inventory i ON i.variant_id = pv.id
            WHERE pv.id = %s AND pv.product_id = %s
            """,
            (variant_id, product_id),
        )

    if size and color:
        variant = query_one(
            """
            SELECT pv.id, pv.product_id, pv.size, pv.color, COALESCE(i.stock_quantity, 0) AS stock_quantity
            FROM product_variants pv
            LEFT JOIN inventory i ON i.variant_id = pv.id
            WHERE pv.product_id = %s AND pv.size = %s AND pv.color = %s
            """,
            (product_id, size, color),
        )
        if variant:
            return variant

    if size:
        variant = query_one(
            """
            SELECT pv.id, pv.product_id, pv.size, pv.color, COALESCE(i.stock_quantity, 0) AS stock_quantity
            FROM product_variants pv
            LEFT JOIN inventory i ON i.variant_id = pv.id
            WHERE pv.product_id = %s AND pv.size = %s
            ORDER BY COALESCE(i.stock_quantity, 0) DESC, pv.id ASC
            LIMIT 1
            """,
            (product_id, size),
        )
        if variant:
            return variant

    return query_one(
        """
        SELECT pv.id, pv.product_id, pv.size, pv.color, COALESCE(i.stock_quantity, 0) AS stock_quantity
        FROM product_variants pv
        LEFT JOIN inventory i ON i.variant_id = pv.id
        WHERE pv.product_id = %s
        ORDER BY (COALESCE(i.stock_quantity, 0) > 0) DESC, pv.id ASC
        LIMIT 1
        """,
        (product_id,),
    )


def _add_item_to_cart(user_id, product_id, variant_id=None, size=None, color=None, quantity=1):
    """Shared cart add/merge logic with stock validation."""
    if quantity < 1 or quantity > 20:
        return None, "Quantity must be between 1 and 20.", 400

    product = query_one(
        "SELECT id, name, is_active FROM products WHERE id = %s AND is_active = 1",
        (product_id,),
    )
    if not product:
        return None, "Product not found or unavailable.", 404

    variant = _resolve_variant(product_id, variant_id=variant_id, size=size, color=color)
    if not variant:
        return None, "Selected product variant is not available.", 404

    stock = int(variant["stock_quantity"] or 0)
    if stock <= 0:
        return None, f"{product['name']} ({variant['size']}, {variant['color']}) is out of stock.", 400

    existing = query_one(
        "SELECT id, quantity FROM cart_items WHERE user_id = %s AND variant_id = %s",
        (user_id, variant["id"]),
    )
    new_qty = (existing["quantity"] if existing else 0) + quantity
    if new_qty > stock:
        return None, f"Only {stock} unit(s) available in stock for this variant.", 400

    if existing:
        execute_query(
            "UPDATE cart_items SET quantity = %s WHERE id = %s AND user_id = %s",
            (new_qty, existing["id"], user_id),
        )
        item_id = existing["id"]
    else:
        res = execute_query(
            """
            INSERT INTO cart_items (user_id, product_id, variant_id, quantity)
            VALUES (%s, %s, %s, %s)
            """,
            (user_id, product_id, variant["id"], quantity),
        )
        item_id = res["lastrowid"]

    return {
        "cart_item_id": item_id,
        "product_name": product["name"],
        "size": variant["size"],
        "color": variant["color"],
        "quantity": new_qty,
    }, None, 200


@cart_bp.route("/cart")
@customer_login_required
def view_cart():
    """Shopping cart page."""
    items, totals = get_user_cart_data(session["user_id"])
    return render_template("cart.html", cart_items=items, totals=totals)


@cart_bp.route("/cart/add", methods=["POST"])
@customer_login_required
def add_to_cart():
    """Add a product variant to the customer's cart."""
    try:
        product_id = int(request.form.get("product_id", 0))
        variant_id = request.form.get("variant_id")
        variant_id = int(variant_id) if variant_id else None
        quantity = int(request.form.get("quantity", 1))
    except (TypeError, ValueError):
        flash("Invalid product or quantity selection.", "danger")
        return redirect(request.referrer or url_for("products.home"))

    size = (request.form.get("size") or "").strip() or None
    color = (request.form.get("color") or "").strip() or None

    result, error, _ = _add_item_to_cart(
        session["user_id"],
        product_id,
        variant_id=variant_id,
        size=size,
        color=color,
        quantity=quantity,
    )
    if error:
        flash(error, "danger")
        return redirect(request.referrer or url_for("products.product_details", product_id=product_id))

    flash(
        f"Added {result['product_name']} ({result['size']}, {result['color']}) to your cart.",
        "success",
    )
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/cart/update/<int:item_id>", methods=["POST"])
@customer_login_required
def update_cart_item(item_id):
    """Update cart item quantity (increment, decrement, or explicit value)."""
    user_id = session["user_id"]
    item = query_one(
        """
        SELECT ci.id, ci.quantity, COALESCE(i.stock_quantity, 0) AS stock_quantity
        FROM cart_items ci
        LEFT JOIN inventory i ON i.variant_id = ci.variant_id
        WHERE ci.id = %s AND ci.user_id = %s
        """,
        (item_id, user_id),
    )
    if not item:
        flash("Cart item not found.", "warning")
        return redirect(url_for("cart.view_cart"))

    action = (request.form.get("action") or "").strip()
    if action == "increase":
        new_qty = item["quantity"] + 1
    elif action == "decrease":
        new_qty = item["quantity"] - 1
    else:
        try:
            new_qty = int(request.form.get("quantity", item["quantity"]))
        except (TypeError, ValueError):
            flash("Invalid quantity.", "danger")
            return redirect(url_for("cart.view_cart"))

    if new_qty <= 0:
        execute_query("DELETE FROM cart_items WHERE id = %s AND user_id = %s", (item_id, user_id))
        flash("Item removed from your cart.", "info")
        return redirect(url_for("cart.view_cart"))

    stock = int(item["stock_quantity"] or 0)
    if new_qty > stock:
        flash(f"Only {stock} unit(s) available in stock.", "warning")
        return redirect(url_for("cart.view_cart"))

    execute_query(
        "UPDATE cart_items SET quantity = %s WHERE id = %s AND user_id = %s",
        (new_qty, item_id, user_id),
    )
    flash("Cart quantity updated.", "success")
    return redirect(url_for("cart.view_cart"))


@cart_bp.route("/cart/remove/<int:item_id>", methods=["POST"])
@customer_login_required
def remove_cart_item(item_id):
    """Remove an item from the customer's cart."""
    res = execute_query(
        "DELETE FROM cart_items WHERE id = %s AND user_id = %s",
        (item_id, session["user_id"]),
    )
    if res["rowcount"]:
        flash("Item removed from your cart.", "info")
    else:
        flash("Cart item not found.", "warning")
    return redirect(url_for("cart.view_cart"))


# ---------------------------------------------------------------------------
# Cart REST APIs
# ---------------------------------------------------------------------------

@cart_bp.route("/api/cart", methods=["GET"])
@customer_login_required
def api_get_cart():
    """REST API: Retrieve the logged-in customer's cart."""
    items, totals = get_user_cart_data(session["user_id"])
    return jsonify({"items": items, "summary": totals, "count": sum(i["quantity"] for i in items)}), 200


@cart_bp.route("/api/cart", methods=["POST"])
@customer_login_required
def api_add_to_cart():
    """REST API: Add a product/variant to the logged-in customer's cart."""
    data = request.get_json(silent=True) or {}
    try:
        product_id = int(data.get("product_id", 0))
        variant_id = int(data["variant_id"]) if data.get("variant_id") else None
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid product_id, variant_id, or quantity."}), 400

    size = (data.get("size") or "").strip() or None
    color = (data.get("color") or "").strip() or None

    result, error, status_code = _add_item_to_cart(
        session["user_id"],
        product_id,
        variant_id=variant_id,
        size=size,
        color=color,
        quantity=quantity,
    )
    if error:
        return jsonify({"error": error}), status_code

    items, totals = get_user_cart_data(session["user_id"])
    return jsonify(
        {
            "message": "Added to cart.",
            "added": result,
            "items": items,
            "summary": totals,
        }
    ), 201


@cart_bp.route("/api/cart/<int:item_id>", methods=["PUT"])
@customer_login_required
def api_update_cart_item(item_id):
    """REST API: Update cart item quantity."""
    user_id = session["user_id"]
    data = request.get_json(silent=True) or {}
    try:
        quantity = int(data.get("quantity"))
    except (TypeError, ValueError):
        return jsonify({"error": "A valid integer quantity is required."}), 400

    item = query_one(
        """
        SELECT ci.id, COALESCE(i.stock_quantity, 0) AS stock_quantity
        FROM cart_items ci
        LEFT JOIN inventory i ON i.variant_id = ci.variant_id
        WHERE ci.id = %s AND ci.user_id = %s
        """,
        (item_id, user_id),
    )
    if not item:
        return jsonify({"error": "Cart item not found."}), 404

    if quantity <= 0:
        execute_query("DELETE FROM cart_items WHERE id = %s AND user_id = %s", (item_id, user_id))
        items, totals = get_user_cart_data(user_id)
        return jsonify({"message": "Cart item removed.", "items": items, "summary": totals}), 200

    stock = int(item["stock_quantity"] or 0)
    if quantity > stock:
        return jsonify({"error": f"Only {stock} unit(s) available in stock."}), 400

    execute_query(
        "UPDATE cart_items SET quantity = %s WHERE id = %s AND user_id = %s",
        (quantity, item_id, user_id),
    )
    items, totals = get_user_cart_data(user_id)
    return jsonify({"message": "Cart updated.", "items": items, "summary": totals}), 200


@cart_bp.route("/api/cart/<int:item_id>", methods=["DELETE"])
@customer_login_required
def api_remove_cart_item(item_id):
    """REST API: Remove an item from the cart."""
    user_id = session["user_id"]
    res = execute_query(
        "DELETE FROM cart_items WHERE id = %s AND user_id = %s",
        (item_id, user_id),
    )
    if not res["rowcount"]:
        return jsonify({"error": "Cart item not found."}), 404

    items, totals = get_user_cart_data(user_id)
    return jsonify({"message": "Cart item removed.", "items": items, "summary": totals}), 200
