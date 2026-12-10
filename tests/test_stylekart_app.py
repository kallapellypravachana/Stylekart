"""Automated test suite covering customer auth, catalog, cart, wishlist, COD orders, reviews, and admin CRUD."""

import io
from PIL import Image


def _create_sample_png_bytes():
    buf = io.BytesIO()
    img = Image.new("RGB", (60, 60), color=(231, 84, 128))
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def test_homepage_and_category_pages_render(client):
    for path, expected_text in [
        ("/", b"StyleKart"),
        ("/women", b"Blush Satin Peplum Top"),
        ("/men", b"Tailored Oxford Cotton Slim Shirt"),
        ("/accessories", b"Rose Gold Mesh Chronograph Watch"),
        ("/product/1", b"Add to Cart"),
    ]:
        resp = client.get(path)
        assert resp.status_code == 200
        assert expected_text in resp.data


def test_customer_registration_login_and_duplicate_check(client):
    # Register new customer via API
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Sharma",
            "email": "ananya@example.com",
            "phone": "9876543210",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert reg.status_code == 201
    assert reg.get_json()["user"]["email"] == "ananya@example.com"

    # Duplicate email prevented
    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Ananya Two",
            "email": "ananya@example.com",
            "phone": "9876543211",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )
    assert dup.status_code == 409

    # Logout and test invalid login
    client.post("/api/auth/logout")
    bad = client.post(
        "/api/auth/login",
        json={"email": "ananya@example.com", "password": "WrongPassword"},
    )
    assert bad.status_code == 401

    # Valid login
    ok = client.post(
        "/api/auth/login",
        json={"email": "ananya@example.com", "password": "Password123"},
    )
    assert ok.status_code == 200
    assert client.get("/api/auth/profile").status_code == 200


def test_product_listing_filtering_and_search(client):
    res_women = client.get("/api/products/category/women")
    assert res_women.status_code == 200
    assert res_women.get_json()["count"] >= 1

    res_search = client.get("/api/products/search?q=Oxford")
    assert res_search.status_code == 200
    assert res_search.get_json()["products"][0]["section"] == "men"

    res_detail = client.get("/api/products/1")
    assert res_detail.status_code == 200
    assert len(res_detail.get_json()["product"]["variants"]) >= 1


def test_cart_wishlist_cod_checkout_order_isolation_and_reviews(app, client):
    # Unauthenticated cart access rejected
    assert client.get("/api/cart").status_code == 401

    # Register User A
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Riya Verma",
            "email": "riya@example.com",
            "phone": "9988776655",
            "password": "RiyaPass123",
        },
    )

    # Wishlist add, duplicate handling, and remove
    w1 = client.post("/api/wishlist", json={"product_id": 2})
    assert w1.status_code == 201
    w_dup = client.post("/api/wishlist", json={"product_id": 2})
    assert w_dup.status_code == 200
    wid = w1.get_json()["wishlist_item_id"]
    assert client.get("/api/wishlist").get_json()["count"] == 1
    assert client.delete(f"/api/wishlist/{wid}").status_code == 200

    # Cart add, update, and stock guard
    c_add = client.post("/api/cart", json={"product_id": 1, "variant_id": 1, "quantity": 2})
    assert c_add.status_code == 201
    cart_item_id = c_add.get_json()["added"]["cart_item_id"]

    c_over = client.put(f"/api/cart/{cart_item_id}", json={"quantity": 999})
    assert c_over.status_code == 400

    c_upd = client.put(f"/api/cart/{cart_item_id}", json={"quantity": 3})
    assert c_upd.status_code == 200
    assert c_upd.get_json()["items"][0]["quantity"] == 3

    # Non-COD payment rejected
    bad_order = client.post(
        "/api/orders",
        json={
            "customer_name": "Riya Verma",
            "customer_phone": "9988776655",
            "delivery_address": "12 Rose Avenue, Indiranagar",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pin_code": "560038",
            "payment_method": "Credit Card",
        },
    )
    assert bad_order.status_code == 400

    # Valid COD order succeeds, decrements stock (12 - 3 = 9), and clears cart
    order_res = client.post(
        "/api/orders",
        json={
            "customer_name": "Riya Verma",
            "customer_phone": "9988776655",
            "delivery_address": "12 Rose Avenue, Indiranagar",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pin_code": "560038",
            "payment_method": "Cash on Delivery",
        },
    )
    assert order_res.status_code == 201
    order_id = order_res.get_json()["order"]["order_id"]
    assert order_res.get_json()["order"]["payment_method"] == "Cash on Delivery"
    assert app.test_store["inventory"][0]["stock_quantity"] == 9
    assert client.get("/api/cart").get_json()["count"] == 0

    # Verified buyer can submit review for product 1, but not unpurchased product 3
    rev_unpurchased = client.post(
        "/api/reviews",
        json={
            "product_id": 3,
            "rating": 5,
            "title": "Did not buy yet",
            "comment": "Trying to review an unpurchased watch.",
        },
    )
    assert rev_unpurchased.status_code == 403

    rev_ok = client.post(
        "/api/reviews",
        json={
            "product_id": 1,
            "rating": 5,
            "title": "Beautiful satin blouse",
            "comment": "Fits wonderfully and Cash on Delivery arrived right on time.",
        },
    )
    assert rev_ok.status_code == 201

    # Register User B and ensure User B cannot view User A's order
    client.post("/api/auth/logout")
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Kabir Mehta",
            "email": "kabir@example.com",
            "phone": "9123456780",
            "password": "KabirPass123",
        },
    )
    assert client.get(f"/api/orders/{order_id}").status_code == 404
    assert client.get("/api/orders").get_json()["count"] == 0


