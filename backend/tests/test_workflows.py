"""Integration tests for a migrated, seeded PostgreSQL test database."""
from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe
from threading import Barrier
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.security import passwords
from app.db.models import User
from app.db.session import engine
from app.main import app

prefix = "/api/v1"
address = {
    "recipient": "Sample Shopper", "line1": "100 Sample Way", "line2": "",
    "city": "Portland", "region": "OR", "postal_code": "97201", "country": "US",
}


def call(client, method, path, status=200, **kwargs):
    response = client.request(method, prefix + path, **kwargs)
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def session(client, method, payload, status):
    result = call(client, "POST", "/auth/" + method, status, json=payload)
    client.headers["Authorization"] = "Bearer " + result["access_token"]
    return result["user"]


def customer(client):
    return session(client, "register", {
        "email": f"test-{uuid4().hex}@example.com", "name": "Sample Shopper", "password": token_urlsafe(24),
    }, 201)


@pytest.fixture
def admin():
    email, password = f"admin-{uuid4().hex}@example.com", token_urlsafe(24)
    with Session(engine()) as db:
        db.add(User(email=email, name="Admin Test", role="admin", password_hash=passwords.hash(password)))
        db.commit()
    with TestClient(app) as client:
        session(client, "login", {"email": email, "password": password}, 200)
        yield client


@pytest.fixture
def shopper():
    with TestClient(app) as client:
        customer(client)
        yield client


def make_product(admin, stock=5, price=6500):
    category = call(admin, "GET", "/admin/categories")[0]
    code = uuid4().hex
    item = call(admin, "POST", "/admin/products", 201, json={
        "category_id": category["id"], "name": "Test Field Gear", "slug": "test-" + code,
        "description": "Test field gear description.", "images": [{"path": "/images/clothing-0.jpg"}],
        "variants": [{"sku": code, "label": "One size", "price": price, "stock": stock}],
    })
    return item, item["variants"][0]["id"]


def bag(client, variant, qty=1):
    return call(client, "POST", "/cart/items", json={"variant_id": variant, "quantity": qty})


def buy(client, coupon=None, key=None, status=201, **payload):
    return call(client, "POST", "/orders", status, headers={"Idempotency-Key": key or str(uuid4())},
                json={"shipping_address": address, "coupon": coupon, **payload})


def test_seeded_catalogue_search_filter_and_roles(shopper, admin):
    assert call(shopper, "GET", "/products")['total'] == 100
    data = call(shopper, "GET", "/products", params={"category": "footwear", "limit": 6})
    assert data["total"] == 25 and len(data["items"]) == 6
    assert all(row["category"]["slug"] == "footwear" for row in data["items"])
    second = call(shopper, "GET", "/products?category=footwear&limit=6&page=2")
    assert {row["id"] for row in data["items"]}.isdisjoint(row["id"] for row in second["items"])
    assert call(shopper, "GET", "/products?search=Ridgeline&max_price=2000")["total"] == 0
    products = call(shopper, "GET", "/products?category=watches&sort=price_asc&min_price=10000")["items"]
    assert products and [p["price"] for p in products] == sorted(p["price"] for p in products)
    assert {c["slug"] for c in call(shopper, "GET", "/categories")} == {"clothing", "footwear", "watches", "bags-backpacks"}
    call(shopper, "GET", "/admin/dashboard", 403)
    call(admin, "GET", "/cart", 403)
    with TestClient(app) as guest:
        call(guest, "GET", "/cart", 401)
        call(guest, "POST", "/auth/refresh", 403, headers={"Origin": "https://example.com"})


