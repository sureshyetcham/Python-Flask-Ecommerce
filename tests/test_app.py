"""End-to-end tests against a real MySQL database.  Run with:  python -m pytest -q

Tests use a SEPARATE database (default: <DB_NAME>_test, or TEST_DATABASE_URL) because every test
drops and recreates all tables. The database name must end in "_test" as a safety guard.
"""
import io
import os
import tempfile
from decimal import Decimal
from unittest import mock

import pytest
from sqlalchemy.engine import make_url

from config import Config, build_mysql_uri
from website import create_app
from website.extensions import db
from website.models import CartItem, Customer, Order, Product


TEST_DB_URI = os.getenv("TEST_DATABASE_URL") or build_mysql_uri(f"{os.getenv('DB_NAME', 'ecommerce_db')}_test")
if not (make_url(TEST_DB_URI).database or "").endswith("_test"):
    raise RuntimeError("Refusing to run tests: the test database name must end with '_test'.")


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = TEST_DB_URI
    WTF_CSRF_ENABLED = False
    SECRET_KEY = "test"
    RAZORPAY_KEY_ID = "rzp_test_dummy"
    RAZORPAY_KEY_SECRET = "dummy_secret"
    PAYMENT_MODE = "razorpay"          # pinned: tests must not depend on the developer's .env
    SHIPPING_FEE = Decimal("200")
    MEDIA_FOLDER = os.path.join(tempfile.gettempdir(), "shop_test_media")


@pytest.fixture()
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.drop_all()
        db.create_all()
        admin = Customer(email="admin@example.com", username="Admin User", is_admin=True)
        admin.password = "adminpass1"
        user = Customer(email="user@example.com", username="Normal User")
        user.password = "userpass12"
        other = Customer(email="other@example.com", username="Other")
        other.password = "otherpass1"
        db.session.add_all([admin, user, other])
        db.session.add_all([
            Product(product_name="Phone", current_price=Decimal("1500.50"), previous_price=Decimal("2000"),
                    in_stock=3, product_picture="a.jpg", flash_sale=True),
            Product(product_name="Watch", current_price=Decimal("999"), previous_price=Decimal("999"),
                    in_stock=0, product_picture="b.jpg"),
        ])
        db.session.commit()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, email, password):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)


def test_public_pages_render(client):
    for url in ["/", "/products", "/search?search=phone", "/login", "/sign-up"]:
        assert client.get(url).status_code == 200, url
    assert b"Phone" in client.get("/").data
    assert b"Phone" in client.get("/search?search=PHO").data
    assert client.get("/does-not-exist").status_code == 404


def test_protected_pages_redirect_to_login(client):
    for url in ["/cart", "/orders", "/profile", "/checkout", "/admin/"]:
        resp = client.get(url)
        assert resp.status_code == 302 and "/login" in resp.headers["Location"], url


def test_signup_login_logout(client, app):
    r = client.post("/sign-up", data={"username": "New Person", "email": "New@Example.com", "password": "longenough1",
                                       "confirm_password": "longenough1"}, follow_redirects=True)
    assert b"Account created" in r.data
    with app.app_context():
        assert Customer.query.filter_by(email="new@example.com").one().password_hash != "longenough1"
    assert b"Invalid email or password" in login(client, "new@example.com", "wrong").data
    assert b"Welcome back" in login(client, "new@example.com", "longenough1").data
    assert client.post("/logout", follow_redirects=True).status_code == 200
    assert client.get("/cart").status_code == 302


def test_signup_validation(client):
    r = client.post("/sign-up", data={"username": "X Y", "email": "user@example.com", "password": "longenough1",
                                       "confirm_password": "longenough1"})
    assert b"already exists" in r.data
    r = client.post("/sign-up", data={"username": "X Y", "email": "z@example.com", "password": "short",
                                       "confirm_password": "short"})
    assert b"at least 8" in r.data or b"Field must be between 8" in r.data


def test_open_redirect_is_blocked(client):
    r = client.post("/login?next=//evil.com", data={"email": "user@example.com", "password": "userpass12"})
    assert r.status_code == 302 and "evil.com" not in r.headers["Location"]


