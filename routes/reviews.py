"""Product ratings and verified-buyer reviews routes and REST APIs."""

from flask import Blueprint, flash, jsonify, redirect, request, session, url_for

from database.db import execute_query, query_all, query_one
from routes.helpers import customer_login_required, to_float

reviews_bp = Blueprint("reviews", __name__)


def _create_verified_review(user_id, product_id, rating, title, comment):
    """Validate and insert a review only if the customer purchased the product."""
    product = query_one(
        "SELECT id, name FROM products WHERE id = %s AND is_active = 1",
        (product_id,),
    )
    if not product:
        return None, "Product not found.", 404

    if rating < 1 or rating > 5:
        return None, "Rating must be between 1 and 5 stars.", 400
    if len(title) < 3 or len(title) > 150:
        return None, "Review title must be between 3 and 150 characters.", 400
    if len(comment) < 10 or len(comment) > 2000:
        return None, "Review comment must be between 10 and 2000 characters.", 400

    purchased_order = query_one(
        """
        SELECT o.id
        FROM orders o
        JOIN order_items oi ON oi.order_id = o.id
        WHERE o.user_id = %s AND oi.product_id = %s AND o.status != 'Cancelled'
        ORDER BY o.created_at DESC
        LIMIT 1
        """,
        (user_id, product_id),
    )
    if not purchased_order:
        return (
            None,
            "Only customers who have purchased this product can submit a review.",
            403,
        )

    existing = query_one(
        "SELECT id FROM reviews WHERE product_id = %s AND user_id = %s",
        (product_id, user_id),
    )
    if existing:
        return None, "You have already reviewed this product.", 409

    res = execute_query(
        """
        INSERT INTO reviews (product_id, user_id, order_id, rating, title, comment, is_verified_purchase)
        VALUES (%s, %s, %s, %s, %s, %s, 1)
        """,
        (product_id, user_id, purchased_order["id"], rating, title, comment),
    )
    return {
        "review_id": res["lastrowid"],
        "product_id": product_id,
        "rating": rating,
        "title": title,
        "comment": comment,
        "is_verified_purchase": True,
    }, None, 201


@reviews_bp.route("/product/<int:product_id>/review", methods=["POST"])
@customer_login_required
def submit_review(product_id):
    """Web form handler to submit a verified customer review."""
    try:
        rating = int(request.form.get("rating", 0))
    except (TypeError, ValueError):
        rating = 0
    title = (request.form.get("title") or "").strip()
    comment = (request.form.get("comment") or "").strip()

    _, error, _ = _create_verified_review(
        session["user_id"], product_id, rating, title, comment
    )
    if error:
        flash(error, "danger")
    else:
        flash("Thank you! Your verified review has been published.", "success")

    return redirect(url_for("products.product_details", product_id=product_id))


# ---------------------------------------------------------------------------
# Reviews REST APIs
# ---------------------------------------------------------------------------

@reviews_bp.route("/api/reviews/<int:product_id>", methods=["GET"])
def api_get_product_reviews(product_id):
    """REST API: Fetch all reviews and rating summary for a product."""
    product = query_one("SELECT id, name FROM products WHERE id = %s", (product_id,))
    if not product:
        return jsonify({"error": "Product not found."}), 404

    reviews = query_all(
        """
        SELECT r.id, r.product_id, r.rating, r.title, r.comment,
               r.is_verified_purchase, r.created_at, u.full_name AS reviewer_name
        FROM reviews r
        JOIN users u ON u.id = r.user_id
        WHERE r.product_id = %s
        ORDER BY r.created_at DESC
        """,
        (product_id,),
    )
    for rev in reviews:
        if rev.get("created_at"):
            rev["created_at"] = str(rev["created_at"])

    summary = query_one(
        """
        SELECT ROUND(AVG(rating), 1) AS average_rating, COUNT(*) AS total_reviews
        FROM reviews
        WHERE product_id = %s
        """,
        (product_id,),
    ) or {"average_rating": 0.0, "total_reviews": 0}

    return jsonify(
        {
            "product_id": product_id,
            "average_rating": to_float(summary["average_rating"], 0.0),
            "total_reviews": int(summary["total_reviews"] or 0),
            "reviews": reviews,
        }
    ), 200


@reviews_bp.route("/api/reviews", methods=["POST"])
@customer_login_required
def api_add_review():
    """REST API: Submit a rating and review for a purchased product."""
    data = request.get_json(silent=True) or {}
    try:
        product_id = int(data.get("product_id", 0))
        rating = int(data.get("rating", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "Valid product_id and integer rating (1-5) are required."}), 400

    title = (data.get("title") or "").strip()
    comment = (data.get("comment") or "").strip()

    review, error, status_code = _create_verified_review(
        session["user_id"], product_id, rating, title, comment
    )
    if error:
        return jsonify({"error": error}), status_code

    return jsonify({"message": "Review submitted successfully.", "review": review}), 201