def test_auth_refresh_signout_profile_and_address_isolation(shopper):
    call(shopper, "PATCH", "/users/me", json={"name": "New name"})
    assert call(shopper, "GET", "/users/me")["name"] == "New name"
    created = call(shopper, "POST", "/users/me/addresses", 201, json=address)
    own = f"/users/me/addresses/{created['id']}"
    with TestClient(app) as other:
        customer(other)
        call(other, "PATCH", own, 404, json=address)
        call(other, "DELETE", own, 404)
    assert call(shopper, "PATCH", own, json={**address, "city": "Seattle"})["city"] == "Seattle"
    call(shopper, "DELETE", own, 204)
    previous_cookie = shopper.cookies.get("retail_refresh")
    fresh = call(shopper, "POST", "/auth/refresh")
    assert fresh["access_token"] and shopper.cookies.get("retail_refresh") != previous_cookie
    call(shopper, "POST", "/auth/logout", 204)
    call(shopper, "GET", "/users/me", 401)


def test_category_updates_are_visible_to_shoppers(admin):
    category = call(admin, "GET", "/admin/categories")[0]
    path = f"/admin/categories/{category['id']}"
    original = {key: category[key] for key in ("description", "image", "position")}
    call(admin, "GET", "/categories")
    try:
        changed = {**original, "description": "Updated for the category cache check."}
        call(admin, "PATCH", path, json=changed)
        updated = next(row for row in call(admin, "GET", "/categories") if row["id"] == category["id"])
        assert updated["description"] == changed["description"]
    finally:
        call(admin, "PATCH", path, json=original)


def test_disabling_customer_revokes_existing_session(shopper, admin):
    user = call(shopper, "GET", "/users/me")
    path = f"/admin/customers/{user['id']}"
    call(admin, "PATCH", path, json={"active": False})
    call(shopper, "GET", "/users/me", 401)
    call(admin, "PATCH", path, json={"active": True})
    call(shopper, "GET", "/users/me", 401)
    call(shopper, "POST", "/auth/refresh", 401)


def test_product_inventory_wishlist_reviews_and_checkout(shopper, admin):
    item, variant = make_product(admin, stock=8)
    try:
        product_route = f"/products/{item['slug']}"
        admin_route = f"/admin/products/{item['id']}"
        request = {key: item[key] for key in ["name", "slug", "description", "active", "featured", "images"]}
        request["category_id"] = item["category"]["id"]
        updated = call(admin, "PATCH", admin_route, json={**request, "name": "Updated Field Gear"})
        assert updated["name"] == "Updated Field Gear"
        current = call(admin, "GET", f"/admin/inventory/{variant}")
        assert current["stock"] == 8
        adjusted = call(admin, "POST", f"/admin/inventory/{variant}/adjustments", json={"delta": 1, "reason": "Cycle count"})
        assert adjusted["stock"] == 9
        call(shopper, "PUT", f"/wishlist/items/{item['id']}", 204)
        assert call(shopper, "GET", "/wishlist")[0]["id"] == item["id"]
        call(shopper, "DELETE", f"/wishlist/items/{item['id']}", 204)
        assert call(shopper, "GET", "/wishlist") == []
        review = call(shopper, "POST", product_route + "/reviews", 201, json={"rating": 4, "body": "A useful review."})
        assert call(shopper, "GET", product_route + "/reviews")["total"] == 0
        call(admin, "PATCH", f"/admin/reviews/{review['id']}/moderation", json={"status": "published"})
        assert call(shopper, "GET", product_route)["rating"] == 4

        cart = call(shopper, "POST", "/cart/merge", json={"items": [{"variant_id": variant, "quantity": 2}]})
        line = cart["items"][0]["id"]
        assert cart["total"] == 13000
        cart = call(shopper, "PATCH", f"/cart/items/{line}", json={"quantity": 1})
        assert cart["total"] == 6500
        code = "T-" + uuid4().hex
        coupon = call(admin, "POST", "/admin/coupons", 201,
                      json={"code": code, "kind": "percent", "amount": 10, "per_customer": 1, "minimum": 3000})
        assert call(shopper, "POST", "/coupons/validate", json={"code": code})["discount"] == 650
        quote = call(shopper, "POST", "/orders/preview", json={"shipping_address": address, "coupon": code})
        assert quote["total"] == 6650 and quote["shipping"] == 800
        key = str(uuid4())
        order = buy(shopper, code, key, quoted_total=quote["total"])
        assert order["total"] == quote["total"] and order["items"][0]["quantity"] == 1
        assert order["payments"][0]["status"] == "pending"
        assert buy(shopper, code, key, status=200, quoted_total=quote["total"])["id"] == order["id"]
        assert call(shopper, "GET", "/cart")["items"] == []
        order_route = f"/orders/{order['id']}"
        assert call(shopper, "GET", order_route)["shipping_address"] == address
        with TestClient(app) as other:
            customer(other)
            call(other, "GET", order_route, 404)
        assert call(admin, "GET", f"/admin/inventory/{variant}")["stock"] == 8
        bag(shopper, variant)
        call(shopper, "POST", "/coupons/validate", 422, json={"code": code})
        for status in ("processing", "shipped", "delivered"):
            returned = call(admin, "PATCH", "/admin" + order_route + "/status", json={"status": status})
            assert returned["history"][-1]["status"] == status
        call(admin, "PATCH", "/admin" + order_route + "/payment-status", json={"status": "paid"})
        report = call(admin, "GET", "/admin/sales")
        assert report["collected_total"] >= 6650
        assert report["order_total"] >= 6650
        call(admin, "DELETE", f"/admin/coupons/{coupon['id']}", 204)
        call(shopper, "POST", "/coupons/validate", 422, json={"code": code})
    finally:
        call(admin, "DELETE", f"/admin/products/{item['id']}", 204)
    call(shopper, "GET", product_route, 404)


