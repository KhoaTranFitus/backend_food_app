"""FoodApp entry point. Demo and test never import the live integrations."""
import logging
from core.telemetry import install
import os

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException


def create_app(mode=None):
    mode = mode if mode is not None else os.getenv("FOODAPP_MODE", "live")
    if mode not in {"live", "demo", "test", "local"}:
        raise RuntimeError("FOODAPP_MODE must be live, demo, test or local")

    app = Flask(__name__, static_folder=None if mode != "live" else "static")
    app.config.update(FOODAPP_MODE=mode, TESTING=mode == "test", DEBUG=False)
    # The default access logger includes query strings and untrusted paths.
    logging.getLogger("werkzeug").setLevel(logging.ERROR)

    install(app)
    if mode == "live":
        ready = register_live(app)
    elif mode == "local":
        from localapp import register_local
        ready = register_local(app)
    else:
        from demo.api import register_demo
        ready = register_demo(app)

    @app.get("/health/live")
    def live():
        return jsonify(status="live")

    @app.get("/health/ready")
    def readiness():
        if not ready():
            return jsonify(status="not_ready"), 503
        return jsonify(status="ready", mode=mode)

    @app.after_request
    def safe_server_error(response):
        # Legacy provider exceptions can contain URLs, credentials and request data.
        if response.status_code == 500:
            response.set_data(jsonify(error="Internal server error").get_data())
            response.mimetype = "application/json"
        return response

    @app.errorhandler(Exception)
    def unexpected(error):
        if isinstance(error, HTTPException):
            return jsonify(error=error.name), error.code
        app.logger.error("Request failed endpoint=%s type=%s", request.endpoint, type(error).__name__)
        return jsonify(error="Internal server error"), 500

    return app


def register_live(app):
    from pathlib import Path
    from dotenv import load_dotenv
    from flask_cors import CORS

    load_dotenv(Path(__file__).with_name(".env"))
    from core import auth_service
    auth_service.check_config()
    from core import database

    from routes.food import food_bp
    from routes.user import user_bp
    from routes.chatbot import chatbot_bp
    from routes.map import map_bp

    CORS(app, expose_headers=["X-Request-ID"])
    for blueprint in (food_bp, user_bp, chatbot_bp, map_bp):
        app.register_blueprint(blueprint, url_prefix="/api")

    protected = {
        "user.get_user_profile", "user.favorite_view", "user.favorite_toggle_restaurant",
        "food.create_review", "food.delete_review", "chatbot.get_favorites_for_route",
        "chatbot.create_route", "chatbot.plan_route_from_favorites",
        "chatbot.suggest_route_via_chat", "map.search_address",
    }

    @app.before_request
    def connect_if_needed():
        if request.method == "OPTIONS" or not request.endpoint:
            return
        authenticated = request.endpoint in protected or (
            request.endpoint == "chatbot.chat" and "Authorization" in request.headers
        )
        needs_firebase = (
            authenticated or request.blueprint == "user"
            or request.endpoint in {"food.get_all_restaurants", "food.get_restaurant_detail"}
            or request.path.startswith("/api/reviews")
        )
        if needs_firebase and not auth_service.connect():
            return jsonify(error="Authentication service unavailable"), 503

        if authenticated:
            try:
                auth_service.get_uid_from_auth_header()
            except ValueError:
                return jsonify(error="Invalid or expired token"), 401
            except auth_service.AuthUnavailable:
                return jsonify(error="Authentication service unavailable"), 503

    def ready():
        return bool(database.RESTAURANTS and database.DB_MENUS and database.DB_CATEGORIES
                    and auth_service.connect())

    return ready


app = create_app()

# Dockerfile.local uses one gthread worker. Each registry belongs to that worker.
if app.config["FOODAPP_MODE"] == "local" and os.getenv("FOODAPP_LOCAL_METRICS") == "1":
    from prometheus_client import start_http_server
    start_http_server(9100, registry=app.extensions["telemetry"].registry)

if __name__ == "__main__":
    app.run(host=os.getenv("FOODAPP_HOST", "127.0.0.1"),
            port=int(os.getenv("FOODAPP_PORT", "5000")), debug=False, use_reloader=False, load_dotenv=False)
