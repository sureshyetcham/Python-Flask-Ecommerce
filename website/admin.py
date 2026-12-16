from decimal import Decimal

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .forms import ProductForm
from .models import ORDER_STATUSES, Customer, Order, Product
from .utils import admin_required, delete_image, save_image

admin = Blueprint("admin", __name__)


@admin.route("/")
@admin_required
def dashboard():
    revenue = (db.session.query(func.coalesce(func.sum(Order.price), 0))
               .filter(Order.status != "Canceled").scalar())
    stats = {
        "products": Product.query.count(),
        "customers": Customer.query.count(),
        "orders": Order.query.count(),
        "revenue": Decimal(revenue),
    }
    low_stock = Product.query.filter(Product.in_stock <= 3).order_by(Product.in_stock).limit(5).all()
    recent = Order.query.order_by(Order.created_at.desc(), Order.id.desc()).limit(6).all()
    return render_template("admin/dashboard.html", stats=stats, low_stock=low_stock, recent=recent)


# --------------------------------------------------------------------------- products
@admin.route("/products")
@admin_required
def products():
    items = Product.query.order_by(Product.date_added.desc()).all()
    return render_template("admin/products.html", items=items)


@admin.route("/products/new", methods=["GET", "POST"])
@admin_required
def add_product():
    form = ProductForm()
    if form.validate_on_submit():
        if not form.picture.data:
            form.picture.errors.append("Please choose a product image.")
        else:
            current = form.current_price.data
            product = Product(
                product_name=form.product_name.data.strip(),
                current_price=current,
                previous_price=form.previous_price.data if form.previous_price.data is not None else current,
                in_stock=form.in_stock.data,
                flash_sale=form.flash_sale.data,
                product_picture=save_image(form.picture.data),
            )
            db.session.add(product)
            db.session.commit()
            flash(f"“{product.product_name}” was added.", "success")
            return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", form=form, product=None)


@admin.route("/products/<int:item_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_product(item_id):
    product = db.get_or_404(Product, item_id)
    form = ProductForm(obj=product)
    if form.validate_on_submit():
        old_picture = product.product_picture
        product.product_name = form.product_name.data.strip()
        product.current_price = form.current_price.data
        product.previous_price = (form.previous_price.data if form.previous_price.data is not None
                                  else form.current_price.data)
        product.in_stock = form.in_stock.data
        product.flash_sale = form.flash_sale.data
        if form.picture.data:
            product.product_picture = save_image(form.picture.data)
        db.session.commit()
        if form.picture.data:
            delete_image(old_picture)
        flash(f"“{product.product_name}” was updated.", "success")
        return redirect(url_for("admin.products"))
    return render_template("admin/product_form.html", form=form, product=product)


@admin.route("/products/<int:item_id>/delete", methods=["POST"])
@admin_required
def delete_product(item_id):
    product = db.get_or_404(Product, item_id)
    name, picture = product.product_name, product.product_picture
    try:
        db.session.delete(product)
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash(f"“{name}” has past orders and can't be deleted. Set its stock to 0 instead.", "warning")
    else:
        delete_image(picture)
        flash(f"“{name}” was deleted.", "success")
    return redirect(url_for("admin.products"))


# --------------------------------------------------------------------------- customers & orders
@admin.route("/customers")
@admin_required
def customers():
    rows = Customer.query.order_by(Customer.date_joined.desc()).all()
    return render_template("admin/customers.html", customers=rows)


@admin.route("/orders")
@admin_required
def orders():
    rows = Order.query.order_by(Order.created_at.desc(), Order.id.desc()).all()
    return render_template("admin/orders.html", orders=rows, statuses=ORDER_STATUSES)


@admin.route("/orders/<int:order_id>/status", methods=["POST"])
@admin_required
def update_order_status(order_id):
    order = db.get_or_404(Order, order_id)
    status = request.form.get("status")
    if status in ORDER_STATUSES:
        order.status = status
        db.session.commit()
        flash(f"Order #{order.id} marked as {status}.", "success")
    else:
        flash("Unknown status.", "danger")
    return redirect(url_for("admin.orders"))
