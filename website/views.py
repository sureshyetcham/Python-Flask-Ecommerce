import os
import uuid
from collections import OrderedDict
from decimal import Decimal

import razorpay
from flask import (Blueprint, abort, current_app, flash, jsonify, redirect, render_template, request,
                   send_from_directory, session, url_for)
from flask_login import current_user, login_required

from .extensions import db
from .models import CartItem, Order, Product
from .payment import get_client, razorpay_configured
from .utils import inr

views = Blueprint("views", __name__)


# --------------------------------------------------------------------------- helpers
def cart_summary(customer_id):
    items = (CartItem.query.filter_by(customer_link=customer_id)
             .order_by(CartItem.id).all())
    subtotal = sum((i.line_total for i in items), Decimal("0"))
    shipping = current_app.config["SHIPPING_FEE"] if items else Decimal("0")
    return items, subtotal, shipping, subtotal + shipping


def cart_json(item=None, **extra):
    items, subtotal, shipping, total = cart_summary(current_user.id)
    data = {
        "subtotal": inr(subtotal), "shipping": inr(shipping), "total": inr(total),
        "cart_count": len(items),
    }
    if item is not None:
        data.update(quantity=item.quantity, line_total=inr(item.line_total))
    data.update(extra)
    return jsonify(data)


def own_cart_item_or_404(item_id):
    return CartItem.query.filter_by(id=item_id, customer_link=current_user.id).first_or_404()


# --------------------------------------------------------------------------- catalogue
@views.route("/media/<path:filename>")
def media(filename):
    return send_from_directory(current_app.config["MEDIA_FOLDER"], filename)


@views.route("/")
def home():
    flash_items = Product.query.filter_by(flash_sale=True).order_by(Product.date_added.desc()).limit(8).all()
    latest = Product.query.order_by(Product.date_added.desc()).limit(8).all()
    return render_template("home.html", flash_items=flash_items, latest=latest)


SORT_OPTIONS = {
    "newest": ("Newest first", lambda: Product.date_added.desc()),
    "price_asc": ("Price: low to high", lambda: Product.current_price.asc()),
    "price_desc": ("Price: high to low", lambda: Product.current_price.desc()),
    "discount": ("Biggest discount", lambda: (Product.previous_price - Product.current_price).desc()),
}


@views.route("/products")
def products():
    page = request.args.get("page", 1, type=int)
    sort = request.args.get("sort", "newest")
    if sort not in SORT_OPTIONS:
        sort = "newest"
    pagination = Product.query.order_by(SORT_OPTIONS[sort][1](), Product.id.desc()).paginate(
        page=page, per_page=current_app.config["PRODUCTS_PER_PAGE"], error_out=False)
    return render_template("products.html", pagination=pagination, sort=sort,
                           sort_options={k: v[0] for k, v in SORT_OPTIONS.items()})


@views.route("/product/<int:product_id>")
def product_detail(product_id):
    product = db.get_or_404(Product, product_id)
    related = (Product.query.filter(Product.id != product.id)
               .order_by(Product.date_added.desc()).limit(4).all())
    return render_template("product_detail.html", product=product, related=related)


@views.route("/search")
def search():
    query = request.args.get("search", "").strip()
    items = []
    if query:
        like = f"%{query}%"
        items = Product.query.filter(Product.product_name.ilike(like)).order_by(Product.product_name).all()
    return render_template("search.html", items=items, query=query)


# --------------------------------------------------------------------------- cart
@views.route("/cart")
@login_required
def show_cart():
    items, subtotal, shipping, total = cart_summary(current_user.id)
    return render_template("cart.html", items=items, subtotal=subtotal, shipping=shipping, total=total)


@views.route("/cart/add/<int:product_id>", methods=["POST"])
@login_required
def add_to_cart(product_id):
    product = db.get_or_404(Product, product_id)
    item = CartItem.query.filter_by(product_link=product.id, customer_link=current_user.id).first()
    current_qty = item.quantity if item else 0

    if current_qty + 1 > product.in_stock:
        flash(f"Sorry, only {product.in_stock} unit(s) of {product.product_name} available.", "warning")
    else:
        if item:
            item.quantity += 1
        else:
            db.session.add(CartItem(quantity=1, product_link=product.id, customer_link=current_user.id))
        db.session.commit()
        flash(f"{product.product_name} added to your cart.", "success")
    return redirect(request.referrer or url_for("views.home"))


@views.route("/cart/<int:item_id>/increase", methods=["POST"])
@login_required
def increase_cart(item_id):
    item = own_cart_item_or_404(item_id)
    if item.quantity + 1 > item.product.in_stock:
        return cart_json(item, error=f"Only {item.product.in_stock} unit(s) in stock."), 409
    item.quantity += 1
    db.session.commit()
    return cart_json(item)


