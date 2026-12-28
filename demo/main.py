"""State and extra routes for the original screens in offline mode only."""

from collections import OrderedDict
from datetime import datetime, timezone
from secrets import token_urlsafe
from threading import RLock
from time import monotonic
from uuid import uuid4

from flask import g, jsonify, request

from core.itinerary import point, valid_segment
from core.search import calculate_haversine_distance, search_algorithm

MENU = {
    "1": ("Phở bò", 45000),
    "2": ("Bánh mì thịt", 25000),
    "3": ("Cơm gà", 40000),
    "4": ("Bún chay", 30000),
    "5": ("Phở gà", 40000),
    "6": ("Cơm tấm sườn", 45000),
}


class Sessions:
    """One demo worker. A new login has a private copy, even for the same alias."""

    def __init__(self):
        self.entries = OrderedDict()
        self.lock = RLock()

    def create(self, uid, user):
        name, ids = user
        token = "demo-" + token_urlsafe(24)
        with self.lock:
            if len(self.entries) >= 100:
                self.entries.popitem(last=False)
            self.entries[token] = dict(
                uid=uid,
                name=name,
                ids=list(ids),
                reviews={},
                expires=monotonic() + 3600,
            )
        return token

    def lookup(self, token):
        with self.lock:
            session = self.entries.get(token)
            if session and session["expires"] <= monotonic():
                self.entries.pop(token)
                return None
            return session

    def drop(self, token):
        with self.lock:
            self.entries.pop(token, None)


def profile(session):
    return dict(
        uid=session["uid"], name=session["name"], favorites=list(session["ids"])
    )


def menu(place):
    name, price = MENU[str(place["id"])]
    return [
        dict(id=place["id"], dish_name=name, price=price, description="Thực đơn mẫu")
    ]


def location(data):
    lat, lon = data.get("lat"), data.get("lon")
    if not all(type(x) in (int, float) for x in (lat, lon)):
        raise ValueError
    return point(data)


def register_main_demo(bp, sessions, places, payload, segment):
    def item(place):
        return dict(
            place,
            id=str(place["id"]),
            position={"lat": place["lat"], "lon": place["lon"]},
            price_range=f"{MENU[str(place['id'])][1]:,} đ",
        )

    @bp.post("/demo/logout")
    def logout():
        sessions.drop(g.demo_token)
        return jsonify(success=True)

    @bp.get("/restaurants")
    def restaurants():
        return jsonify(restaurants=[item(p) for p in places.values()])

    @bp.post("/restaurants/details-by-ids")
    def details():
        ids = payload().get("ids")
        if (
            not isinstance(ids, list)
            or len(ids) > len(places)
            or any(str(i) not in places for i in ids)
        ):
            return jsonify(error="Invalid restaurant selection"), 400
        return jsonify(restaurants=[item(places[str(i)]) for i in ids])

    @bp.post("/favorite/toggle-restaurant")
    def toggle():
        p = places.get(str(payload().get("restaurant_id")))
        if not p:
            return jsonify(error="Unknown restaurant"), 404
        with sessions.lock:
            ids = g.demo_session["ids"]
            remove = p["id"] in ids
            if remove:
                ids.remove(p["id"])
            else:
                ids.append(p["id"])
            return jsonify(
                favorites=list(ids),
                message=("Đã bỏ yêu thích." if remove else "Đã thêm yêu thích."),
            )

    @bp.get("/foods/restaurant/<rid>")
    def foods(rid):
        if rid not in places:
            return jsonify(error="Unknown restaurant"), 404
        return jsonify(menu=menu(places[rid]))

    @bp.post("/map/filter")
    def markers():
        data = payload()
        categories = data.get("categories", [1, 2, 3, 4, 5])
        radius = data.get("radius", 2)
        try:
            start = location(data)
            if (
                not isinstance(categories, list)
                or any(type(i) is not int or not 1 <= i <= 5 for i in categories)
                or type(radius) not in (int, float)
                or not 0 < radius <= 100
            ):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            return jsonify(error="Invalid map filter"), 400
        results = []
        for place in places.values():
            dist = calculate_haversine_distance(*start, *point(place))
            if dist <= radius and place["category_id"] in categories:
                results.append(dict(item(place), distance=round(dist, 2)))
        return jsonify(success=True, places=results)

    @bp.post("/map/address")
    def address():
        query = payload().get("query")
        if not isinstance(query, str):
            return jsonify(error="Invalid query"), 400
        found = search_algorithm(query, list(places.values()), {}, places)
        return jsonify(results=[dict(item(p), poi={"name": p["name"]}) for p in found])

    @bp.post("/get-route")
    def directions():
        data = payload()
        try:
            start = location(
                {"lat": data.get("start_lat"), "lon": data.get("start_lon")}
            )
            end = location({"lat": data.get("end_lat"), "lon": data.get("end_lon")})
        except (TypeError, ValueError, OverflowError):
            return jsonify(error="Invalid coordinates"), 400
        line = segment(*start, *end)
        if not valid_segment(line):
            return jsonify(
                success=False, coordinates=[], message="Tạm thời chưa có đường đi."
            ), 503
        return jsonify(success=True, coordinates=line)

    def rating(rid):
        scores = [
            r["rating"]
            for r in g.demo_session["reviews"].values()
            if r["target_id"] == rid
        ]
        return round((places[rid]["rating"] + sum(scores)) / (len(scores) + 1), 1)

    @bp.get("/reviews/restaurant/<rid>")
    def reviews(rid):
        if rid not in places:
            return jsonify(error="Unknown restaurant"), 404
        with sessions.lock:
            rows = [
                r for r in g.demo_session["reviews"].values() if r["target_id"] == rid
            ]
            return jsonify(reviews=rows, current_rating=rating(rid))

    @bp.post("/reviews")
    def add_review():
        data = payload()
        rid = str(data.get("target_id"))
        score = data.get("rating")
        comment = data.get("comment", "")
        if (
            rid not in places
            or type(score) is not int
            or not 1 <= score <= 5
            or not isinstance(comment, str)
            or len(comment) > 300
        ):
            return jsonify(error="Đánh giá cần 1–5 sao và tối đa 300 ký tự."), 400
        with sessions.lock:
            user = g.demo_session
            if len(user["reviews"]) >= 20:
                return jsonify(error="Đã đạt giới hạn đánh giá mẫu."), 429
            now = datetime.now(timezone.utc)
            row = dict(
                id=uuid4().hex,
                user_id=user["uid"],
                username=user["name"],
                target_id=rid,
                comment=comment,
                rating=score,
                timestamp=now.timestamp(),
                date=now.strftime("%d/%m/%Y"),
            )
            user["reviews"][row["id"]] = row
            return jsonify(review=dict(row, new_restaurant_rating=rating(rid)))

    @bp.delete("/reviews/<review_id>")
    def delete_review(review_id):
        with sessions.lock:
            row = g.demo_session["reviews"].pop(review_id, None)
            if not row:
                return jsonify(error="Unknown review"), 404
            return jsonify(new_restaurant_rating=rating(row["target_id"]))
