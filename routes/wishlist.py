"""Wishlist routes and REST APIs for StyleKart."""

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for

from database.db import execute_query, query_all, query_one
from routes.cart import _add_item_to_cart
from routes.helpers import FALLBACK_IMAGE_URL, calculate_final_price, customer_login_required, to_float

wishlist_bp = Blueprint("wishlist", __name__)


def get_user_wishlist(user_id):
    """Fetch all wishlist items for the logged-in customer."""
    rows = query_all(
        """
        SELECT wi.id AS wishlist_item_id, wi.product_id, wi.created_at,
               p.name AS product_name, p.brand, p.section, p.price, p.discount_percent,
               COALESCE((SELECT SUM(i.stock_quantity) FROM inventory i WHERE i.product_id = p.id), 0) AS total_stock,
               COALESCE(
                 (SELECT pi.image_url FROM product_images pi
                  WHERE pi.product_id = p.id
                  ORDER BY pi.is_primary DESC, pi.display_order ASC, pi.id ASC LIMIT 1),
                 %s
               ) AS image_url
        FROM wishlist_items wi
        JOIN products p ON p.id = wi.product_id
        WHERE wi.user_id = %s AND p.is_active = 1
        ORDER BY wi.created_at DESC
        """,
        (FALLBACK_IMAGE_URL, user_id),
    )
    items = []
    for row in rows:
        item = dict(row)
        item["price"] = to_float(item["price"])
        item["discount_percent"] = to_float(item["discount_percent"])
        item["final_price"] = calculate_final_price(item["price"], item["discount_percent"])
        item["in_stock"] = int(item["total_stock"] or 0) > 0
        if item.get("created_at"):
            item["created_at"] = str(item["created_at"])
        items.append(item)
    return items


@wishlist_bp.route("/wishlist")
@customer_login_required
def view_wishlist():
    """Render the customer's wishlist page."""
    items = get_user_wishlist(session["user_id"])
    return render_template("wishlist.html", wishlist_items=items)


@wishlist_bp.route("/wishlist/add/<int:product_id>", methods=["POST"])
@wishlist_bp.route("/wishlist/toggle/<int:product_id>", methods=["POST"])
@customer_login_required
def toggle_wishlist(product_id):
    """Add or toggle a product in the logged-in customer's wishlist."""
    user_id = session["user_id"]
    product = query_one(
        "SELECT id, name FROM products WHERE id = %s AND is_active = 1",
        (product_id,),
    )
    if not product:
        flash("Product not found.", "warning")
        return redirect(request.referrer or url_for("products.home"))

    existing = query_one(
        "SELECT id FROM wishlist_items WHERE user_id = %s AND product_id = %s",
        (user_id, product_id),
    )
    mode = (request.form.get("mode") or "toggle").strip().lower()

    if existing and mode == "toggle":
        execute_query(
            "DELETE FROM wishlist_items WHERE id = %s AND user_id = %s",
            (existing["id"], user_id),
        )
        flash(f"Removed {product['name']} from your wishlist.", "info")
    elif existing:
        flash(f"{product['name']} is already in your wishlist.", "info")
    else:
        execute_query(
            "INSERT INTO wishlist_items (user_id, product_id) VALUES (%s, %s)",
            (user_id, product_id),
        )
        flash(f"Saved {product['name']} to your wishlist.", "success")

    return redirect(request.referrer or url_for("wishlist.view_wishlist"))


@wishlist_bp.route("/wishlist/remove/<int:item_id>", methods=["POST"])
@customer_login_required
def remove_wishlist_item(item_id):
    """Remove an item from the customer's wishlist."""
    res = execute_query(
        "DELETE FROM wishlist_items WHERE id = %s AND user_id = %s",
        (item_id, session["user_id"]),
    )
    if res["rowcount"]:
        flash("Item removed from your wishlist.", "info")
    else:
        flash("Wishlist item not found.", "warning")
    return redirect(url_for("wishlist.view_wishlist"))


@wishlist_bp.route("/wishlist/move-to-cart/<int:item_id>", methods=["POST"])
@customer_login_required
def move_wishlist_to_cart(item_id):
    """Move a wishlist item into the shopping cart."""
    user_id = session["user_id"]
    wish = query_one(
        "SELECT id, product_id FROM wishlist_items WHERE id = %s AND user_id = %s",
        (item_id, user_id),
    )
    if not wish:
        flash("Wishlist item not found.", "warning")
        return redirect(url_for("wishlist.view_wishlist"))

    result, error, _ = _add_item_to_cart(user_id, wish["product_id"], quantity=1)
    if error:
        flash(error, "danger")
        return redirect(url_for("wishlist.view_wishlist"))

    execute_query("DELETE FROM wishlist_items WHERE id = %s AND user_id = %s", (item_id, user_id))
    flash(f"Moved {result['product_name']} ({result['size']}, {result['color']}) to your cart.", "success")
    return redirect(url_for("cart.view_cart"))


# ---------------------------------------------------------------------------
# Wishlist REST APIs
# ---------------------------------------------------------------------------

@wishlist_bp.route("/api/wishlist", methods=["GET"])
@customer_login_required
def api_get_wishlist():
    """REST API: List all wishlist items for the logged-in customer."""
    items = get_user_wishlist(session["user_id"])
    return jsonify({"count": len(items), "items": items}), 200


@wishlist_bp.route("/api/wishlist", methods=["POST"])
@customer_login_required
def api_add_wishlist():
    """REST API: Add a product to the customer's wishlist without duplicates."""
    data = request.get_json(silent=True) or {}
    try:
        product_id = int(data.get("product_id", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid product_id is required."}), 400

    product = query_one(
        "SELECT id, name FROM products WHERE id = %s AND is_active = 1",
        (product_id,),
    )
    if not product:
        return jsonify({"error": "Product not found."}), 404

    user_id = session["user_id"]
    existing = query_one(
        "SELECT id FROM wishlist_items WHERE user_id = %s AND product_id = %s",
        (user_id, product_id),
    )
    if existing:
        return jsonify(
            {
                "message": "Product is already in your wishlist.",
                "wishlist_item_id": existing["id"],
            }
        ), 200

    res = execute_query(
        "INSERT INTO wishlist_items (user_id, product_id) VALUES (%s, %s)",
        (user_id, product_id),
    )
    return jsonify(
        {
            "message": "Added to wishlist.",
            "wishlist_item_id": res["lastrowid"],
            "product_id": product_id,
        }
    ), 201


@wishlist_bp.route("/api/wishlist/<int:item_id>", methods=["DELETE"])
@customer_login_required
def api_remove_wishlist(item_id):
    """REST API: Remove an item from the customer's wishlist."""
    res = execute_query(
        "DELETE FROM wishlist_items WHERE id = %s AND user_id = %s",
        (item_id, session["user_id"]),
    )
    if not res["rowcount"]:
        return jsonify({"error": "Wishlist item not found."}), 404
    return jsonify({"message": "Removed from wishlist."}), 200