@views.route("/cart/<int:item_id>/decrease", methods=["POST"])
@login_required
def decrease_cart(item_id):
    item = own_cart_item_or_404(item_id)
    if item.quantity > 1:
        item.quantity -= 1
        db.session.commit()
    return cart_json(item)


@views.route("/cart/<int:item_id>/remove", methods=["POST"])
@login_required
def remove_cart(item_id):
    item = own_cart_item_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    return cart_json()


# --------------------------------------------------------------------------- checkout
@views.route("/checkout")
@login_required
def checkout():
    items, subtotal, shipping, total = cart_summary(current_user.id)
    if not items:
        flash("Your cart is empty.", "info")
        return redirect(url_for("views.show_cart"))

    for item in items:
        if item.quantity > item.product.in_stock:
            flash(f"{item.product.product_name}: only {item.product.in_stock} unit(s) left. Please adjust your cart.",
                  "warning")
            return redirect(url_for("views.show_cart"))

    if current_app.config["PAYMENT_MODE"] == "demo":
        return render_template("checkout.html", items=items, subtotal=subtotal, shipping=shipping,
                               total=total, demo=True)

    if not razorpay_configured():
        flash("Online payments are not configured yet. Please contact the store.", "danger")
        return redirect(url_for("views.show_cart"))

    try:
        rzp_order = get_client().order.create({
            "amount": int(total * 100),
            "currency": "INR",
            "receipt": f"cart-{current_user.id}",
            "payment_capture": 1,
        })
    except Exception:  # network / auth failure at the gateway
        current_app.logger.exception("Razorpay order creation failed")
        flash("We couldn't reach the payment gateway. Please try again.", "danger")
        return redirect(url_for("views.show_cart"))

    session["rzp_order_id"] = rzp_order["id"]
    return render_template(
        "checkout.html", items=items, subtotal=subtotal, shipping=shipping, total=total,
        rzp_order=rzp_order, rzp_key=current_app.config["RAZORPAY_KEY_ID"])


@views.route("/payment/verify", methods=["POST"])
@login_required
def verify_payment():
    payment_id = request.form.get("razorpay_payment_id", "")
    order_id = request.form.get("razorpay_order_id", "")
    signature = request.form.get("razorpay_signature", "")

    if not payment_id or order_id != session.get("rzp_order_id"):
        flash("Invalid payment session. No money has been captured for this request.", "danger")
        return redirect(url_for("views.show_cart"))

    try:
        get_client().utility.verify_payment_signature({
            "razorpay_order_id": order_id,
            "razorpay_payment_id": payment_id,
            "razorpay_signature": signature,
        })
    except razorpay.errors.SignatureVerificationError:
        flash("Payment verification failed. If you were charged, please contact support.", "danger")
        return redirect(url_for("views.show_cart"))

    place_order(payment_id)
    session.pop("rzp_order_id", None)
    return redirect(url_for("views.order"))


def place_order(payment_id):
    """Turn the current cart into orders for this payment (idempotent per payment_id)."""
    if Order.query.filter_by(payment_id=payment_id).first():  # already processed (refresh / double submit)
        return
    items, _, _, _ = cart_summary(current_user.id)
    for item in items:
        db.session.add(Order(
            quantity=item.quantity, price=item.line_total, status="Paid", payment_id=payment_id,
            customer_link=current_user.id, product_link=item.product_link))
        item.product.in_stock = max(item.product.in_stock - item.quantity, 0)
        db.session.delete(item)
    db.session.commit()
    flash("Payment successful — your order has been placed.", "success")


@views.route("/payment/demo", methods=["POST"])
@login_required
def demo_payment():
    """Simulated payment for development: no gateway, no money. Disabled unless PAYMENT_MODE=demo."""
    if current_app.config["PAYMENT_MODE"] != "demo":
        abort(404)
    items, _, _, _ = cart_summary(current_user.id)
    if not items:
        return redirect(url_for("views.show_cart"))
    if request.form.get("outcome") != "success":
        flash("Demo payment failed (simulated). Your cart is unchanged — you can try again.", "danger")
        return redirect(url_for("views.checkout"))
    for item in items:
        if item.quantity > item.product.in_stock:
            flash(f"{item.product.product_name}: only {item.product.in_stock} unit(s) left.", "warning")
            return redirect(url_for("views.show_cart"))
    place_order(f"demo_{uuid.uuid4().hex[:14]}")
    return redirect(url_for("views.order"))


@views.route("/orders")
@login_required
def order():
    lines = (Order.query.filter_by(customer_link=current_user.id)
             .order_by(Order.created_at.desc(), Order.id.desc()).all())
    groups = OrderedDict()
    for line in lines:
        groups.setdefault(line.payment_id, []).append(line)
    return render_template("orders.html", groups=groups)
