"""Safe CLI utility to initialize or reset an admin account in MySQL.

Usage:
    python scripts/create_admin.py
It reads ADMIN_INIT_* variables from .env if present, or prompts interactively
without hardcoding any default production password.
"""
import ssl
import getpass
import os
import re
import sys

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dotenv import load_dotenv
import pymysql
from pymysql.cursors import DictCursor
from werkzeug.security import generate_password_hash

load_dotenv(os.path.join(BASE_DIR, ".env"))

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,50}$")


def prompt_admin_details():
    """Collect and validate admin details from env vars or interactive input."""
    full_name = os.environ.get("ADMIN_INIT_NAME", "").strip()
    if not full_name:
        full_name = input("Admin full name: ").strip()

    email = os.environ.get("ADMIN_INIT_EMAIL", "").strip().lower()
    if not email:
        email = input("Admin email: ").strip().lower()

    username = os.environ.get("ADMIN_INIT_USERNAME", "").strip()
    if not username:
        username = input("Admin username (3-50 chars):").strip()

    password = os.environ.get("ADMIN_INIT_PASSWORD", "")
    if not password:
        password = getpass.getpass("Admin password (min 8 chars): ")
        confirm = getpass.getpass("Confirm admin password: ")
        if password != confirm:
            raise ValueError("Passwords do not match.")

    if len(full_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    if not EMAIL_RE.match(email):
        raise ValueError("Invalid email format.")
    if not USERNAME_RE.match(username):
        raise ValueError("Username must be 3-50 characters (letters, digits, _, ., -).")
    if len(password) < 8:
        raise ValueError("Admin password must be at least 8 characters long.")

    return full_name, email, username, password
def create_admin():
    """Non-interactive admin initializer for app startup (like Render)."""
    full_name = os.environ.get("ADMIN_INIT_NAME", "").strip()
    email = os.environ.get("ADMIN_INIT_EMAIL", "").strip().lower()
    username = os.environ.get("ADMIN_INIT_USERNAME", "").strip()
    password = os.environ.get("ADMIN_INIT_PASSWORD", "")

    # Env vars set cheyakapothe safe ga skip chesthundi (app crash avvadu)
    if not (full_name and email and username and password):
        print("[Info] Skipping create_admin: ADMIN_INIT_* env vars not fully set.")
        return

    if len(full_name) < 2:
        print("[Warning] Skipping create_admin: Full name must be at least 2 characters.")
        return
    if not EMAIL_RE.match(email):
        print("[Warning] Skipping create_admin: Invalid email format.")
        return
    if not USERNAME_RE.match(username):
        print("[Warning] Skipping create_admin: Username must be 3-50 chars (letters, digits, _, ., -).")
        return
    if len(password) < 8:
        print("[Warning] Skipping create_admin: Admin password must be at least 8 characters long.")
        return

    password_hash = generate_password_hash(password, method="pbkdf2:sha256", salt_length=16)

    conn = None
    try:
        conn = pymysql.connect(
            host=os.environ.get("MYSQL_HOST", "127.0.0.1"),
            port=int(os.environ.get("MYSQL_PORT", "3306")),
            user=os.environ.get("MYSQL_USER", "root"),
            password=os.environ.get("MYSQL_PASSWORD", ""),
            database=os.environ.get("MYSQL_DB", "stylekart_db"),
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
            ssl=ssl.create_default_context(),
        )
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id FROM admins WHERE email = %s OR username = %s",
                (email, username),
            )
            existing = cursor.fetchone()
            if existing:
                cursor.execute(
                    """
                    UPDATE admins
                    SET full_name = %s, email = %s, username = %s, password_hash = %s, is_active = 1
                    WHERE id = %s
                    """,
                    (full_name, email, username, password_hash, existing["id"]),
                )
                print(f"[Success] Updated existing admin account '{username}' ({email}).")
            else:
                cursor.execute(
                    """
                    INSERT INTO admins (full_name, username, email, password_hash, role, is_active)
                    VALUES (%s, %s, %s, %s, 'superadmin', 1)
                    """,
                    (full_name, username, email, password_hash),
                )
                print(f"[Success] Created admin account '{username}' ({email}).")
        conn.commit()
    except Exception as exc:
        if conn:
            conn.rollback()
        print(f"[Database Error] Failed to initialize admin account: {exc}")
    finally:
        if conn:
            conn.close()


def main():
    try:
        full_name, email, username, password = prompt_admin_details()
    except ValueError as exc:
        print(f"[Error] {exc}")
        sys.exit(1)

    os.environ["ADMIN_INIT_NAME"] = full_name
    os.environ["ADMIN_INIT_EMAIL"] = email
    os.environ["ADMIN_INIT_USERNAME"] = username
    os.environ["ADMIN_INIT_PASSWORD"] = password
    create_admin()


if __name__ == "__main__":
    main()

