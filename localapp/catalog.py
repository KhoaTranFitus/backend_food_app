"""Single source for the original Home, details, favorites and map."""

from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import json
import math
import re

from flask import g, jsonify, request
from core.search import calculate_haversine_distance, normalize_text
from .store import database, payload, text, Problem, LOCK

CATEGORIES = {"mon man": {1, 4}, "mon nuoc": {2}, "mon chay": {3}, "hai san": {5}}
COLORS = ["", "red", "blue", "green", "orange", "purple"]
N_MIN = 10  # Same prior weight as routes/food/reviews_route.py, not a review count.


def norm(value):
    return " ".join(
        re.findall(r"[a-z0-9]+", normalize_text(str(value).lower().replace("đ", "d")))
    )


def position(data):
    lat, lon = data.get("lat"), data.get("lon")
    if lat is None and lon is None:
        return None
    if any(
        type(x) not in (int, float) or not -lim <= x <= lim
        for x, lim in ((lat, 90), (lon, 180))
    ):
        raise Problem("Tọa độ không hợp lệ.")
    return lat, lon


def number(data, key, default, low, high):
    val = data.get(key)
    if val is None:
        return default
    if type(val) not in (int, float) or not low <= val <= high:
        raise Problem("Bộ lọc không hợp lệ.")
    return val


def page(data):
    start = data.get("offset", 0)
    limit = data.get("limit", 60)
    if (
        type(start) is not int
        or not 0 <= start <= 10000
        or type(limit) is not int
        or not 1 <= limit <= 100
    ):
        raise Problem("Trang không hợp lệ.")
    return start, limit


def ratings():
    rows = database("reviews") or {}
    values = defaultdict(list)
    for item in rows.values():
        values[item["target_id"]].append(item["rating"])
    return rows, values


class Catalog:
    def __init__(self, root):
        def load(name):
            return json.loads((root / (name + ".json")).read_text(encoding="utf-8-sig"))

        self.categories = load("categories")
        self.places = {}
        self.menus = defaultdict(list)
        for row in load("restaurants"):
            rid = row["id"]
            if (
                not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", rid)
                or rid in self.places
                or position(row) is None
                or row["category_id"] not in range(1, 6)
            ):
                raise ValueError("Invalid restaurant data")
            self.places[rid] = row
        for dish in load("menus"):
            if dish["restaurant_id"] not in self.places:
                raise ValueError("Unknown restaurant in menu")
            self.menus[dish["restaurant_id"]].append(dish)
        self.index = {}
        for rid, p in self.places.items():
            tags = " ".join(p.get("tags") or [])
            self.index[rid] = (
                norm(p["name"]),
                norm(p["address"] + " " + tags),
                norm(" ".join(item["dish_name"] for item in self.menus.get(rid, []))),
            )
        if not self.places:
            raise ValueError("Empty catalog")

    def get(self, rid):
        if not isinstance(rid, str) or rid not in self.places:
            raise Problem("Không tìm thấy quán.", 404)
        return self.places[rid]

    def rating(self, rid, values):
        scores = values.get(rid, [])
        return round(
            (self.get(rid)["rating"] * N_MIN + sum(scores)) / (N_MIN + len(scores)), 1
        )

    def card(self, rid, values):
        p = self.get(rid)
        item = {
            key: p[key]
            for key in (
                "id",
                "name",
                "lat",
                "lon",
                "category_id",
                "price_range",
                "address",
                "open_hours",
                "image_url",
            )
        }
        return dict(
            item,
            position={"lat": p["lat"], "lon": p["lon"]},
            pinColor=COLORS[p["category_id"]],
            rating=self.rating(rid, values),
        )

    def search(self, data, values, *, markers=False):
        query = norm(text(data, "query", 128, False))
        province = norm(text(data, "province", 64, False))
        if province == "near me":
            province = ""
        origin = position(data)
        if markers and not origin:
            raise Problem("Chọn vùng cần tìm.")
        radius = (
            number(data, "radius", 2, 0.01, 100) if markers else (5 if query else 2)
        )
        categories = data.get("categories", [1, 2, 3, 4, 5])
        if not isinstance(categories, list) or any(
            type(c) is not int or c not in range(1, 6) for c in categories
        ):
            raise Problem("Danh mục không hợp lệ.")
        low = number(data, "min_rating", 0, 0, 5)
        high = number(data, "max_rating", 5, 0, 5)
        min_price = number(data, "min_price", 0, 0, 1e9)
        max_price = number(data, "max_price", 1e9, 0, 1e9)
        if low > high or min_price > max_price:
            raise Problem("Khoảng lọc không hợp lệ.")
        matches = []
        for rid, (name, location, menu) in self.index.items():
            p = self.places[rid]
            if (
                p["category_id"] not in categories
                or province
                and province not in location
            ):
                continue
            score = 0
            if query:
                if query in name:
                    score = 4
                elif query in menu:
                    score = 3
                elif query in location:
                    score = 2
                elif p["category_id"] in CATEGORIES.get(query, ()):
                    score = 1
                else:
                    continue
            distance = None
            if origin:
                distance = calculate_haversine_distance(*origin, p["lat"], p["lon"])
                if not province and distance > radius:
                    continue
            rating = self.rating(rid, values)
            if not low <= rating <= high:
                continue
            if min_price or max_price != 1e9:
                prices = [
                    int(x)
                    for x in re.findall(
                        r"\d+", p["price_range"].replace(",", "").replace(".", "")
                    )
                ]
                if not prices or min(prices) > max_price or max(prices) < min_price:
                    continue
            matches.append(
                (-score, distance if distance is not None else math.inf, -rating, rid)
            )
        matches.sort()
        offset, size = page(data)
        result = []
        for _, distance, _, rid in matches[offset : offset + size]:
            item = self.card(rid, values)
            if math.isfinite(distance):
                item["distance_km"] = item["distance"] = round(distance, 3)
            result.append(item)
        return dict(success=True, total=len(matches), places=result)


