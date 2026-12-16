from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .forms import LoginForm, PasswordChangeForm, SignupForm
from .models import Customer

auth = Blueprint("auth", __name__)


def _safe_next(target):
    """Only allow redirects to paths on this site."""
    if target and target.startswith("/") and not urlparse(target).netloc and not target.startswith("//"):
        return target
    return url_for("views.home")


@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("views.home"))
    form = LoginForm()
    if form.validate_on_submit():
        customer = Customer.query.filter_by(email=form.email.data.strip().lower()).first()
        if customer and customer.verify_password(form.password.data):
            login_user(customer, remember=form.remember.data)
            flash(f"Welcome back, {customer.username}!", "success")
            return redirect(_safe_next(request.args.get("next")))
        flash("Invalid email or password.", "danger")
    return render_template("login.html", form=form)


@auth.route("/sign-up", methods=["GET", "POST"])
def sign_up():
    if current_user.is_authenticated:
        return redirect(url_for("views.home"))
    form = SignupForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if Customer.query.filter_by(email=email).first():
            form.email.errors.append("An account with this email already exists.")
        else:
            customer = Customer(email=email, username=form.username.data.strip())
            customer.password = form.password.data
            try:
                db.session.add(customer)
                db.session.commit()
            except IntegrityError:
                db.session.rollback()
                form.email.errors.append("An account with this email already exists.")
            else:
                flash("Account created. You can now sign in.", "success")
                return redirect(url_for("auth.login"))
    return render_template("signup.html", form=form)


@auth.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("auth.login"))


@auth.route("/profile")
@login_required
def profile():
    return render_template("profile.html", customer=current_user)


@auth.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    form = PasswordChangeForm()
    if form.validate_on_submit():
        if not current_user.verify_password(form.current_password.data):
            form.current_password.errors.append("Current password is incorrect.")
        else:
            current_user.password = form.new_password.data
            db.session.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("auth.profile"))
    return render_template("change_password.html", form=form)
