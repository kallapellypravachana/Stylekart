"""Main Flask application factory and entrypoint for StyleKart."""

import os
from flask import Flask, jsonify, render_template, request, session
from scripts.create_admin import create_admin
from config import Config, ProductionConfig
from database import db as db_module
from database.db import query_all, query_one
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.cart import cart_bp
from routes.orders import orders_bp
from routes.products import products_bp
from routes.reviews import reviews_bp
from routes.wishlist import wishlist_bp


def create_app(config_object=None):
    """Create and configure the StyleKart Flask application."""
    app = Flask(__name__, template_folder="templates", static_folder="static")

    if config_object is not None:
        app.config.from_object(config_object)
    elif os.environ.get("FLASK_ENV") == "production":
        app.config.from_object(ProductionConfig)
    else:
        app.config.from_object(Config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    db_module.init_app(app)


    # Register blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(products_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(wishlist_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(admin_bp)
    with app.app_context():
        create_admin()
    print("========== ADMIN INITIALIZATION CHECK ==========")

    print("MYSQL_HOST exists:", bool(app.config.get("MYSQL_HOST")))
    print("MYSQL_USER exists:", bool(app.config.get("MYSQL_USER")))
    print("MYSQL_DB:", app.config.get("MYSQL_DB"))

    print("ADMIN_INIT_NAME exists:", bool(os.getenv("ADMIN_INIT_NAME")))
    print("ADMIN_INIT_EMAIL exists:", bool(os.getenv("ADMIN_INIT_EMAIL")))
    print("ADMIN_INIT_USERNAME exists:", bool(os.getenv("ADMIN_INIT_USERNAME")))
    print("ADMIN_INIT_PASSWORD exists:", bool(os.getenv("ADMIN_INIT_PASSWORD")))

    print("================================================") 
    @app.context_processor
    def inject_storefront_context():
        """Inject session user/admin state and live cart/wishlist counts into templates."""
        user_id = session.get("user_id")
        cart_count = 0
        wishlist_count = 0
        wishlist_product_ids = set()

        if user_id:
            try:
                c_row = query_one(
                    "SELECT COALESCE(SUM(quantity), 0) AS total_qty FROM cart_items WHERE user_id = %s",
                    (user_id,),
                )
                cart_count = int(c_row["total_qty"] or 0) if c_row else 0
                w_rows = query_all(
                    "SELECT product_id FROM wishlist_items WHERE user_id = %s",
                    (user_id,),
                )
                wishlist_product_ids = {int(r["product_id"]) for r in w_rows}
                wishlist_count = len(wishlist_product_ids)
            except Exception:
                # Keep template rendering resilient if database is temporarily unavailable
                pass

        return {
            "current_user": {
                "id": user_id,
                "name": session.get("user_name"),
                "email": session.get("user_email"),
            }
            if user_id
            else None,
            "current_admin": {
                "id": session.get("admin_id"),
                "name": session.get("admin_name"),
                "username": session.get("admin_username"),
                "role": session.get("admin_role"),
            }
            if session.get("admin_id")
            else None,
            "cart_count": cart_count,
            "wishlist_count": wishlist_count,
            "wishlist_product_ids": wishlist_product_ids,
        }

    @app.route("/api/health", methods=["GET"])
    def health_check():
        """Health check endpoint for Render / load balancers."""
        return jsonify({"status": "ok", "service": "StyleKart"}), 200

    @app.errorhandler(404)
    def handle_404(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "API endpoint not found."}), 404
        return render_template("404.html", message="The page you are looking for does not exist."), 404

    @app.errorhandler(500)
    def handle_500(_err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Internal server error."}), 500
        return (
            render_template(
                "404.html",
                message="An unexpected server error occurred. Please check your MySQL connection or try again.",
            ),
            500,
        )

    return app


app = create_app()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=app.config.get("DEBUG", True),
    )
