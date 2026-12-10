"""Product catalog, category pages, filtering, and REST APIs for StyleKart."""

from flask import Blueprint, jsonify, render_template, request, session

from database.db import query_all, query_one
from routes.helpers import enrich_products

products_bp = Blueprint("products", __name__)


def _fetch_filtered_products(
    section=None,
    category_slug=None,
    search_query=None,
    min_price=None,
    max_price=None,
    size=None,
    color=None,
    sort_by="newest",
    featured=None,
    new_arrival=None,
    best_seller=None,
):
    """Query active products with dynamic parameterized filtering and sorting."""
    where_clauses = ["p.is_active = 1"]
    params = []

    if section in ("women", "men", "accessories"):
        where_clauses.append("p.section = %s")
        params.append(section)

    if category_slug:
        where_clauses.append("(c.slug = %s OR c.name = %s)")
        params.extend([category_slug, category_slug])

    if search_query:
        like_term = f"%{search_query.strip()}%"
        where_clauses.append(
            "(p.name LIKE %s OR p.description LIKE %s OR p.brand LIKE %s OR c.name LIKE %s)"
        )
        params.extend([like_term, like_term, like_term, like_term])

    if min_price is not None:
        where_clauses.append("(p.price * (1 - p.discount_percent / 100.0)) >= %s")
        params.append(float(min_price))

    if max_price is not None:
        where_clauses.append("(p.price * (1 - p.discount_percent / 100.0)) <= %s")
        params.append(float(max_price))

    if size:
        where_clauses.append(
            "EXISTS (SELECT 1 FROM product_variants pv WHERE pv.product_id = p.id AND pv.size = %s)"
        )
        params.append(size)

    if color:
        where_clauses.append(
            "EXISTS (SELECT 1 FROM product_variants pv WHERE pv.product_id = p.id AND pv.color = %s)"
        )
        params.append(color)

    if featured is not None:
        where_clauses.append("p.is_featured = %s")
        params.append(1 if featured else 0)

    if new_arrival is not None:
        where_clauses.append("p.is_new_arrival = %s")
        params.append(1 if new_arrival else 0)

    if best_seller is not None:
        where_clauses.append("p.is_best_seller = %s")
        params.append(1 if best_seller else 0)

    sort_map = {
        "newest": "p.created_at DESC, p.id DESC",
        "price_asc": "(p.price * (1 - p.discount_percent / 100.0)) ASC, p.id DESC",
        "price_desc": "(p.price * (1 - p.discount_percent / 100.0)) DESC, p.id DESC",
        "discount": "p.discount_percent DESC, p.id DESC",
        "name_asc": "p.name ASC",
    }
    order_sql = sort_map.get(sort_by, sort_map["newest"])

    where_sql = " AND ".join(where_clauses)
    rows = query_all(
        f"""
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE {where_sql}
        ORDER BY {order_sql}
        """,
        tuple(params),
    )
    return enrich_products(rows)


def _get_filter_options(section=None):
    """Return available subcategories, sizes, and colours for a section."""
    sec_clause = "AND c.section = %s" if section else ""
    sec_params = (section,) if section else ()

    subcategories = query_all(
        f"""
        SELECT c.id, c.name, c.slug
        FROM categories c
        WHERE c.parent_id IS NOT NULL {sec_clause}
        ORDER BY c.display_order ASC, c.name ASC
        """,
        sec_params,
    )

    prod_sec_clause = "AND p.section = %s" if section else ""
    sizes = query_all(
        f"""
        SELECT DISTINCT pv.size
        FROM product_variants pv
        JOIN products p ON p.id = pv.product_id
        WHERE p.is_active = 1 {prod_sec_clause}
        ORDER BY pv.size ASC
        """,
        sec_params,
    )
    colors = query_all(
        f"""
        SELECT DISTINCT pv.color, pv.color_hex
        FROM product_variants pv
        JOIN products p ON p.id = pv.product_id
        WHERE p.is_active = 1 {prod_sec_clause}
        ORDER BY pv.color ASC
        """,
        sec_params,
    )
    return {
        "subcategories": subcategories,
        "sizes": [r["size"] for r in sizes],
        "colors": colors,
    }


