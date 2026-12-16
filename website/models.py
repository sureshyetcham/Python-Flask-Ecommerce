import os
from datetime import datetime, timezone
from decimal import Decimal

from flask import url_for
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

ORDER_STATUSES = ["Pending", "Paid", "Accepted", "Out for delivery", "Delivered", "Canceled"]

# status -> (progress %, bootstrap colour)
STATUS_STYLE = {
    "Pending": (10, "secondary"),
    "Paid": (25, "primary"),
    "Accepted": (45, "info"),
    "Out for delivery": (75, "warning"),
    "Delivered": (100, "success"),
    "Canceled": (100, "danger"),
}


TRACKER_STEPS = ["Paid", "Accepted", "Out for delivery", "Delivered"]


def utcnow() -> datetime:
    """Naive UTC timestamp (MySQL DATETIME has no timezone)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Customer(db.Model, UserMixin):
    __tablename__ = "customers"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    username = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    date_joined = db.Column(db.DateTime, nullable=False, default=utcnow)

    cart_items = db.relationship("CartItem", backref="customer", lazy=True, cascade="all, delete-orphan")
    orders = db.relationship("Order", backref="customer", lazy=True)

    @property
    def password(self):
        raise AttributeError("Password is not a readable attribute")

    @password.setter
    def password(self, raw_password):
        self.password_hash = generate_password_hash(raw_password)

    def verify_password(self, raw_password) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def __repr__(self):
        return f"<Customer {self.id} {self.email}>"


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    product_name = db.Column(db.String(150), nullable=False)
    current_price = db.Column(db.Numeric(10, 2), nullable=False)
    previous_price = db.Column(db.Numeric(10, 2), nullable=False)
    in_stock = db.Column(db.Integer, nullable=False, default=0)
    product_picture = db.Column(db.String(255), nullable=False)
    flash_sale = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    date_added = db.Column(db.DateTime, nullable=False, default=utcnow)

    cart_items = db.relationship("CartItem", backref="product", lazy=True, cascade="all, delete-orphan")
    orders = db.relationship("Order", backref="product", lazy=True)

    @property
    def image_url(self) -> str:
        return url_for("views.media", filename=os.path.basename(self.product_picture))

    @property
    def discount_percent(self) -> int:
        if self.previous_price and self.previous_price > self.current_price:
            return int(((self.previous_price - self.current_price) / self.previous_price) * 100)
        return 0

    def __repr__(self):
        return f"<Product {self.id} {self.product_name}>"


class CartItem(db.Model):
    __tablename__ = "cart_items"
    __table_args__ = (db.UniqueConstraint("customer_link", "product_link", name="uq_cart_customer_product"),)

    id = db.Column(db.Integer, primary_key=True)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    customer_link = db.Column(db.Integer, db.ForeignKey("customers.id", ondelete="CASCADE"), nullable=False)
    product_link = db.Column(db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False)

    @property
    def line_total(self) -> Decimal:
        return self.product.current_price * self.quantity

    def __repr__(self):
        return f"<CartItem {self.id}>"


class Order(db.Model):
    """One row per purchased product line; lines of one checkout share a payment_id."""

    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    quantity = db.Column(db.Integer, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    status = db.Column(db.String(30), nullable=False, default="Paid")
    payment_id = db.Column(db.String(100), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    customer_link = db.Column(db.Integer, db.ForeignKey("customers.id"), nullable=False, index=True)
    product_link = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)

    @property
    def progress(self) -> int:
        return STATUS_STYLE.get(self.status, (10, "secondary"))[0]

    @property
    def colour(self) -> str:
        return STATUS_STYLE.get(self.status, (10, "secondary"))[1]

    @property
    def tracker(self):
        """[(label, 'done' | 'current' | 'todo')] for the order-progress stepper (empty if canceled)."""
        if self.status == "Canceled":
            return []
        reached = TRACKER_STEPS.index(self.status) if self.status in TRACKER_STEPS else -1
        return [(label, "current" if i == reached else "done" if i < reached else "todo")
                for i, label in enumerate(TRACKER_STEPS)]

    def __repr__(self):
        return f"<Order {self.id}>"
