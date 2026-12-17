"""Application configuration. All secrets come from environment variables / .env."""
import os
from decimal import Decimal
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

INSECURE_DEFAULT_KEY = "change-me-in-production"


def build_mysql_uri(database: str | None = None) -> str:
    """Build a MySQL URI from DB_* variables (DATABASE_URL wins when set)."""
    url = os.getenv("DATABASE_URL")
    if url and database is None:
        return url
    user = quote_plus(os.getenv("DB_USER", "root"))
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "3306")
    name = database or os.getenv("DB_NAME", "ecommerce_db")
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


def build_engine_options() -> dict:
    """Connection-pool options. DB_SSL=1 turns on TLS (required by cloud MySQL such as TiDB Cloud)."""
    options = {"pool_pre_ping": True, "pool_recycle": 280}
    if os.getenv("DB_SSL", "0") == "1":
        import certifi
        options["connect_args"] = {"ssl": {"ca": certifi.where()}}
    return options


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", INSECURE_DEFAULT_KEY)
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"

    SQLALCHEMY_DATABASE_URI = build_mysql_uri()
    SQLALCHEMY_ENGINE_OPTIONS = build_engine_options()
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Uploads
    MEDIA_FOLDER = os.getenv("MEDIA_FOLDER", str(BASE_DIR / "media"))
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB
    ALLOWED_IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "gif"]

    # Session / cookies
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"

    # Set TRUST_PROXY=1 when running behind nginx / a load balancer (honours X-Forwarded-* headers)
    TRUST_PROXY = os.getenv("TRUST_PROXY", "0") == "1"

    # Storefront
    STORE_NAME = os.getenv("STORE_NAME", "ShopEase")
    SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "support@example.com")
    SUPPORT_PHONE = os.getenv("SUPPORT_PHONE", "+91 00000 00000")
    SHIPPING_FEE = Decimal(os.getenv("SHIPPING_FEE", "200"))
    PRODUCTS_PER_PAGE = 12

    # Payments: "razorpay" (real gateway) or "demo" (simulated, no money — development only)
    PAYMENT_MODE = os.getenv("PAYMENT_MODE", "razorpay").strip().lower()
    # Allows PAYMENT_MODE=demo outside development, for a clearly-labelled public DEMO store only.
    ALLOW_PUBLIC_DEMO = os.getenv("ALLOW_PUBLIC_DEMO", "0") == "1"

    # Razorpay
    RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
    RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