def test_cart_flow_and_stock_limit(client, app):
    login(client, "user@example.com", "userpass12")
    for _ in range(3):
        client.post("/cart/add/1")
    r = client.post("/cart/add/1", follow_redirects=True)           # 4th unit exceeds stock of 3
    assert b"only 3 unit" in r.data
    assert b"Out of stock" in client.get("/products").data
    client.post("/cart/add/2")                                       # out-of-stock product not added
    with app.app_context():
        items = CartItem.query.all()
        assert len(items) == 1 and items[0].quantity == 3
        item_id = items[0].id

    j = client.post(f"/cart/{item_id}/decrease").get_json()
    assert j["quantity"] == 2 and j["subtotal"] == "₹3,001" and j["total"] == "₹3,201"
    assert client.post(f"/cart/{item_id}/increase").get_json()["quantity"] == 3
    assert client.post(f"/cart/{item_id}/increase").status_code == 409
    j = client.post(f"/cart/{item_id}/remove").get_json()
    assert j["cart_count"] == 0 and j["total"] == "₹0"


def test_cart_ownership_enforced(client, app):
    login(client, "user@example.com", "userpass12")
    client.post("/cart/add/1")
    with app.app_context():
        item_id = CartItem.query.one().id
    client.post("/logout")
    login(client, "other@example.com", "otherpass1")
    for action in ("increase", "decrease", "remove"):
        assert client.post(f"/cart/{item_id}/{action}").status_code == 404
    with app.app_context():
        assert CartItem.query.one().quantity == 1


def test_mutating_cart_routes_reject_get(client):
    login(client, "user@example.com", "userpass12")
    assert client.get("/cart/add/1").status_code == 405
    assert client.get("/cart/1/remove").status_code == 405


def test_checkout_and_payment_verification(client, app):
    login(client, "user@example.com", "userpass12")
    client.post("/cart/add/1")
    client.post("/cart/add/1")

    fake_client = mock.Mock()
    fake_client.order.create.return_value = {"id": "order_123", "amount": 320100, "currency": "INR"}
    with mock.patch("website.views.get_client", return_value=fake_client):
        r = client.get("/checkout")
    assert r.status_code == 200 and b"order_123" in r.data
    assert fake_client.order.create.call_args[0][0]["amount"] == 320100   # 2 x 1500.50 + 200 shipping

    good = {"razorpay_payment_id": "pay_1", "razorpay_order_id": "order_123", "razorpay_signature": "sig"}
    # wrong order id -> rejected, nothing created
    client.post("/payment/verify", data={**good, "razorpay_order_id": "order_evil"})
    with app.app_context():
        assert Order.query.count() == 0

    import razorpay
    bad = mock.Mock()
    bad.utility.verify_payment_signature.side_effect = razorpay.errors.SignatureVerificationError("bad")
    with mock.patch("website.views.get_client", return_value=bad):
        client.post("/payment/verify", data=good)
    with app.app_context():
        assert Order.query.count() == 0 and CartItem.query.count() == 1

    ok = mock.Mock()
    with mock.patch("website.views.get_client", return_value=ok):
        r = client.post("/payment/verify", data=good, follow_redirects=True)
        assert b"Payment successful" in r.data
        client.post("/payment/verify", data=good)                      # replay must not duplicate
    with app.app_context():
        order = Order.query.one()
        assert order.price == Decimal("3001.00") and order.quantity == 2 and order.status == "Paid"
        assert db.session.get(Product, 1).in_stock == 1
        assert CartItem.query.count() == 0
    assert b"pay_1" in client.get("/orders").data


def test_checkout_blocked_when_empty(client):
    login(client, "user@example.com", "userpass12")
    r = client.get("/checkout", follow_redirects=True)
    assert b"cart is empty" in r.data


def test_admin_access_control(client):
    login(client, "user@example.com", "userpass12")
    for url in ["/admin/", "/admin/products", "/admin/products/new", "/admin/customers", "/admin/orders"]:
        assert client.get(url).status_code == 403, url
    assert client.post("/admin/products/1/delete").status_code == 403


