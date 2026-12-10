"""Customer authentication routes and REST APIs for StyleKart."""

from urllib.parse import urlparse
from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import execute_query, query_one
from routes.helpers import customer_login_required, validate_email, validate_phone

auth_bp = Blueprint("auth", __name__)


def _is_safe_next_url(target):
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.netloc and not parsed.scheme and target.startswith("/")


def _validate_registration_data(data):
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if len(full_name) < 2 or len(full_name) > 120:
        return None, "Please enter your full name (2 to 120 characters)."
    if not validate_email(email):
        return None, "Please enter a valid email address."
    if not validate_phone(phone):
        return None, "Please enter a valid 10 to 13 digit phone number."
    if len(password) < 6:
        return None, "Password must be at least 6 characters long."
    if password != confirm_password:
        return None, "Password and confirm password do not match."

    return {
        "full_name": full_name,
        "email": email,
        "phone": phone,
        "password": password,
    }, None


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Customer registration page and form handler."""
    if session.get("user_id"):
        return redirect(url_for("products.home"))

    if request.method == "POST":
        cleaned, error = _validate_registration_data(request.form)
        if error:
            flash(error, "danger")
            return render_template("register.html", form_data=request.form), 400

        existing = query_one("SELECT id FROM users WHERE email = %s", (cleaned["email"],))
        if existing:
            flash("An account with this email address already exists. Please log in.", "warning")
            return render_template("register.html", form_data=request.form), 409

        password_hash = generate_password_hash(
            cleaned["password"], method="pbkdf2:sha256", salt_length=16
        )
        res = execute_query(
            """
            INSERT INTO users (full_name, email, phone, password_hash)
            VALUES (%s, %s, %s, %s)
            """,
            (cleaned["full_name"], cleaned["email"], cleaned["phone"], password_hash),
        )

        session["user_id"] = res["lastrowid"]
        session["user_name"] = cleaned["full_name"]
        session["user_email"] = cleaned["email"]
        flash(f"Welcome to StyleKart, {cleaned['full_name']}! Your account is ready.", "success")
        return redirect(url_for("products.home"))

    return render_template("register.html", form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Customer login page and session authentication."""
    if session.get("user_id"):
        return redirect(url_for("products.home"))

    next_url = request.args.get("next") or request.form.get("next") or ""

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        remember_me = bool(request.form.get("remember_me"))

        if not validate_email(email) or not password:
            flash("Please enter a valid email address and password.", "danger")
            return render_template("login.html", email=email, next_url=next_url), 400

        user = query_one(
            "SELECT id, full_name, email, phone, password_hash, is_active FROM users WHERE email = %s",
            (email,),
        )
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email address or password.", "danger")
            return render_template("login.html", email=email, next_url=next_url), 401

        if not user["is_active"]:
            flash("Your account is currently disabled. Please contact support.", "danger")
            return render_template("login.html", email=email, next_url=next_url), 403

        session.permanent = remember_me
        session["user_id"] = user["id"]
        session["user_name"] = user["full_name"]
        session["user_email"] = user["email"]
        flash(f"Welcome back, {user['full_name']}!", "success")

        if _is_safe_next_url(next_url):
            return redirect(next_url)
        return redirect(url_for("products.home"))

    return render_template("login.html", email="", next_url=next_url)


@auth_bp.route("/logout", methods=["GET", "POST"])
def logout():
    """Log out the current customer without disturbing admin session unless desired."""
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("products.home"))


# ---------------------------------------------------------------------------
# Customer Authentication REST APIs
# ---------------------------------------------------------------------------

@auth_bp.route("/api/auth/register", methods=["POST"])
def api_register():
    """REST API: Register a new customer."""
    data = request.get_json(silent=True) or {}
    # Allow API callers to omit confirm_password or pass it explicitly
    if "confirm_password" not in data and "password" in data:
        data = dict(data)
        data["confirm_password"] = data["password"]

    cleaned, error = _validate_registration_data(data)
    if error:
        return jsonify({"error": error}), 400

    existing = query_one("SELECT id FROM users WHERE email = %s", (cleaned["email"],))
    if existing:
        return jsonify({"error": "Email address is already registered."}), 409

    password_hash = generate_password_hash(
        cleaned["password"], method="pbkdf2:sha256", salt_length=16
    )
    res = execute_query(
        """
        INSERT INTO users (full_name, email, phone, password_hash)
        VALUES (%s, %s, %s, %s)
        """,
        (cleaned["full_name"], cleaned["email"], cleaned["phone"], password_hash),
    )

    user_id = res["lastrowid"]
    session["user_id"] = user_id
    session["user_name"] = cleaned["full_name"]
    session["user_email"] = cleaned["email"]

    return jsonify(
        {
            "message": "Customer registered successfully.",
            "user": {
                "id": user_id,
                "full_name": cleaned["full_name"],
                "email": cleaned["email"],
                "phone": cleaned["phone"],
            },
        }
    ), 201


@auth_bp.route("/api/auth/login", methods=["POST"])
def api_login():
    """REST API: Authenticate customer and establish Flask session cookie."""
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    remember_me = bool(data.get("remember_me", False))

    if not validate_email(email) or not password:
        return jsonify({"error": "Valid email and password are required."}), 400

    user = query_one(
        "SELECT id, full_name, email, phone, password_hash, is_active FROM users WHERE email = %s",
        (email,),
    )
    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    if not user["is_active"]:
        return jsonify({"error": "Account is inactive."}), 403

    session.permanent = remember_me
    session["user_id"] = user["id"]
    session["user_name"] = user["full_name"]
    session["user_email"] = user["email"]

    return jsonify(
        {
            "message": "Login successful.",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
                "phone": user["phone"],
            },
        }
    ), 200


@auth_bp.route("/api/auth/logout", methods=["POST"])
def api_logout():
    """REST API: Log out the logged-in customer."""
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.route("/api/auth/profile", methods=["GET", "PUT"])
@customer_login_required
def api_profile():
    """REST API: Retrieve or update the logged-in customer's profile."""
    user_id = session["user_id"]

    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        full_name = (data.get("full_name") or "").strip()
        phone = (data.get("phone") or "").strip()
        if len(full_name) < 2 or len(full_name) > 120:
            return jsonify({"error": "Full name must be 2 to 120 characters."}), 400
        if not validate_phone(phone):
            return jsonify({"error": "Please provide a valid phone number."}), 400

        execute_query(
            "UPDATE users SET full_name = %s, phone = %s WHERE id = %s",
            (full_name, phone, user_id),
        )
        session["user_name"] = full_name

    user = query_one(
        "SELECT id, full_name, email, phone, created_at FROM users WHERE id = %s",
        (user_id,),
    )
    if not user:
        return jsonify({"error": "User not found."}), 404

    if user.get("created_at"):
        user["created_at"] = str(user["created_at"])
    return jsonify({"user": user}), 200