def test_last_unit_and_cancellation(shopper, admin):
    item, variant = make_product(admin, stock=1)
    try:
        with TestClient(app) as other:
            customer(other)
            bag(shopper, variant)
            bag(other, variant)
            gate = Barrier(2)

            def place(client):
                gate.wait(timeout=10)
                return client.post(prefix + "/orders", json={"shipping_address": address},
                                   headers={"Idempotency-Key": str(uuid4())})

            with ThreadPoolExecutor(max_workers=2) as pool:
                first, second = list(pool.map(place, [shopper, other]))
            assert sorted([first.status_code, second.status_code]) == [201, 409], [first.text, second.text]
        order = next(response.json() for response in (first, second) if response.status_code == 201)
        status_path = f"/admin/orders/{order['id']}/status"
        for _ in range(2):
            result = call(admin, "PATCH", status_path, json={"status": "cancelled"})
            assert result["payments"][0]["status"] == "voided"
        assert call(admin, "GET", f"/admin/inventory/{variant}")["stock"] == 1
        movements = call(admin, "GET", f"/admin/inventory/{variant}/movements")["items"]
        assert [row["delta"] for row in movements] == [1, -1, 1]
    finally:
        call(admin, "DELETE", f"/admin/products/{item['id']}", 204)


def test_concurrent_coupon_limit_and_changed_quote(shopper, admin):
    item, variant = make_product(admin, stock=5)
    code = "L-" + uuid4().hex
    call(admin, "POST", "/admin/coupons", 201, json={"code": code, "kind": "fixed", "amount": 500, "max_uses": 1})
    try:
        bag(shopper, variant)
        buy(shopper, code, status=409, quoted_total=100)
        assert call(shopper, "GET", "/cart")["items"]
        with TestClient(app) as other:
            customer(other)
            bag(other, variant)
            gate = Barrier(2)

            def place(client):
                gate.wait(timeout=10)
                return client.post(prefix + "/orders", json={"shipping_address": address, "coupon": code},
                                   headers={"Idempotency-Key": str(uuid4())})

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(place, [shopper, other]))
            assert sorted(row.status_code for row in results) == [201, 422], [row.text for row in results]
        assert call(admin, "GET", f"/admin/inventory/{variant}")["stock"] == 4
    finally:
        call(admin, "DELETE", f"/admin/products/{item['id']}", 204)
