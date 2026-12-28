"""Isolated mobile demo. No .env, real credentials, GPS or provider clients."""

import json
from datetime import datetime, timezone
from pathlib import Path
from demo.main import Sessions, profile, register_main_demo, menu
from uuid import uuid4

from flask import Blueprint, g, jsonify, request

from core.itinerary import favorites_response, itinerary_response, point
from core.search import search_algorithm
from core.providers import chat_reply, demo_identity, ProviderError

USERS = {"an": ("An", (1, 2, 3)), "binh": ("Bình", (4, 5, 6))}


def load_places(path):
    try:
        places = json.loads(path.read_text(encoding="utf-8"))
        for place in places:
            point(place)
            if not isinstance(place["name"], str) or not place["name"].strip():
                return {}
        result = {str(place["id"]): place for place in places}
        if len(result) != len(places) or not all(
            str(i) in result for _, ids in USERS.values() for i in ids
        ):
            return {}
        return result
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return {}


def demo_segment(a, b, c, d):
    # Deliberately synthetic. The client labels the entire route as a simulation.
    return [
        {"latitude": lat, "longitude": lon} for lat, lon in ((a, b), (a, d), (c, d))
    ]


def register_demo(app):
    bp = Blueprint("demo", __name__, url_prefix="/api")
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    places = load_places(Path(__file__).with_name("places.json"))
    sessions = Sessions()

    def payload():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def current_user():
        return g.demo_session["uid"]

    @bp.before_request
    def demo_guard():
        if not places:
            return jsonify(error="Demo data unavailable"), 503
        if app.config.get("DEMO_PROVIDER") and request.endpoint != "demo.status":
            try:
                demo_identity(app.config["DEMO_PROVIDER"])
            except ProviderError:
                return jsonify(error="Authentication service unavailable"), 503
        if request.endpoint not in {"demo.login", "demo.status"}:
            header = request.headers.get("Authorization", "")
            g.demo_token = header[7:] if header.startswith("Bearer ") else ""
            g.demo_session = sessions.lookup(g.demo_token)
            if not g.demo_session:
                return jsonify(error="Please select a demo account"), 401

    @bp.post("/demo/login")
    def login():
        uid = payload().get("account")
        if not isinstance(uid, str) or uid not in USERS:
            return jsonify(error="Unknown demo account"), 401
        token = sessions.create(uid, USERS[uid])
        return jsonify(token=token, user=profile(sessions.lookup(token)))

    @bp.get("/profile")
    def get_profile():
        return jsonify(user=profile(g.demo_session))

    @bp.post("/search")
    def search():
        query = payload().get("query", "")
        if not isinstance(query, str):
            return jsonify(error="Invalid query"), 400
        if payload().get("province") not in (None, "", "near_me", "Ho Chi Minh"):
            return jsonify(success=True, total=0, places=[])
        menus = {k: menu(p) for k, p in places.items()}
        results = search_algorithm(query, list(places.values()), menus, places)
        return jsonify(success=True, total=len(results), places=results)

    @bp.get("/chatbot/favorites-for-route")
    def favorites():
        uid = current_user()
        return favorites_response(
            uid, [places[str(i)] for i in profile(g.demo_session)["favorites"]]
        )

    @bp.post("/chatbot/create-route")
    def plan():
        data = payload()
        # Ignore device location in this environment.
        data.pop("user_location", None)
        return itinerary_response(current_user(), data, places, demo_segment)

    @bp.get("/chat/status")
    def status():
        return jsonify(
            status="running",
            api_key_configured=False,
            total_conversations=0,
            total_restaurants=len(places),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    @bp.post("/chat")
    def chat():
        message = payload().get("message")
        if not isinstance(message, str) or not message.strip():
            return jsonify(error="Message is required"), 400
        if app.config.get("DEMO_PROVIDER"):
            try:
                chat_reply(app.config["DEMO_PROVIDER"] + "/chat", {}, {})
            except ProviderError as exc:
                return jsonify(error="Chat temporarily unavailable"), exc.status
        names = [places[str(i)]["name"] for i in profile(g.demo_session)["favorites"]]
        if not names:
            names = [p["name"] for p in list(places.values())[:3]]
            prefix = "Gợi ý mẫu gần bạn — "
        else:
            prefix = "Gợi ý mẫu từ danh sách yêu thích của bạn — "
        return jsonify(
            conversation_id=str(uuid4()),
            user_message=message,
            bot_response=prefix + ", ".join(names),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    register_main_demo(bp, sessions, places, payload, lambda *args: demo_segment(*args))
    app.register_blueprint(bp)
    return lambda: bool(places)