def test_admin_auth_product_image_inventory_and_order_management(client):
    # Unauthenticated admin dashboard blocked
    assert client.get("/api/admin/dashboard").status_code == 401
    assert client.get("/admin/dashboard").status_code == 302

    # Admin login
    login_res = client.post(
        "/api/admin/login",
        json={"identifier": "test_admin", "password": "AdminPass!999"},
    )
    assert login_res.status_code == 200

    dash = client.get("/api/admin/dashboard")
    assert dash.status_code == 200
    assert dash.get_json()["metrics"]["total_products"] == 3

    # Add product with multipart image upload
    add_res = client.post(
        "/api/admin/products",
        data={
            "name": "Pink Silk Festive Clutch",
            "section": "accessories",
            "brand": "Roselle Studio",
            "description": "Embroidered rose-pink silk clutch with golden clasp.",
            "price": "1999",
            "discount_percent": "10",
            "sizes": "One Size",
            "colors": "Blush Pink:#F4A8B8",
            "stock_quantity": "20",
            "images": (_create_sample_png_bytes(), "clutch.png"),
        },
        content_type="multipart/form-data",
    )
    assert add_res.status_code == 201
    new_prod = add_res.get_json()["product"]
    new_pid = new_prod["id"]
    new_vid = new_prod["variants"][0]["id"]
    assert new_prod["primary_image"].startswith("/static/uploads/products/")

    # Newly added product appears in Accessories catalog API
    acc_list = client.get("/api/products/category/accessories").get_json()["products"]
    assert any(p["id"] == new_pid for p in acc_list)

    # Update inventory stock
    inv_res = client.put(f"/api/admin/inventory/{new_vid}", json={"stock_quantity": 45})
    assert inv_res.status_code == 200
    assert inv_res.get_json()["stock_quantity"] == 45

    # Reject non-image upload
    bad_img = client.post(
        f"/api/admin/products/{new_pid}/images",
        data={"images": (io.BytesIO(b"not an image"), "malware.exe")},
        content_type="multipart/form-data",
    )
    assert bad_img.status_code == 400

    # Update & delete product
    upd_res = client.put(f"/api/admin/products/{new_pid}", json={"price": 1799})
    assert upd_res.status_code == 200
    assert upd_res.get_json()["product"]["price"] == 1799.0

    del_res = client.delete(f"/api/admin/products/{new_pid}")
    assert del_res.status_code == 200

    # Admin logout
    assert client.post("/api/admin/logout").status_code == 200
    assert client.get("/api/admin/dashboard").status_code == 401
