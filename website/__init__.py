import os
from datetime import date

import click
from flask import Flask, render_template
from flask_login import current_user
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from werkzeug.middleware.proxy_fix import ProxyFix

from config import INSECURE_DEFAULT_KEY, Config

from .extensions import csrf, db, login_manager
from .utils import inr


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    if app.config["SECRET_KEY"] == INSECURE_DEFAULT_KEY and not (app.debug or app.config["DEBUG"] or app.testing):
        raise RuntimeError(
            "SECRET_KEY is not set. Add a long random value to your .env file:\n"
            "  python -c \"import secrets; print(secrets.token_hex(32))\"")
    if app.config["PAYMENT_MODE"] not in ("razorpay", "demo"):
        raise RuntimeError("PAYMENT_MODE must be 'razorpay' or 'demo'.")
    if app.config["PAYMENT_MODE"] == "demo" and not (
            app.config["DEBUG"] or app.testing or app.config.get("ALLOW_PUBLIC_DEMO")):
        raise RuntimeError(
            "PAYMENT_MODE=demo accepts fake payments and is only allowed in development (FLASK_DEBUG=1) "
            "or on a public demo site (ALLOW_PUBLIC_DEMO=1). Set PAYMENT_MODE=razorpay for a live store.")
    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    os.makedirs(app.config["MEDIA_FOLDER"], exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)

    from .models import CartItem, Customer

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(Customer, int(user_id))

    from .admin import admin
    from .auth import auth
    from .views import views

    app.register_blueprint(views)
    app.register_blueprint(auth)
    app.register_blueprint(admin, url_prefix="/admin")

    app.jinja_env.filters["inr"] = inr

    @app.get("/health")
    def health():
        """Liveness/readiness probe for load balancers and uptime monitors."""
        try:
            db.session.execute(text("SELECT 1"))
        except OperationalError:
            return {"status": "error", "database": "unreachable"}, 503
        return {"status": "ok", "database": "up"}

    @app.context_processor
    def inject_globals():
        cart_count = 0
        if current_user.is_authenticated:
            cart_count = CartItem.query.filter_by(customer_link=current_user.id).count()
        return {
            "cart_count": cart_count,
            "store_name": app.config["STORE_NAME"],
            "now_year": date.today().year,
            "support_email": app.config["SUPPORT_EMAIL"],
            "support_phone": app.config["SUPPORT_PHONE"],
            "demo_payments": app.config["PAYMENT_MODE"] == "demo",
        }

    register_error_handlers(app)
    register_cli(app)

    with app.app_context():
        try:
            db.create_all()  # no-op when tables already exist
        except OperationalError as exc:
            raise RuntimeError(
                "Could not connect to MySQL. Check that the server is running and that DB_HOST, DB_PORT, "
                "DB_USER, DB_PASSWORD and DB_NAME in your .env file are correct.\n"
                f"Original error: {exc.orig}") from exc

    return app


def register_error_handlers(app):
    def _page(code, title, message):
        return render_template("error.html", code=code, title=title, message=message), code

    @app.errorhandler(403)
    def forbidden(_):
        return _page(403, "Access denied", "You don't have permission to view this page.")

    @app.errorhandler(404)
    def not_found(_):
        return _page(404, "Page not found", "The page you are looking for doesn't exist or has moved.")

    @app.errorhandler(413)
    def too_large(_):
        return _page(413, "File too large", "Uploads are limited to 5 MB.")

    @app.errorhandler(500)
    def server_error(_):
        db.session.rollback()
        return _page(500, "Something went wrong", "An unexpected error occurred. Please try again.")


def register_cli(app):
    @app.cli.command("seed-demo")
    def seed_demo():
        """Add the demo products (uses the images shipped in /media). Does nothing if products exist."""
        from decimal import Decimal

        from .models import Product

        if Product.query.first():
            click.echo("Products already exist — nothing added.")
            return
        db.session.add_all([
            Product(product_name="HP Laptop 15s", current_price=Decimal("60000"), previous_price=Decimal("70000"),
                    in_stock=5, product_picture="Lava_v2.webp", flash_sale=True),
            Product(product_name="Noise Smart Watch", current_price=Decimal("3000"), previous_price=Decimal("5000"),
                    in_stock=10, product_picture="smart_watch.jpg", flash_sale=True),
        ])
        db.session.commit()
        click.echo("Added 2 demo products.")

    @app.cli.command("create-admin")
    @click.argument("email")
    @click.option("--name", prompt="Full name", help="Display name")
    @click.password_option(help="Password (min 8 characters)")
    def create_admin(email, name, password):
        """Create an administrator:  flask --app main create-admin you@example.com"""
        from .models import Customer

        email = email.strip().lower()
        if len(password) < 8:
            raise click.ClickException("Password must be at least 8 characters.")
        if Customer.query.filter_by(email=email).first():
            raise click.ClickException(f"{email} already exists. Use make-admin to promote it.")
        customer = Customer(email=email, username=name.strip(), is_admin=True)
        customer.password = password
        db.session.add(customer)
        db.session.commit()
        click.echo(f"Administrator {email} created.")

    @app.cli.command("make-admin")
    @click.argument("email")
    def make_admin(email):
        """Grant administrator rights:  flask --app main make-admin you@example.com"""
        from .models import Customer

        customer = Customer.query.filter_by(email=email.strip().lower()).first()
        if not customer:
            raise click.ClickException(f"No customer with email {email!r}")
        customer.is_admin = True
        db.session.commit()
        click.echo(f"{customer.email} is now an administrator.")
