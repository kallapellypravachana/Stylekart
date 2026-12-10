"""Cash-on-Delivery checkout, order placement, and order history routes & APIs."""

from datetime import datetime, timezone
import uuid
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for

from database.db import query_all, query_one, transaction
from routes.cart import get_user_cart_data
from routes.helpers import (
    FALLBACK_IMAGE_URL,
    calculate_final_price,
    compute_cart_totals,
    customer_login_required,
    to_float,
    validate_phone,
    validate_pin,
)

orders_bp = Blueprint("orders", __name__)


def _validate_shipping_data(data):
    customer_name = (data.get("customer_name") or "").strip()
    customer_phone = (data.get("customer_phone") or "").strip()
    delivery_address = (data.get("delivery_address") or "").strip()
    city = (data.get("city") or "").strip()
    state = (data.get("state") or "").strip()
    pin_code = (data.get("pin_code") or "").strip()
    payment_method = (data.get("payment_method") or "Cash on Delivery").strip()
    notes = (data.get("notes") or "").strip()[:500]

    if payment_method != "Cash on Delivery":
        return None, "Only Cash on Delivery (COD) is supported on StyleKart."
    if len(customer_name) < 2 or len(customer_name) > 120:
        return None, "Please enter a valid recipient name."
    if not validate_phone(customer_phone):
        return None, "Please enter a valid 10 to 13 digit mobile number."
    if len(delivery_address) < 8 or len(delivery_address) > 300:
        return None, "Please enter a complete delivery address (minimum 8 characters)."
    if len(city) < 2 or len(city) > 100:
        return None, "Please enter a valid city."
    if len(state) < 2 or len(state) > 100:
        return None, "Please enter a valid state."
    if not validate_pin(pin_code):
        return None, "Please enter a valid 5 or 6 digit PIN code."

    return {
        "customer_name": customer_name,
        "customer_phone": customer_phone,
        "delivery_address": delivery_address,
        "city": city,
        "state": state,
        "pin_code": pin_code,
        "payment_method": "Cash on Delivery",
        "notes": notes or None,
    }, None