def register_catalog(bp):
    cat = Catalog(Path(__file__).resolve().parent.parent / "data")

    @bp.get("/categories")
    def categories():
        return jsonify(categories=cat.categories)

    @bp.post("/search")
    @bp.post("/map/filter")
    def search():
        return jsonify(
            cat.search(
                payload(), ratings()[1], markers=request.path.endswith("/filter")
            )
        )

    @bp.get("/restaurants")
    def restaurants():
        offset = request.args.get("offset", 0, type=int)
        size = request.args.get("limit", 60, type=int)
        result = cat.search(dict(offset=offset, limit=size), ratings()[1])
        return jsonify(restaurants=result["places"], total=result["total"])

    @bp.get("/restaurants/<rid>")
    @bp.get("/detail/<rid>")
    def detail(rid):
        return jsonify(
            restaurant=cat.card(rid, ratings()[1]), menu=cat.menus.get(rid, [])
        )

    @bp.get("/foods/restaurant/<rid>")
    def menu(rid):
        cat.get(rid)
        return jsonify(menu=cat.menus.get(rid, []))

    @bp.post("/restaurants/details-by-ids")
    def details():
        ids = payload().get("ids")
        if not isinstance(ids, list) or len(ids) > len(cat.places):
            raise Problem("Danh sách không hợp lệ.")
        values = ratings()[1]
        return jsonify(restaurants=[cat.card(rid, values) for rid in ids])

    @bp.get("/favorite/view")
    @bp.get("/chatbot/favorites-for-route")
    def saved():
        ids = database("favorites/" + g.uid) or []
        values = ratings()[1]
        return jsonify(
            user_id=g.uid,
            favorites=[cat.card(rid, values) for rid in ids],
            total=len(ids),
        )

    @bp.post("/favorite/toggle-restaurant")
    def toggle():
        body = payload()
        rid = cat.get(body.get("restaurant_id"))["id"]
        with LOCK:
            path = "favorites/" + g.uid
            ids = database(path) or []
            desired = body.get("favorite", rid not in ids)
            if type(desired) is not bool:
                raise Problem("Trạng thái không hợp lệ.")
            if desired and rid not in ids:
                ids.append(rid)
            if not desired and rid in ids:
                ids.remove(rid)
            database(path, "PUT", ids)
            return jsonify(
                favorites=ids,
                message="Đã thêm yêu thích." if desired else "Đã bỏ yêu thích.",
            )

    @bp.get("/reviews/restaurant/<rid>")
    def reviews(rid):
        cat.get(rid)
        rows, values = ratings()
        return jsonify(
            reviews=[r for r in rows.values() if r["target_id"] == rid],
            current_rating=cat.rating(rid, values),
        )

    @bp.post("/reviews")
    def add_review():
        data = payload()
        rid = cat.get(data.get("target_id"))["id"]
        score = data.get("rating")
        if (
            type(score) is not int
            or not 1 <= score <= 5
            or data.get("type", "restaurant") != "restaurant"
        ):
            raise Problem("Chọn từ 1 đến 5 sao.")
        now = datetime.now(timezone.utc)
        with LOCK:
            row = dict(
                id=uuid4().hex,
                target_id=rid,
                user_id=g.uid,
                username=database("profiles/" + g.uid + "/name"),
                comment=text(data, "comment", 500, False),
                rating=score,
                date=now.strftime("%d/%m/%Y"),
                timestamp=now.timestamp(),
            )
            database("reviews/" + row["id"], "PUT", row)
            return jsonify(
                review=dict(row, new_restaurant_rating=cat.rating(rid, ratings()[1]))
            )

    @bp.delete("/reviews/<review_id>")
    def remove(review_id):
        if not re.fullmatch("[0-9a-f]{32}", review_id):
            raise Problem("Không tìm thấy đánh giá.", 404)
        with LOCK:
            row = database("reviews/" + review_id)
            if not row or row["user_id"] != g.uid:
                raise Problem("Không thể xóa đánh giá này.", 403)
            database("reviews/" + review_id, "DELETE")
            return jsonify(
                new_restaurant_rating=cat.rating(row["target_id"], ratings()[1])
            )

    return cat