def _parse_float_arg(name):
    raw = (request.args.get(name) or "").strip()
    if not raw:
        return None
    try:
        val = float(raw)
        return val if val >= 0 else None
    except ValueError:
        return None


def _render_category_page(section, template_name, page_title, page_subtitle):
    q = (request.args.get("q") or "").strip()
    category_slug = (request.args.get("category") or "").strip()
    min_price = _parse_float_arg("min_price")
    max_price = _parse_float_arg("max_price")
    size = (request.args.get("size") or "").strip()
    color = (request.args.get("color") or "").strip()
    sort_by = (request.args.get("sort") or "newest").strip()

    products = _fetch_filtered_products(
        section=section,
        category_slug=category_slug or None,
        search_query=q or None,
        min_price=min_price,
        max_price=max_price,
        size=size or None,
        color=color or None,
        sort_by=sort_by,
    )
    filters = _get_filter_options(section=section)

    return render_template(
        template_name,
        page_title=page_title,
        page_subtitle=page_subtitle,
        section=section,
        products=products,
        filters=filters,
        active_filters={
            "q": q,
            "category": category_slug,
            "min_price": request.args.get("min_price", ""),
            "max_price": request.args.get("max_price", ""),
            "size": size,
            "color": color,
            "sort": sort_by,
        },
    )


@products_bp.route("/")
def home():
    """Render the StyleKart homepage with hero banner and curated collections."""
    featured_products = _fetch_filtered_products(featured=True)[:8]
    new_arrivals = _fetch_filtered_products(new_arrival=True)[:8]
    best_sellers = _fetch_filtered_products(best_seller=True)[:8]
    women_preview = _fetch_filtered_products(section="women")[:4]
    men_preview = _fetch_filtered_products(section="men")[:4]
    accessories_preview = _fetch_filtered_products(section="accessories")[:4]

    return render_template(
        "index.html",
        featured_products=featured_products,
        new_arrivals=new_arrivals,
        best_sellers=best_sellers,
        women_preview=women_preview,
        men_preview=men_preview,
        accessories_preview=accessories_preview,
    )


@products_bp.route("/women")
def women_page():
    """Women's fashion shopping page."""
    return _render_category_page(
        section="women",
        template_name="women.html",
        page_title="Women's Collection",
        page_subtitle="Effortless silhouettes across tops, midi dresses, chikankari kurtis, denim, and festive ethnic wear.",
    )


@products_bp.route("/men")
def men_page():
    """Men's fashion shopping page."""
    return _render_category_page(
        section="men",
        template_name="men.html",
        page_title="Men's Collection",
        page_subtitle="Sharp tailoring, Supima cotton essentials, selvedge denim, and modern casual wear.",
    )


@products_bp.route("/accessories")
def accessories_page():
    """Fashion accessories shopping page."""
    return _render_category_page(
        section="accessories",
        template_name="accessories.html",
        page_title="Accessories Collection",
        page_subtitle="Rose-gold watches, quilted handbags, fine jewellery, sunglasses, belts, and RFID wallets.",
    )


@products_bp.route("/shop")
def shop_all():
    """Global search and combined catalog page."""
    return _render_category_page(
        section=None,
        template_name="women.html",
        page_title="All StyleKart Collections",
        page_subtitle="Explore curated fashion across Women, Men, and Accessories.",
    )


