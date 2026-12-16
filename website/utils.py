import os
import uuid
from decimal import Decimal
from functools import wraps

from flask import abort, current_app
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename


def inr(value) -> str:
    """Format a number as Indian Rupees with lakh/crore grouping: 1234567.5 -> ₹12,34,567.50"""
    value = Decimal(value or 0).quantize(Decimal("0.01"))
    whole, frac = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    text = f"₹{whole}" + ("" if frac == "00" else f".{frac}")
    return f"-{text}" if value < 0 else text


def admin_required(view):
    """Allow only logged-in administrators."""

    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def save_image(file_storage) -> str:
    """Store an uploaded image under a unique name and return the stored file name."""
    original = secure_filename(file_storage.filename) or "image"
    name = f"{uuid.uuid4().hex[:12]}_{original}"
    os.makedirs(current_app.config["MEDIA_FOLDER"], exist_ok=True)
    file_storage.save(os.path.join(current_app.config["MEDIA_FOLDER"], name))
    return name


def delete_image(file_name: str) -> None:
    """Delete an uploaded image if no other product still uses it."""
    from .models import Product

    base = os.path.basename(file_name or "")
    if not base or Product.query.filter_by(product_picture=base).count():
        return
    path = os.path.join(current_app.config["MEDIA_FOLDER"], base)
    if os.path.isfile(path):
        os.remove(path)