def test_admin_product_crud_and_orders(client, app):
    login(client, "admin@example.com", "adminpass1")
    for url in ["/admin/", "/admin/products", "/admin/products/new", "/admin/products/1/edit",
                "/admin/customers", "/admin/orders"]:
        assert client.get(url).status_code == 200, url

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    r = client.post("/admin/products/new", data={
        "product_name": "Tablet", "current_price": "500", "previous_price": "", "in_stock": "7",
        "flash_sale": "y", "picture": (io.BytesIO(png), "tablet.png")},
        content_type="multipart/form-data", follow_redirects=True)
    assert b"was added" in r.data
    with app.app_context():
        tablet = Product.query.filter_by(product_name="Tablet").one()
        assert tablet.previous_price == Decimal("500.00") and tablet.flash_sale and tablet.product_picture.endswith("tablet.png")
        tid = tablet.id
        assert os.path.exists(os.path.join(app.config["MEDIA_FOLDER"], tablet.product_picture))

    # image is mandatory on create, optional on edit
    r = client.post("/admin/products/new", data={"product_name": "NoImg", "current_price": "1", "in_stock": "1"})
    assert b"choose a product image" in r.data
    r = client.post(f"/admin/products/{tid}/edit", data={"product_name": "Tablet Pro", "current_price": "650",
                    "previous_price": "800", "in_stock": "9"}, follow_redirects=True)
    assert b"was updated" in r.data
    with app.app_context():
        t = db.session.get(Product, tid)
        assert t.product_name == "Tablet Pro" and not t.flash_sale and t.product_picture.endswith("tablet.png")

    # products with order history cannot be deleted
    with app.app_context():
        db.session.add(Order(quantity=1, price=Decimal("650"), status="Paid", payment_id="p9", customer_link=2, product_link=tid))
        db.session.commit()
        oid = Order.query.one().id
    assert b"has past orders" in client.post(f"/admin/products/{tid}/delete", follow_redirects=True).data
    assert b"marked as Delivered" in client.post(f"/admin/orders/{oid}/status", data={"status": "Delivered"}, follow_redirects=True).data
    assert b"Unknown status" in client.post(f"/admin/orders/{oid}/status", data={"status": "Hacked"}, follow_redirects=True).data

    # a product without orders can be deleted
    assert b"was deleted" in client.post("/admin/products/2/delete", follow_redirects=True).data


def test_upload_rejects_non_images(client):
    login(client, "admin@example.com", "adminpass1")
    r = client.post("/admin/products/new", data={"product_name": "Bad", "current_price": "1", "in_stock": "1",
                    "picture": (io.BytesIO(b"<?php ?>"), "shell.php")}, content_type="multipart/form-data")
    assert b"Images only" in r.data


def test_password_change(client):
    login(client, "user@example.com", "userpass12")
    r = client.post("/change-password", data={"current_password": "nope", "new_password": "brandnew123",
                    "confirm_new_password": "brandnew123"})
    assert b"Current password is incorrect" in r.data
    r = client.post("/change-password", data={"current_password": "userpass12", "new_password": "brandnew123",
                    "confirm_new_password": "brandnew123"}, follow_redirects=True)
    assert b"Password updated" in r.data
    client.post("/logout")
    assert b"Welcome back" in login(client, "user@example.com", "brandnew123").data


def test_inr_formatting():
    from website.utils import inr
    assert inr(0) == "₹0" and inr(999) == "₹999" and inr(1234567.5) == "₹12,34,567.50" and inr(60000) == "₹60,000"


def test_product_detail_page(client):
    r = client.get("/product/1")
    assert r.status_code == 200 and b"Phone" in r.data and b"Save" in r.data
    assert client.get("/product/999").status_code == 404
    assert b"Out of stock" in client.get("/product/2").data


def test_shop_sorting(client):
    for sort in ("newest", "price_asc", "price_desc", "discount", "bogus"):
        assert client.get(f"/products?sort={sort}").status_code == 200, sort
    html = client.get("/products?sort=price_asc").get_data(as_text=True)
    assert html.index("Watch") < html.index("Phone")          # 999 before 1,500.50
    html = client.get("/products?sort=price_desc").get_data(as_text=True)
    assert html.index("Phone") < html.index("Watch")