@products_bp.route("/product/<int:product_id>")
def product_details(product_id):
    """Render full product details, variants, stock, and customer reviews."""
    row = query_one(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.id = %s AND p.is_active = 1
        """,
        (product_id,),
    )
    if not row:
        return render_template("404.html", message="Product not found."), 404

    product = enrich_products([row])[0]

    reviews = query_all(
        """
        SELECT r.id, r.rating, r.title, r.comment, r.is_verified_purchase, r.created_at,
               u.full_name AS reviewer_name
        FROM reviews r
        JOIN users u ON u.id = r.user_id
        WHERE r.product_id = %s
        ORDER BY r.created_at DESC
        """,
        (product_id,),
    )

    can_review = False
    has_reviewed = False
    user_id = session.get("user_id")
    if user_id:
        purchased = query_one(
            """
            SELECT o.id
            FROM orders o
            JOIN order_items oi ON oi.order_id = o.id
            WHERE o.user_id = %s AND oi.product_id = %s AND o.status != 'Cancelled'
            LIMIT 1
            """,
            (user_id, product_id),
        )
        existing_review = query_one(
            "SELECT id FROM reviews WHERE user_id = %s AND product_id = %s",
            (user_id, product_id),
        )
        has_reviewed = bool(existing_review)
        can_review = bool(purchased and not existing_review)

    related = _fetch_filtered_products(section=product["section"])
    related = [item for item in related if item["id"] != product_id][:4]

    return render_template(
        "product_details.html",
        product=product,
        reviews=reviews,
        can_review=can_review,
        has_reviewed=has_reviewed,
        related_products=related,
    )


# ---------------------------------------------------------------------------
# Product Catalog REST APIs
# ---------------------------------------------------------------------------

@products_bp.route("/api/products", methods=["GET"])
def api_get_products():
    """REST API: List, filter, and sort products."""
    products = _fetch_filtered_products(
        section=(request.args.get("section") or "").strip().lower() or None,
        category_slug=(request.args.get("category") or "").strip() or None,
        search_query=(request.args.get("q") or "").strip() or None,
        min_price=_parse_float_arg("min_price"),
        max_price=_parse_float_arg("max_price"),
        size=(request.args.get("size") or "").strip() or None,
        color=(request.args.get("color") or "").strip() or None,
        sort_by=(request.args.get("sort") or "newest").strip(),
    )
    return jsonify({"count": len(products), "products": products}), 200


@products_bp.route("/api/products/<int:product_id>", methods=["GET"])
def api_get_product_by_id(product_id):
    """REST API: Get a single product with images, variants, stock, and reviews."""
    row = query_one(
        """
        SELECT p.*, c.name AS category_name, c.slug AS category_slug
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE p.id = %s AND p.is_active = 1
        """,
        (product_id,),
    )
    if not row:
        return jsonify({"error": "Product not found."}), 404

    product = enrich_products([row])[0]
    reviews = query_all(
        """
        SELECT r.id, r.rating, r.title, r.comment, r.is_verified_purchase, r.created_at,
               u.full_name AS reviewer_name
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
    product["reviews"] = reviews
    return jsonify({"product": product}), 200


@products_bp.route("/api/products/category/<section>", methods=["GET"])
def api_get_products_by_category(section):
    """REST API: Get products by section (women, men, accessories) or subcategory slug."""
    sec_lower = section.strip().lower()
    if sec_lower in ("women", "men", "accessories"):
        products = _fetch_filtered_products(
            section=sec_lower,
            category_slug=(request.args.get("category") or "").strip() or None,
            search_query=(request.args.get("q") or "").strip() or None,
            min_price=_parse_float_arg("min_price"),
            max_price=_parse_float_arg("max_price"),
            size=(request.args.get("size") or "").strip() or None,
            color=(request.args.get("color") or "").strip() or None,
            sort_by=(request.args.get("sort") or "newest").strip(),
        )
    else:
        products = _fetch_filtered_products(category_slug=sec_lower)
    return jsonify({"category": sec_lower, "count": len(products), "products": products}), 200


@products_bp.route("/api/products/search", methods=["GET"])
def api_search_products():
    """REST API: Search products by keyword."""
    q = (request.args.get("q") or "").strip()
    if not q:
        return jsonify({"error": "Search query parameter 'q' is required."}), 400
    products = _fetch_filtered_products(search_query=q)
    return jsonify({"query": q, "count": len(products), "products": products}), 200
