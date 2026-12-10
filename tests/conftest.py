"""Pytest fixtures for StyleKart supporting both live MySQL test DB and in-memory DB simulation."""

from datetime import datetime, timezone
import os
import re
import pytest
from werkzeug.security import generate_password_hash

from app import create_app
from config import TestingConfig


class FakeMySQLCursor:
    """Simulated DictCursor executing against an in-memory StyleKart store."""

    def __init__(self, store):
        self.store = store
        self._results = []
        self.lastrowid = 0
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=()):
        norm = " ".join(sql.split())
        lower = norm.lower()
        self._results = []
        self.rowcount = 0

        # ---- USERS ----
        if "select id from users where email = %s" in lower:
            email = params[0]
            self._results = [{"id": u["id"]} for u in self.store["users"] if u["email"] == email]
        elif "select id, full_name, email, phone, password_hash, is_active from users where email = %s" in lower:
            email = params[0]
            self._results = [dict(u) for u in self.store["users"] if u["email"] == email]
        elif "select id, full_name, email, phone, created_at from users where id = %s" in lower:
            uid = params[0]
            self._results = [
                {
                    "id": u["id"],
                    "full_name": u["full_name"],
                    "email": u["email"],
                    "phone": u["phone"],
                    "created_at": u["created_at"],
                }
                for u in self.store["users"]
                if u["id"] == uid
            ]
        elif "select full_name, phone from users where id = %s" in lower:
            uid = params[0]
            self._results = [
                {"full_name": u["full_name"], "phone": u["phone"]}
                for u in self.store["users"]
                if u["id"] == uid
            ]
        elif lower.startswith("insert into users"):
            uid = self.store["seq"]["users"]
            self.store["seq"]["users"] += 1
            self.store["users"].append(
                {
                    "id": uid,
                    "full_name": params[0],
                    "email": params[1],
                    "phone": params[2],
                    "password_hash": params[3],
                    "is_active": 1,
                    "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            self.lastrowid = uid
            self.rowcount = 1
        elif lower.startswith("update users set full_name = %s, phone = %s where id = %s"):
            for u in self.store["users"]:
                if u["id"] == params[2]:
                    u["full_name"] = params[0]
                    u["phone"] = params[1]
                    self.rowcount = 1

        # ---- ADMINS ----
        elif "from admins where lower(email) = %s or lower(username) = %s" in lower:
            ident = params[0]
            self._results = [
                dict(a)
                for a in self.store["admins"]
                if a["email"].lower() == ident or a["username"].lower() == ident
            ]
        elif lower.startswith("update admins set last_login_at"):
            for a in self.store["admins"]:
                if a["id"] == params[0]:
                    a["last_login_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
                    self.rowcount = 1

        # ---- CATEGORIES ----
        elif "from categories c where c.parent_id is not null" in lower:
            cats = [c for c in self.store["categories"] if c["parent_id"] is not None]
            if params:
                cats = [c for c in cats if c["section"] == params[0]]
            self._results = [{"id": c["id"], "name": c["name"], "slug": c["slug"]} for c in cats]
        elif "select id, section from categories where id = %s and section = %s" in lower:
            self._results = [
                {"id": c["id"], "section": c["section"]}
                for c in self.store["categories"]
                if c["id"] == params[0] and c["section"] == params[1]
            ]
        elif "select id from categories where section = %s" in lower:
            self._results = [
                {"id": c["id"]} for c in self.store["categories"] if c["section"] == params[0]
            ][:1]
        elif "select id, parent_id, section, name, slug from categories" in lower:
            self._results = [dict(c) for c in self.store["categories"]]

        # ---- PRODUCTS & ENRICHMENT ----
        elif "from products p join categories c on c.id = p.category_id" in lower:
            cat_map = {c["id"]: c for c in self.store["categories"]}
            rows = []
            for p in self.store["products"]:
                cat = cat_map.get(p["category_id"], {"name": "General", "slug": "general"})
                row = dict(p)
                row["category_name"] = cat["name"]
                row["category_slug"] = cat["slug"]
                rows.append(row)

            # Apply parameter filters dynamically in order
            p_idx = 0
            if "p.id = %s and p.is_active = 1" in lower:
                pid = params[0]
                rows = [r for r in rows if r["id"] == pid and r["is_active"] == 1]
            elif "where p.id = %s" in lower:
                pid = params[0]
                rows = [r for r in rows if r["id"] == pid]
            elif "where p.is_active = 1" in lower:
                rows = [r for r in rows if r["is_active"] == 1]
                if "p.section = %s" in lower:
                    sec = params[p_idx]
                    p_idx += 1
                    rows = [r for r in rows if r["section"] == sec]
                if "(c.slug = %s or c.name = %s)" in lower:
                    cslug = params[p_idx]
                    p_idx += 2
                    rows = [r for r in rows if r["category_slug"] == cslug or r["category_name"] == cslug]
                if "(p.name like %s" in lower:
                    term = params[p_idx].strip("%").lower()
                    p_idx += 4
                    rows = [
                        r
                        for r in rows
                        if term in r["name"].lower()
                        or term in r["description"].lower()
                        or term in r["brand"].lower()
                        or term in r["category_name"].lower()
                    ]
                if ">= %s" in lower:
                    min_p = float(params[p_idx])
                    p_idx += 1
                    rows = [r for r in rows if r["price"] * (1 - r["discount_percent"] / 100.0) >= min_p]
                if "<= %s" in lower:
                    max_p = float(params[p_idx])
                    p_idx += 1
                    rows = [r for r in rows if r["price"] * (1 - r["discount_percent"] / 100.0) <= max_p]
                if "pv.size = %s" in lower:
                    sz = params[p_idx]
                    p_idx += 1
                    pids = {v["product_id"] for v in self.store["variants"] if v["size"] == sz}
                    rows = [r for r in rows if r["id"] in pids]
                if "pv.color = %s" in lower:
                    col = params[p_idx]
                    p_idx += 1
                    pids = {v["product_id"] for v in self.store["variants"] if v["color"] == col}
                    rows = [r for r in rows if r["id"] in pids]
                if "p.is_featured = %s" in lower:
                    flag = params[p_idx]
                    p_idx += 1
                    rows = [r for r in rows if r["is_featured"] == flag]
                if "p.is_new_arrival = %s" in lower:
                    flag = params[p_idx]
                    p_idx += 1
                    rows = [r for r in rows if r["is_new_arrival"] == flag]
                if "p.is_best_seller = %s" in lower:
                    flag = params[p_idx]
                    p_idx += 1
                    rows = [r for r in rows if r["is_best_seller"] == flag]

            if "order by (p.price * (1 - p.discount_percent / 100.0)) asc" in lower:
                rows.sort(key=lambda r: r["price"] * (1 - r["discount_percent"] / 100.0))
            elif "order by (p.price * (1 - p.discount_percent / 100.0)) desc" in lower:
                rows.sort(key=lambda r: r["price"] * (1 - r["discount_percent"] / 100.0), reverse=True)
            else:
                rows.sort(key=lambda r: r["id"], reverse=True)
            self._results = rows

        elif "from product_images where product_id in" in lower:
            pids = set(params)
            self._results = [dict(im) for im in self.store["product_images"] if im["product_id"] in pids]
        elif "from product_variants pv left join inventory i on i.variant_id = pv.id where pv.product_id in" in lower:
            pids = set(params)
            inv_map = {iv["variant_id"]: iv for iv in self.store["inventory"]}
            res = []
            for v in self.store["variants"]:
                if v["product_id"] in pids:
                    row = dict(v)
                    iv = inv_map.get(v["id"], {})
                    row["stock_quantity"] = iv.get("stock_quantity", 0)
                    row["low_stock_threshold"] = iv.get("low_stock_threshold", 5)
                    res.append(row)
            self._results = res
        elif "select distinct pv.size from product_variants" in lower:
            active_pids = {
                p["id"]
                for p in self.store["products"]
                if p["is_active"] == 1 and (not params or p["section"] == params[0])
            }
            sizes = sorted({v["size"] for v in self.store["variants"] if v["product_id"] in active_pids})
            self._results = [{"size": s} for s in sizes]
        elif "select distinct pv.color, pv.color_hex from product_variants" in lower:
            active_pids = {
                p["id"]
                for p in self.store["products"]
                if p["is_active"] == 1 and (not params or p["section"] == params[0])
            }
            seen = {}
            for v in self.store["variants"]:
                if v["product_id"] in active_pids and v["color"] not in seen:
                    seen[v["color"]] = v["color_hex"]
            self._results = [{"color": k, "color_hex": val} for k, val in sorted(seen.items())]
        elif "select id, name, is_active from products where id = %s and is_active = 1" in lower:
            self._results = [
                {"id": p["id"], "name": p["name"], "is_active": p["is_active"]}
                for p in self.store["products"]
                if p["id"] == params[0] and p["is_active"] == 1
            ]
        elif "select id, name from products where id = %s and is_active = 1" in lower:
            self._results = [
                {"id": p["id"], "name": p["name"]}
                for p in self.store["products"]
                if p["id"] == params[0] and p["is_active"] == 1
            ]
        elif "select id, name from products where id = %s" in lower:
            self._results = [
                {"id": p["id"], "name": p["name"]}
                for p in self.store["products"]
                if p["id"] == params[0]
            ]
        elif "select * from products where id = %s" in lower:
            self._results = [dict(p) for p in self.store["products"] if p["id"] == params[0]]
        elif "select id from products where id = %s" in lower:
            self._results = [{"id": p["id"]} for p in self.store["products"] if p["id"] == params[0]]
        elif "select count(*) as cnt from products where is_active = 1" in lower:
            self._results = [{"cnt": sum(1 for p in self.store["products"] if p["is_active"] == 1)}]
        elif "select count(*) as cnt from users where is_active = 1" in lower:
            self._results = [{"cnt": sum(1 for u in self.store["users"] if u["is_active"] == 1)}]
        elif lower.startswith("insert into products"):
            pid = self.store["seq"]["products"]
            self.store["seq"]["products"] += 1
            self.store["products"].append(
                {
                    "id": pid,
                    "category_id": params[0],
                    "section": params[1],
                    "name": params[2],
                    "slug": params[3],
                    "brand": params[4],
                    "description": params[5],
                    "price": float(params[6]),
                    "discount_percent": float(params[7]),
                    "is_featured": params[8],
                    "is_new_arrival": params[9],
                    "is_best_seller": params[10],
                    "is_active": 1,
                    "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            self.lastrowid = pid
            self.rowcount = 1
        elif lower.startswith("update products set category_id = %s"):
            pid = params[10]
            for p in self.store["products"]:
                if p["id"] == pid:
                    p.update(
                        {
                            "category_id": params[0],
                            "section": params[1],
                            "name": params[2],
                            "brand": params[3],
                            "description": params[4],
                            "price": float(params[5]),
                            "discount_percent": float(params[6]),
                            "is_featured": params[7],
                            "is_new_arrival": params[8],
                            "is_best_seller": params[9],
                        }
                    )
                    self.rowcount = 1
        elif lower.startswith("update products set is_active = 0 where id = %s"):
            for p in self.store["products"]:
                if p["id"] == params[0]:
                    p["is_active"] = 0
                    self.rowcount = 1
        elif lower.startswith("delete from products where id = %s"):
            before = len(self.store["products"])
            self.store["products"] = [p for p in self.store["products"] if p["id"] != params[0]]
            self.store["variants"] = [v for v in self.store["variants"] if v["product_id"] != params[0]]
            self.store["inventory"] = [iv for iv in self.store["inventory"] if iv["product_id"] != params[0]]
            self.store["product_images"] = [im for im in self.store["product_images"] if im["product_id"] != params[0]]
            self.rowcount = before - len(self.store["products"])
        elif lower.startswith("insert into product_images"):
            imid = self.store["seq"]["images"]
            self.store["seq"]["images"] += 1
            self.store["product_images"].append(
                {
                    "id": imid,
                    "product_id": params[0],
                    "image_url": params[1],
                    "alt_text": params[2],
                    "is_primary": params[3],
                    "display_order": params[4],
                }
            )
            self.lastrowid = imid
            self.rowcount = 1
        elif lower.startswith("insert into product_variants"):
            vid = self.store["seq"]["variants"]
            self.store["seq"]["variants"] += 1
            self.store["variants"].append(
                {
                    "id": vid,
                    "product_id": params[0],
                    "size": params[1],
                    "color": params[2],
                    "color_hex": params[3],
                    "sku": params[4],
                }
            )
            self.lastrowid = vid
            self.rowcount = 1
        elif lower.startswith("insert into inventory"):
            ivid = self.store["seq"]["inventory"]
            self.store["seq"]["inventory"] += 1
            self.store["inventory"].append(
                {
                    "id": ivid,
                    "product_id": params[0],
                    "variant_id": params[1],
                    "stock_quantity": int(params[2]),
                    "low_stock_threshold": 5,
                }
            )
            self.lastrowid = ivid
            self.rowcount = 1

        # ---- VARIANTS & INVENTORY ----
        elif "from product_variants pv left join inventory i on i.variant_id = pv.id where pv.id = %s and pv.product_id = %s" in lower:
            vid, pid = params
            inv_map = {iv["variant_id"]: iv["stock_quantity"] for iv in self.store["inventory"]}
            self._results = [
                {
                    "id": v["id"],
                    "product_id": v["product_id"],
                    "size": v["size"],
                    "color": v["color"],
                    "stock_quantity": inv_map.get(v["id"], 0),
                }
                for v in self.store["variants"]
                if v["id"] == vid and v["product_id"] == pid
            ]
        elif "from product_variants pv left join inventory i on i.variant_id = pv.id where pv.product_id = %s and pv.size = %s and pv.color = %s" in lower:
            pid, sz, col = params
            inv_map = {iv["variant_id"]: iv["stock_quantity"] for iv in self.store["inventory"]}
            self._results = [
                {
                    "id": v["id"],
                    "product_id": v["product_id"],
                    "size": v["size"],
                    "color": v["color"],
                    "stock_quantity": inv_map.get(v["id"], 0),
                }
                for v in self.store["variants"]
                if v["product_id"] == pid and v["size"] == sz and v["color"] == col
            ]
        elif "from product_variants pv left join inventory i on i.variant_id = pv.id where pv.product_id = %s" in lower:
            pid = params[0]
            inv_map = {iv["variant_id"]: iv["stock_quantity"] for iv in self.store["inventory"]}
            self._results = [
                {
                    "id": v["id"],
                    "product_id": v["product_id"],
                    "size": v["size"],
                    "color": v["color"],
                    "stock_quantity": inv_map.get(v["id"], 0),
                }
                for v in self.store["variants"]
                if v["product_id"] == pid
            ][:1]
        elif lower.startswith("update inventory set stock_quantity = stock_quantity - %s"):
            qty, vid, min_qty = params
            for iv in self.store["inventory"]:
                if iv["variant_id"] == vid and iv["stock_quantity"] >= min_qty:
                    iv["stock_quantity"] -= qty
                    self.rowcount = 1
        elif lower.startswith("update inventory set stock_quantity = %s where variant_id = %s"):
            new_qty, vid = params
            for iv in self.store["inventory"]:
                if iv["variant_id"] == vid:
                    iv["stock_quantity"] = new_qty
                    self.rowcount = 1

        # ---- CART ----
        elif "select coalesce(sum(quantity), 0) as total_qty from cart_items where user_id = %s" in lower:
            uid = params[0]
            self._results = [{"total_qty": sum(c["quantity"] for c in self.store["cart_items"] if c["user_id"] == uid)}]
        elif "from cart_items ci join products p on p.id = ci.product_id" in lower:
            uid = params[-1]
            prod_map = {p["id"]: p for p in self.store["products"]}
            var_map = {v["id"]: v for v in self.store["variants"]}
            inv_map = {iv["variant_id"]: iv["stock_quantity"] for iv in self.store["inventory"]}
            img_map = {}
            for im in self.store["product_images"]:
                if im["product_id"] not in img_map or im["is_primary"]:
                    img_map[im["product_id"]] = im["image_url"]
            res = []
            for ci in self.store["cart_items"]:
                if ci["user_id"] != uid:
                    continue
                p = prod_map.get(ci["product_id"])
                v = var_map.get(ci["variant_id"])
                if not p or not v:
                    continue
                if "p.is_active = 1" in lower and p["is_active"] != 1:
                    continue
                res.append(
                    {
                        "cart_item_id": ci["id"],
                        "quantity": ci["quantity"],
                        "product_id": p["id"],
                        "variant_id": v["id"],
                        "product_name": p["name"],
                        "slug": p["slug"],
                        "brand": p["brand"],
                        "section": p["section"],
                        "price": p["price"],
                        "discount_percent": p["discount_percent"],
                        "is_active": p["is_active"],
                        "size": v["size"],
                        "color": v["color"],
                        "color_hex": v["color_hex"],
                        "sku": v["sku"],
                        "stock_quantity": inv_map.get(v["id"], 0),
                        "image_url": img_map.get(p["id"], "/static/images/banners/product-placeholder.png"),
                    }
                )
            self._results = res
        elif "select id, quantity from cart_items where user_id = %s and variant_id = %s" in lower:
            uid, vid = params
            self._results = [
                {"id": c["id"], "quantity": c["quantity"]}
                for c in self.store["cart_items"]
                if c["user_id"] == uid and c["variant_id"] == vid
            ]
        elif "from cart_items ci left join inventory i on i.variant_id = ci.variant_id where ci.id = %s and ci.user_id = %s" in lower:
            cid, uid = params
            inv_map = {iv["variant_id"]: iv["stock_quantity"] for iv in self.store["inventory"]}
            self._results = [
                {"id": c["id"], "quantity": c["quantity"], "stock_quantity": inv_map.get(c["variant_id"], 0)}
                for c in self.store["cart_items"]
                if c["id"] == cid and c["user_id"] == uid
            ]
        elif lower.startswith("insert into cart_items"):
            cid = self.store["seq"]["cart"]
            self.store["seq"]["cart"] += 1
            self.store["cart_items"].append(
                {"id": cid, "user_id": params[0], "product_id": params[1], "variant_id": params[2], "quantity": params[3]}
            )
            self.lastrowid = cid
            self.rowcount = 1
        elif lower.startswith("update cart_items set quantity = %s where id = %s and user_id = %s"):
            qty, cid, uid = params
            for c in self.store["cart_items"]:
                if c["id"] == cid and c["user_id"] == uid:
                    c["quantity"] = qty
                    self.rowcount = 1
        elif lower.startswith("delete from cart_items where id = %s and user_id = %s"):
            before = len(self.store["cart_items"])
            self.store["cart_items"] = [c for c in self.store["cart_items"] if not (c["id"] == params[0] and c["user_id"] == params[1])]
            self.rowcount = before - len(self.store["cart_items"])
        elif lower.startswith("delete from cart_items where user_id = %s"):
            before = len(self.store["cart_items"])
            self.store["cart_items"] = [c for c in self.store["cart_items"] if c["user_id"] != params[0]]
            self.rowcount = before - len(self.store["cart_items"])

        # ---- WISHLIST ----
        elif "select product_id from wishlist_items where user_id = %s" in lower:
            self._results = [{"product_id": w["product_id"]} for w in self.store["wishlist_items"] if w["user_id"] == params[0]]
        elif "from wishlist_items wi join products p on p.id = wi.product_id" in lower:
            uid = params[1]
            prod_map = {p["id"]: p for p in self.store["products"]}
            img_map = {}
            for im in self.store["product_images"]:
                if im["product_id"] not in img_map or im["is_primary"]:
                    img_map[im["product_id"]] = im["image_url"]
            res = []
            for w in self.store["wishlist_items"]:
                if w["user_id"] != uid:
                    continue
                p = prod_map.get(w["product_id"])
                if not p or p["is_active"] != 1:
                    continue
                total_stock = sum(iv["stock_quantity"] for iv in self.store["inventory"] if iv["product_id"] == p["id"])
                res.append(
                    {
                        "wishlist_item_id": w["id"],
                        "product_id": p["id"],
                        "created_at": w["created_at"],
                        "product_name": p["name"],
                        "brand": p["brand"],
                        "section": p["section"],
                        "price": p["price"],
                        "discount_percent": p["discount_percent"],
                        "total_stock": total_stock,
                        "image_url": img_map.get(p["id"], "/static/images/banners/product-placeholder.png"),
                    }
                )
            self._results = res
        elif "select id from wishlist_items where user_id = %s and product_id = %s" in lower:
            uid, pid = params
            self._results = [{"id": w["id"]} for w in self.store["wishlist_items"] if w["user_id"] == uid and w["product_id"] == pid]
        elif "select id, product_id from wishlist_items where id = %s and user_id = %s" in lower:
            wid, uid = params
            self._results = [{"id": w["id"], "product_id": w["product_id"]} for w in self.store["wishlist_items"] if w["id"] == wid and w["user_id"] == uid]
        elif lower.startswith("insert into wishlist_items"):
            wid = self.store["seq"]["wishlist"]
            self.store["seq"]["wishlist"] += 1
            self.store["wishlist_items"].append(
                {
                    "id": wid,
                    "user_id": params[0],
                    "product_id": params[1],
                    "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            self.lastrowid = wid
            self.rowcount = 1
        elif lower.startswith("delete from wishlist_items where id = %s and user_id = %s"):
            before = len(self.store["wishlist_items"])
            self.store["wishlist_items"] = [w for w in self.store["wishlist_items"] if not (w["id"] == params[0] and w["user_id"] == params[1])]
            self.rowcount = before - len(self.store["wishlist_items"])

        # ---- ADDRESSES & ORDERS ----
        elif "from addresses where user_id = %s" in lower:
            self._results = [dict(a) for a in self.store["addresses"] if a["user_id"] == params[0]]
        elif lower.startswith("insert into addresses"):
            aid = self.store["seq"]["addresses"]
            self.store["seq"]["addresses"] += 1
            self.store["addresses"].append(
                {
                    "id": aid,
                    "user_id": params[0],
                    "full_name": params[1],
                    "phone": params[2],
                    "address_line": params[3],
                    "city": params[4],
                    "state": params[5],
                    "pin_code": params[6],
                }
            )
            self.lastrowid = aid
            self.rowcount = 1
        elif "sum(case when status in ('pending'" in lower:
            orders = self.store["orders"]
            self._results = [
                {
                    "total_orders": len(orders),
                    "pending_orders": sum(1 for o in orders if o["status"] in ("Pending", "Confirmed", "Packed", "Shipped")),
                    "completed_orders": sum(1 for o in orders if o["status"] == "Delivered"),
                    "total_revenue": sum(o["total_amount"] for o in orders if o["status"] != "Cancelled"),
                }
            ]
        elif lower.startswith("insert into orders"):
            oid = self.store["seq"]["orders"]
            self.store["seq"]["orders"] += 1
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            self.store["orders"].append(
                {
                    "id": oid,
                    "order_number": params[0],
                    "user_id": params[1],
                    "address_id": params[2],
                    "customer_name": params[3],
                    "customer_phone": params[4],
                    "delivery_address": params[5],
                    "city": params[6],
                    "state": params[7],
                    "pin_code": params[8],
                    "payment_method": "Cash on Delivery",
                    "subtotal_amount": params[9],
                    "shipping_amount": params[10],
                    "total_amount": params[11],
                    "status": "Pending",
                    "notes": params[12],
                    "created_at": now,
                    "updated_at": now,
                }
            )
            self.lastrowid = oid
            self.rowcount = 1
        elif lower.startswith("insert into order_items"):
            oiid = self.store["seq"]["order_items"]
            self.store["seq"]["order_items"] += 1
            self.store["order_items"].append(
                {
                    "id": oiid,
                    "order_id": params[0],
                    "product_id": params[1],
                    "variant_id": params[2],
                    "product_name": params[3],
                    "size": params[4],
                    "color": params[5],
                    "unit_price": params[6],
                    "discount_percent": params[7],
                    "final_unit_price": params[8],
                    "quantity": params[9],
                    "line_total": params[10],
                    "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            self.lastrowid = oiid
            self.rowcount = 1
        elif "from orders o join order_items oi on oi.order_id = o.id where o.user_id = %s and oi.product_id = %s" in lower:
            uid, pid = params
            matching_oids = {oi["order_id"] for oi in self.store["order_items"] if oi["product_id"] == pid}
            self._results = [
                {"id": o["id"]}
                for o in self.store["orders"]
                if o["user_id"] == uid and o["id"] in matching_oids and o["status"] != "Cancelled"
            ]
        elif "select id from order_items where product_id = %s" in lower:
            self._results = [{"id": oi["id"]} for oi in self.store["order_items"] if oi["product_id"] == params[0]]
        elif "from orders where id = %s and user_id = %s" in lower:
            oid, uid = params
            self._results = [dict(o) for o in self.store["orders"] if o["id"] == oid and o["user_id"] == uid]
        elif "from orders where user_id = %s" in lower:
            uid = params[0]
            self._results = [dict(o) for o in reversed(self.store["orders"]) if o["user_id"] == uid]
        elif "from orders o left join users u on u.id = o.user_id" in lower:
            umap = {u["id"]: u["email"] for u in self.store["users"]}
            res = []
            for o in reversed(self.store["orders"]):
                od = dict(o)
                od["customer_email"] = umap.get(o["user_id"])
                res.append(od)
            self._results = res
        elif "from order_items oi where oi.order_id" in lower:
            oids = set(params[1:]) if "in (" in lower else {params[1]}
            img_map = {}
            for im in self.store["product_images"]:
                if im["product_id"] not in img_map or im["is_primary"]:
                    img_map[im["product_id"]] = im["image_url"]
            self._results = [
                {**dict(oi), "image_url": img_map.get(oi["product_id"], "/static/images/banners/product-placeholder.png")}
                for oi in self.store["order_items"]
                if oi["order_id"] in oids
            ]
        elif "select * from order_items where order_id in" in lower:
            oids = set(params)
            self._results = [dict(oi) for oi in self.store["order_items"] if oi["order_id"] in oids]
        elif lower.startswith("update orders set status = %s where id = %s"):
            status, oid = params
            for o in self.store["orders"]:
                if o["id"] == oid:
                    o["status"] = status
                    self.rowcount = 1

        # ---- REVIEWS ----
        elif "select product_id, round(avg(rating), 1) as avg_rating, count(*) as review_count from reviews" in lower:
            pids = set(params)
            res = []
            for pid in pids:
                revs = [r["rating"] for r in self.store["reviews"] if r["product_id"] == pid]
                if revs:
                    res.append({"product_id": pid, "avg_rating": round(sum(revs) / len(revs), 1), "review_count": len(revs)})
            self._results = res
        elif "select round(avg(rating), 1) as average_rating, count(*) as total_reviews from reviews where product_id = %s" in lower:
            revs = [r["rating"] for r in self.store["reviews"] if r["product_id"] == params[0]]
            self._results = [
                {"average_rating": round(sum(revs) / len(revs), 1) if revs else 0.0, "total_reviews": len(revs)}
            ]
        elif "from reviews r join users u on u.id = r.user_id where r.product_id = %s" in lower:
            umap = {u["id"]: u["full_name"] for u in self.store["users"]}
            self._results = [
                {**dict(r), "reviewer_name": umap.get(r["user_id"], "Customer")}
                for r in self.store["reviews"]
                if r["product_id"] == params[0]
            ]
        elif "select id from reviews where user_id = %s and product_id = %s" in lower or "select id from reviews where product_id = %s and user_id = %s" in lower:
            a, b = params
            self._results = [
                {"id": r["id"]}
                for r in self.store["reviews"]
                if (r["user_id"] == a and r["product_id"] == b) or (r["product_id"] == a and r["user_id"] == b)
            ]
        elif lower.startswith("insert into reviews"):
            rid = self.store["seq"]["reviews"]
            self.store["seq"]["reviews"] += 1
            self.store["reviews"].append(
                {
                    "id": rid,
                    "product_id": params[0],
                    "user_id": params[1],
                    "order_id": params[2],
                    "rating": params[3],
                    "title": params[4],
                    "comment": params[5],
                    "is_verified_purchase": 1,
                    "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
                }
            )
            self.lastrowid = rid
            self.rowcount = 1

    def fetchall(self):
        return list(self._results)

    def fetchone(self):
        return self._results[0] if self._results else None


class FakeMySQLConnection:
    """In-memory connection wrapper implementing commit/rollback/cursor/close."""

    def __init__(self, store):
        self.store = store

    def cursor(self):
        return FakeMySQLCursor(self.store)

    def commit(self):
        return None

    def rollback(self):
        return None

    def close(self):
        return None


def _build_seed_store():
    """Populate in-memory store with categories, products, images, variants, inventory, and test admin."""
    admin_hash = generate_password_hash("AdminPass!999", method="pbkdf2:sha256", salt_length=16)
    return {
        "seq": {
            "users": 1, "admins": 2, "products": 4, "images": 4, "variants": 4,
            "inventory": 4, "cart": 1, "wishlist": 1, "addresses": 1, "orders": 1,
            "order_items": 1, "reviews": 1,
        },
        "users": [],
        "admins": [
            {
                "id": 1,
                "full_name": "StyleKart Test Admin",
                "username": "test_admin",
                "email": "admin@stylekart.example",
                "password_hash": admin_hash,
                "role": "superadmin",
                "is_active": 1,
            }
        ],
        "categories": [
            {"id": 1, "parent_id": None, "section": "women", "name": "Women", "slug": "women"},
            {"id": 2, "parent_id": None, "section": "men", "name": "Men", "slug": "men"},
            {"id": 3, "parent_id": None, "section": "accessories", "name": "Accessories", "slug": "accessories"},
            {"id": 4, "parent_id": 1, "section": "women", "name": "Tops", "slug": "women-tops"},
            {"id": 9, "parent_id": 2, "section": "men", "name": "Shirts", "slug": "men-shirts"},
            {"id": 15, "parent_id": 3, "section": "accessories", "name": "Watches", "slug": "accessories-watches"},
        ],
        "products": [
            {
                "id": 1, "category_id": 4, "section": "women", "name": "Blush Satin Peplum Top",
                "slug": "blush-satin-peplum-top", "brand": "StyleKart Atelier",
                "description": "Luminous fluid-satin peplum blouse.", "price": 1499.0, "discount_percent": 15.0,
                "is_featured": 1, "is_new_arrival": 1, "is_best_seller": 0, "is_active": 1,
                "created_at": "2026-12-01 10:00:00",
            },
            {
                "id": 2, "category_id": 9, "section": "men", "name": "Tailored Oxford Cotton Slim Shirt",
                "slug": "tailored-oxford-cotton-slim-shirt", "brand": "Verve & Loom",
                "description": "Breathable combed Oxford cotton button-down shirt.", "price": 1799.0, "discount_percent": 15.0,
                "is_featured": 1, "is_new_arrival": 0, "is_best_seller": 1, "is_active": 1,
                "created_at": "2026-12-01 10:00:00",
            },
            {
                "id": 3, "category_id": 15, "section": "accessories", "name": "Rose Gold Mesh Chronograph Watch",
                "slug": "rose-gold-mesh-chronograph-watch", "brand": "Aurelia Time",
                "description": "Minimalist sunray-dial rose-gold watch.", "price": 3499.0, "discount_percent": 20.0,
                "is_featured": 1, "is_new_arrival": 1, "is_best_seller": 1, "is_active": 1,
                "created_at": "2026-12-01 10:00:00",
            },
        ],
        "product_images": [
            {"id": 1, "product_id": 1, "image_url": "/static/images/women/blush-satin-peplum-top.png", "alt_text": "Top", "is_primary": 1, "display_order": 1},
            {"id": 2, "product_id": 2, "image_url": "/static/images/men/oxford-cotton-slim-shirt.png", "alt_text": "Shirt", "is_primary": 1, "display_order": 1},
            {"id": 3, "product_id": 3, "image_url": "/static/images/accessories/rose-gold-mesh-watch.png", "alt_text": "Watch", "is_primary": 1, "display_order": 1},
        ],
        "variants": [
            {"id": 1, "product_id": 1, "size": "M", "color": "Blush Pink", "color_hex": "#F4A8B8", "sku": "SK-W1-M-BP"},
            {"id": 2, "product_id": 2, "size": "L", "color": "Sky Blue", "color_hex": "#8AB4D8", "sku": "SK-M9-L-SB"},
            {"id": 3, "product_id": 3, "size": "One Size", "color": "Rose Gold", "color_hex": "#E0A899", "sku": "SK-A17-OS-RG"},
        ],
        "inventory": [
            {"id": 1, "product_id": 1, "variant_id": 1, "stock_quantity": 12, "low_stock_threshold": 5},
            {"id": 2, "product_id": 2, "variant_id": 2, "stock_quantity": 15, "low_stock_threshold": 5},
            {"id": 3, "product_id": 3, "variant_id": 3, "stock_quantity": 10, "low_stock_threshold": 5},
        ],
        "cart_items": [],
        "wishlist_items": [],
        "addresses": [],
        "orders": [],
        "order_items": [],
        "reviews": [],
    }


@pytest.fixture
def app(tmp_path):
    """Create a Flask test app configured for isolated testing."""
    store = _build_seed_store()

    class IsolatedTestConfig(TestingConfig):
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        DB_CONNECTION_FACTORY = staticmethod(lambda _cfg: FakeMySQLConnection(store))

    if os.environ.get("TEST_USE_MYSQL") == "1":
        # Live MySQL integration mode uses real PyMySQL against TEST_MYSQL_DB
        class LiveMySQLTestConfig(TestingConfig):
            UPLOAD_FOLDER = str(tmp_path / "uploads")

        flask_app = create_app(LiveMySQLTestConfig)
    else:
        flask_app = create_app(IsolatedTestConfig)

    flask_app.test_store = store
    yield flask_app


@pytest.fixture
def client(app):
    return app.test_client()