def _place_cod_order(user_id, shipping_data):
    """Execute transactional COD order placement with row-level inventory locking."""
    free_threshold = current_app.config.get("FREE_SHIPPING_THRESHOLD", 999.0)
    shipping_fee = current_app.config.get("STANDARD_SHIPPING_FEE", 79.0)

    with transaction() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT ci.id AS cart_item_id, ci.product_id, ci.variant_id, ci.quantity,
                       p.name AS product_name, p.price, p.discount_percent, p.is_active,
                       pv.size, pv.color,
                       COALESCE(i.stock_quantity, 0) AS stock_quantity
                FROM cart_items ci
                JOIN products p ON p.id = ci.product_id
                JOIN product_variants pv ON pv.id = ci.variant_id
                LEFT JOIN inventory i ON i.variant_id = pv.id
                WHERE ci.user_id = %s
                FOR UPDATE
                """,
                (user_id,),
            )
            cart_rows = cursor.fetchall()

            if not cart_rows:
                raise ValueError("Your shopping cart is empty.")

            order_lines = []
            for row in cart_rows:
                if not row["is_active"]:
                    raise ValueError(f"'{row['product_name']}' is no longer available.")
                qty = int(row["quantity"])
                available = int(row["stock_quantity"] or 0)
                if available < qty:
                    raise ValueError(
                        f"Insufficient stock for {row['product_name']} ({row['size']}, {row['color']}). Available: {available}."
                    )

                unit_price = to_float(row["price"])
                discount_pct = to_float(row["discount_percent"])
                final_unit_price = calculate_final_price(unit_price, discount_pct)
                line_total = round(final_unit_price * qty, 2)
                order_lines.append(
                    {
                        "product_id": row["product_id"],
                        "variant_id": row["variant_id"],
                        "product_name": row["product_name"],
                        "size": row["size"],
                        "color": row["color"],
                        "unit_price": unit_price,
                        "discount_percent": discount_pct,
                        "final_unit_price": final_unit_price,
                        "quantity": qty,
                        "line_total": line_total,
                    }
                )

            totals = compute_cart_totals(
                order_lines,
                free_shipping_threshold=free_threshold,
                shipping_fee=shipping_fee,
            )

            cursor.execute(
                """
                INSERT INTO addresses (user_id, full_name, phone, address_line, city, state, pin_code, is_default)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 1)
                """,
                (
                    user_id,
                    shipping_data["customer_name"],
                    shipping_data["customer_phone"],
                    shipping_data["delivery_address"],
                    shipping_data["city"],
                    shipping_data["state"],
                    shipping_data["pin_code"],
                ),
            )
            address_id = cursor.lastrowid

            order_number = f"SK-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
            cursor.execute(
                """
                INSERT INTO orders (
                    order_number, user_id, address_id, customer_name, customer_phone,
                    delivery_address, city, state, pin_code, payment_method,
                    subtotal_amount, shipping_amount, total_amount, status, notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Cash on Delivery', %s, %s, %s, 'Pending', %s)
                """,
                (
                    order_number,
                    user_id,
                    address_id,
                    shipping_data["customer_name"],
                    shipping_data["customer_phone"],
                    shipping_data["delivery_address"],
                    shipping_data["city"],
                    shipping_data["state"],
                    shipping_data["pin_code"],
                    totals["subtotal"],
                    totals["shipping"],
                    totals["total"],
                    shipping_data["notes"],
                ),
            )
            order_id = cursor.lastrowid

            for line in order_lines:
                cursor.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, variant_id, product_name, size, color,
                        unit_price, discount_percent, final_unit_price, quantity, line_total
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        order_id,
                        line["product_id"],
                        line["variant_id"],
                        line["product_name"],
                        line["size"],
                        line["color"],
                        line["unit_price"],
                        line["discount_percent"],
                        line["final_unit_price"],
                        line["quantity"],
                        line["line_total"],
                    ),
                )
                cursor.execute(
                    """
                    UPDATE inventory
                    SET stock_quantity = stock_quantity - %s
                    WHERE variant_id = %s AND stock_quantity >= %s
                    """,
                    (line["quantity"], line["variant_id"], line["quantity"]),
                )
                if cursor.rowcount == 0:
                    raise ValueError(
                        f"Stock changed during checkout for {line['product_name']}. Please try again."
                    )

            cursor.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))

    return {
        "order_id": order_id,
        "order_number": order_number,
        "payment_method": "Cash on Delivery",
        "subtotal_amount": totals["subtotal"],
        "shipping_amount": totals["shipping"],
        "total_amount": totals["total"],
        "status": "Pending",
        "items": order_lines,
    }


def _fetch_user_orders(user_id):
    orders = query_all(
        """
        SELECT id, order_number, customer_name, customer_phone, delivery_address,
               city, state, pin_code, payment_method, subtotal_amount, shipping_amount,
               total_amount, status, notes, created_at
        FROM orders
        WHERE user_id = %s
        ORDER BY created_at DESC, id DESC
        """,
        (user_id,),
    )
    if not orders:
        return []

    order_ids = [o["id"] for o in orders]
    placeholders = ",".join(["%s"] * len(order_ids))
    items = query_all(
        f"""
        SELECT oi.*,
               COALESCE(
                 (SELECT pi.image_url FROM product_images pi
                  WHERE pi.product_id = oi.product_id
                  ORDER BY pi.is_primary DESC, pi.display_order ASC, pi.id ASC LIMIT 1),
                 %s
               ) AS image_url
        FROM order_items oi
        WHERE oi.order_id IN ({placeholders})
        ORDER BY oi.id ASC
        """,
        tuple([FALLBACK_IMAGE_URL] + order_ids),
    )

    items_by_oid = {}
    for item in items:
        it = dict(item)
        it["unit_price"] = to_float(it["unit_price"])
        it["discount_percent"] = to_float(it["discount_percent"])
        it["final_unit_price"] = to_float(it["final_unit_price"])
        it["line_total"] = to_float(it["line_total"])
        if it.get("created_at"):
            it["created_at"] = str(it["created_at"])
        items_by_oid.setdefault(it["order_id"], []).append(it)

    formatted = []
    for o in orders:
        ord_dict = dict(o)
        ord_dict["subtotal_amount"] = to_float(ord_dict["subtotal_amount"])
        ord_dict["shipping_amount"] = to_float(ord_dict["shipping_amount"])
        ord_dict["total_amount"] = to_float(ord_dict["total_amount"])
        if ord_dict.get("created_at"):
            ord_dict["created_at"] = str(ord_dict["created_at"])
        ord_dict["items"] = items_by_oid.get(ord_dict["id"], [])
        formatted.append(ord_dict)
    return formatted


def _fetch_single_user_order(user_id, order_id):
    order = query_one(
        """
        SELECT id, order_number, user_id, customer_name, customer_phone, delivery_address,
               city, state, pin_code, payment_method, subtotal_amount, shipping_amount,
               total_amount, status, notes, created_at
        FROM orders
        WHERE id = %s AND user_id = %s
        """,
        (order_id, user_id),
    )
    if not order:
        return None

    items = query_all(
        """
        SELECT oi.*,
               COALESCE(
                 (SELECT pi.image_url FROM product_images pi
                  WHERE pi.product_id = oi.product_id
                  ORDER BY pi.is_primary DESC, pi.display_order ASC, pi.id ASC LIMIT 1),
                 %s
               ) AS image_url
        FROM order_items oi
        WHERE oi.order_id = %s
        ORDER BY oi.id ASC
        """,
        (FALLBACK_IMAGE_URL, order_id),
    )
    formatted_items = []
    for item in items:
        it = dict(item)
        it["unit_price"] = to_float(it["unit_price"])
        it["discount_percent"] = to_float(it["discount_percent"])
        it["final_unit_price"] = to_float(it["final_unit_price"])
        it["line_total"] = to_float(it["line_total"])
        if it.get("created_at"):
            it["created_at"] = str(it["created_at"])
        formatted_items.append(it)

    ord_dict = dict(order)
    ord_dict["subtotal_amount"] = to_float(ord_dict["subtotal_amount"])
    ord_dict["shipping_amount"] = to_float(ord_dict["shipping_amount"])
    ord_dict["total_amount"] = to_float(ord_dict["total_amount"])
    if ord_dict.get("created_at"):
        ord_dict["created_at"] = str(ord_dict["created_at"])
    ord_dict["items"] = formatted_items
    return ord_dict


@orders_bp.route("/checkout", methods=["GET", "POST"])
@customer_login_required
def checkout():
    """Cash-on-Delivery checkout page and submission handler."""
    user_id = session["user_id"]
    cart_items, totals = get_user_cart_data(user_id)

    if not cart_items:
        flash("Your cart is empty. Add items before checking out.", "warning")
        return redirect(url_for("cart.view_cart"))

    user = query_one("SELECT full_name, phone FROM users WHERE id = %s", (user_id,)) or {}
    saved_addr = query_one(
        "SELECT full_name, phone, address_line, city, state, pin_code FROM addresses WHERE user_id = %s ORDER BY id DESC LIMIT 1",
        (user_id,),
    ) or {}

    form_data = {
        "customer_name": saved_addr.get("full_name") or user.get("full_name") or "",
        "customer_phone": saved_addr.get("phone") or user.get("phone") or "",
        "delivery_address": saved_addr.get("address_line") or "",
        "city": saved_addr.get("city") or "",
        "state": saved_addr.get("state") or "",
        "pin_code": saved_addr.get("pin_code") or "",
        "notes": "",
    }

    if request.method == "POST":
        shipping_data, error = _validate_shipping_data(request.form)
        if error:
            flash(error, "danger")
            return render_template(
                "checkout.html", cart_items=cart_items, totals=totals, form_data=request.form
            ), 400

        try:
            placed = _place_cod_order(user_id, shipping_data)
        except ValueError as exc:
            flash(str(exc), "danger")
            return render_template(
                "checkout.html", cart_items=cart_items, totals=totals, form_data=request.form
            ), 400

        flash(f"Order {placed['order_number']} confirmed via Cash on Delivery!", "success")
        return redirect(url_for("orders.order_confirmation", order_id=placed["order_id"]))

    return render_template("checkout.html", cart_items=cart_items, totals=totals, form_data=form_data)


@orders_bp.route("/order-confirmation/<int:order_id>")
@customer_login_required
def order_confirmation(order_id):
    """Order confirmation summary page for the owning customer."""
    order = _fetch_single_user_order(session["user_id"], order_id)
    if not order:
        flash("Order not found.", "warning")
        return redirect(url_for("orders.my_orders"))
    return render_template("order_confirmation.html", order=order)


@orders_bp.route("/my-orders")
@customer_login_required
def my_orders():
    """Customer order history page."""
    orders = _fetch_user_orders(session["user_id"])
    return render_template("my_orders.html", orders=orders)


@orders_bp.route("/my-orders/<int:order_id>")
@customer_login_required
def my_order_detail(order_id):
    """Single order detail view for the owning customer."""
    order = _fetch_single_user_order(session["user_id"], order_id)
    if not order:
        flash("Order not found or unauthorized.", "danger")
        return redirect(url_for("orders.my_orders"))
    return render_template("order_confirmation.html", order=order)


# ---------------------------------------------------------------------------
# Orders REST APIs
# ---------------------------------------------------------------------------

@orders_bp.route("/api/orders", methods=["POST"])
@customer_login_required
def api_create_order():
    """REST API: Create a Cash-on-Delivery order from the logged-in customer's cart."""
    data = request.get_json(silent=True) or {}
    shipping_data, error = _validate_shipping_data(data)
    if error:
        return jsonify({"error": error}), 400

    try:
        placed = _place_cod_order(session["user_id"], shipping_data)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify({"message": "Order placed successfully.", "order": placed}), 201


@orders_bp.route("/api/orders", methods=["GET"])
@customer_login_required
def api_get_orders():
    """REST API: Get all orders belonging to the logged-in customer."""
    orders = _fetch_user_orders(session["user_id"])
    return jsonify({"count": len(orders), "orders": orders}), 200


@orders_bp.route("/api/orders/<int:order_id>", methods=["GET"])
@customer_login_required
def api_get_order_details(order_id):
    """REST API: Get details of a specific order owned by the logged-in customer."""
    order = _fetch_single_user_order(session["user_id"], order_id)
    if not order:
        return jsonify({"error": "Order not found."}), 404
    return jsonify({"order": order}), 200
