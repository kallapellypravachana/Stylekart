"""Application configuration for StyleKart."""

import os
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _as_bool(value, default=False):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class Config:
    """Base configuration loaded from environment variables."""

    SECRET_KEY = os.environ.get("SECRET_KEY") or os.urandom(32).hex()
    FLASK_ENV = os.environ.get("FLASK_ENV", "development")
    DEBUG = _as_bool(os.environ.get("FLASK_DEBUG"), default=False)

    # MySQL Connection Configuration
    MYSQL_HOST = os.environ.get("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT = int(os.environ.get("MYSQL_PORT", "3306"))
    MYSQL_USER = os.environ.get("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.environ.get("MYSQL_PASSWORD", "")
    MYSQL_DB = os.environ.get("MYSQL_DB", "stylekart_db")
    MYSQL_CHARSET = "utf8mb4"

    # Session Security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _as_bool(
        os.environ.get("SESSION_COOKIE_SECURE"),
        default=(FLASK_ENV == "production"),
    )
    PERMANENT_SESSION_LIFETIME = timedelta(days=14)

    # File Upload Configuration
    UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
    STATIC_IMAGES_FOLDER = os.path.join(BASE_DIR, "static", "images")
    ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}
    MAX_CONTENT_LENGTH = int(os.environ.get("MAX_CONTENT_LENGTH_MB", "5")) * 1024 * 1024

    # Storefront Business Rules
    FREE_SHIPPING_THRESHOLD = 999.0
    STANDARD_SHIPPING_FEE = 79.0
    ALLOWED_ORDER_STATUSES = (
        "Pending",
        "Confirmed",
        "Packed",
        "Shipped",
        "Delivered",
        "Cancelled",
    )


class TestingConfig(Config):
    """Testing configuration isolated from production/development database."""

    TESTING = True
    DEBUG = False
    SECRET_KEY = "stylekart-automated-test-secret-key"
    MYSQL_DB = os.environ.get("TEST_MYSQL_DB", "stylekart_test_db")
    SESSION_COOKIE_SECURE = False


class ProductionConfig(Config):
    """Production configuration for Render or cloud deployment."""

    DEBUG = False
    SESSION_COOKIE_SECURE = _as_bool(os.environ.get("SESSION_COOKIE_SECURE"), default=True)
