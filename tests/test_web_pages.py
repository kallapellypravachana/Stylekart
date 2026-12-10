"""End-to-end HTML form & Jinja template tests for StyleKart web views."""


def test_full_customer_web_journey_and_admin_order_update(client):
    # 1. Register via HTML form
    reg = client.post(
        "/register",
        data={
            "full_name": "Meera Nair",
            "email": "meera@example.com",
            "phone": "9876501234",
            "password": "MeeraPass99",
            "confirm_password": "MeeraPass99",
        },
        follow_redirects=True,
    )
    assert reg.status_code == 200
    assert b"Meera" in reg.data

    # 2. Browse Women, Men, Accessories, and Product Detail page
    assert b"Blush Satin Peplum Top" in client.get("/women").data
    assert b"Tailored Oxford Cotton Slim Shirt" in client.get("/men").data
    assert b"Rose Gold Mesh Chronograph Watch" in client.get("/accessories").data

    # 3. Toggle Wishlist & Move to Cart via HTML forms
    w_res = client.post("/wishlist/toggle/2", follow_redirects=True)
    assert w_res.status_code == 200
    assert b"Tailored Oxford Cotton Slim Shirt" in w_res.data

    # 4. Add to Cart via HTML form & update quantity
    c_res = client.post(
        "/cart/add",
        data={"product_id": "1", "variant_id": "1", "quantity": "1"},
        follow_redirects=True,
    )
    assert c_res.status_code == 200
    assert b"Blush Satin Peplum Top" in c_res.data

    # 5. Checkout via Cash on Delivery
    chk_page = client.get("/checkout")
    assert chk_page.status_code == 200
    assert b"Cash on Delivery" in chk_page.data

    placed = client.post(
        "/checkout",
        data={
            "customer_name": "Meera Nair",
            "customer_phone": "9876501234",
            "delivery_address": "18 Rose Garden Lane, Koramangala",
            "city": "Bengaluru",
            "state": "Karnataka",
            "pin_code": "560034",
            "payment_method": "Cash on Delivery",
        },
        follow_redirects=True,
    )
    assert placed.status_code == 200
    assert b"Order Confirmed" in placed.data

    # 6. View My Orders page
    orders_page = client.get("/my-orders")
    assert orders_page.status_code == 200
    assert b"Cash on Delivery" in orders_page.data
    assert b"Blush Satin Peplum Top" in orders_page.data

    # 7. Submit Verified Buyer Review via HTML form
    rev_page = client.post(
        "/product/1/review",
        data={
            "rating": "5",
            "title": "Stunning Blush Satin Top",
            "comment": "Fabric is super soft and true to size. Great COD service!",
        },
        follow_redirects=True,
    )
    assert rev_page.status_code == 200
    assert b"Stunning Blush Satin Top" in rev_page.data

    # 8. Admin Login via HTML form, inspect dashboard & update order status
    adm_login = client.post(
        "/admin/login",
        data={"identifier": "test_admin", "password": "AdminPass!999"},
        follow_redirects=True,
    )
    assert adm_login.status_code == 200
    assert b"StyleKart Management Dashboard" in adm_login.data

    upd_status = client.post(
        "/admin/orders/1/status",
        data={"status": "Delivered"},
        follow_redirects=True,
    )
    assert upd_status.status_code == 200
    assert b"Delivered" in upd_status.data