def test_health_endpoint(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.get_json() == {"status": "ok", "database": "up"}


def test_order_tracker_steps(app):
    with app.app_context():
        line = Order(quantity=1, price=Decimal("1"), status="Out for delivery", payment_id="x",
                     customer_link=1, product_link=1)
        assert [s for _, s in line.tracker] == ["done", "done", "current", "todo"]
        line.status = "Canceled"
        assert line.tracker == []


def test_create_admin_cli(app):
    runner = app.test_cli_runner()
    res = runner.invoke(args=["create-admin", "boss@example.com", "--name", "The Boss",
                              "--password", "supersecret1"])
    assert res.exit_code == 0, res.output
    with app.app_context():
        boss = Customer.query.filter_by(email="boss@example.com").one()
        assert boss.is_admin and boss.verify_password("supersecret1")
    again = runner.invoke(args=["create-admin", "boss@example.com", "--name", "X", "--password", "supersecret1"])
    assert again.exit_code != 0 and "already exists" in again.output


class DemoConfig(TestConfig):
    PAYMENT_MODE = "demo"


@pytest.fixture()
def demo_client():
    app = create_app(DemoConfig)
    with app.app_context():
        db.drop_all(); db.create_all()
        db.session.add(Customer(email="d@example.com", username="Demo", password="password123"))
        db.session.add(Product(product_name="Gadget", current_price=Decimal("500"), previous_price=Decimal("600"),
                               in_stock=3, product_picture="x.jpg"))
        db.session.commit()
    c = app.test_client()
    c.post("/login", data={"email": "d@example.com", "password": "password123"})
    c.post("/cart/add/1")
    yield c
    with app.app_context():
        db.session.remove(); db.drop_all()


def test_demo_checkout_success(demo_client):
    page = demo_client.get("/checkout").get_data(as_text=True)
    assert "Demo payment mode" in page and "checkout.razorpay.com" not in page
    r = demo_client.post("/payment/demo", data={"outcome": "success"}, follow_redirects=True)
    assert b"Payment successful" in r.data and b"demo_" in r.data
    assert b"Your cart is empty" in demo_client.get("/checkout", follow_redirects=True).data


def test_demo_checkout_failure_keeps_cart(demo_client):
    r = demo_client.post("/payment/demo", data={"outcome": "failure"}, follow_redirects=True)
    assert b"Demo payment failed" in r.data
    assert b"Gadget" in demo_client.get("/checkout").data      # cart untouched


def test_demo_route_disabled_in_razorpay_mode(client):
    assert client.post("/payment/demo", data={"outcome": "success"}).status_code in (302, 404)


def test_demo_mode_refused_outside_debug():
    class Live(TestConfig):
        TESTING = False
        DEBUG = False
        PAYMENT_MODE = "demo"
        SECRET_KEY = "x" * 32
    with pytest.raises(RuntimeError, match="only allowed in development"):
        create_app(Live)


def test_public_demo_switch_allows_demo_mode_outside_debug():
    class PublicDemo(TestConfig):
        TESTING = False
        DEBUG = False
        PAYMENT_MODE = "demo"
        ALLOW_PUBLIC_DEMO = True
        SECRET_KEY = "x" * 32
    app = create_app(PublicDemo)
    assert b"Demo payment mode" in app.test_client().get("/").data


def test_db_ssl_option(monkeypatch):
    import config
    monkeypatch.setenv("DB_SSL", "1")
    opts = config.build_engine_options()
    assert opts["connect_args"]["ssl"]["ca"].endswith(".pem")
    monkeypatch.setenv("DB_SSL", "0")
    assert "connect_args" not in config.build_engine_options()


def test_seed_demo_cli(app):
    runner = app.test_cli_runner()
    with app.app_context():
        Product.query.delete(); db.session.commit()
    assert "Added 2 demo products" in runner.invoke(args=["seed-demo"]).output
    assert "already exist" in runner.invoke(args=["seed-demo"]).output
