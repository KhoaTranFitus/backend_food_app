"""Authenticated address search and routing for the local FoodApp blueprint."""

import os
from time import monotonic
from flask import current_app, g, jsonify
from core.itinerary import itinerary_response
from core.providers import ProviderError
from core.telemetry import emit, route_result
from .catalog import position, ratings
from .road_plan import geographic_path, local_plan, shortest_open_path
from .store import Problem, database, payload, text


def local_roads():
    return os.getenv("FOODAPP_LOCAL_ROADS") == "1"


def register_directions(bp, cat, trial):
    @bp.get("/features")
    def features():
        flags = {key: trial.available(key) for key in ("routing", "search", "ai")}
        if local_roads():
            flags["local_roads"] = True
        return jsonify(flags)

    @bp.post("/map/address")
    def address():
        data = payload()
        query = text(data, "query", 150)
        # Catalog.search limits a normal food query to 128 characters.
        from .catalog import norm

        needle = norm(query)
        if not needle:
            raise Problem("Hãy nhập địa chỉ hoặc tên quán.")
        results = []
        for rid, (name, _, _) in cat.index.items():
            row = cat.places[rid]
            if needle in name or needle in norm(row["address"]):
                results.append((needle != name, needle not in name, rid))
        if results:
            values = ratings()[1]
            return jsonify(
                source="catalog",
                results=[
                    dict(cat.card(rid, values), poi={"name": cat.get(rid)["name"]})
                    for _, _, rid in sorted(results)[:10]
                ],
            )
        if data.get("external") is not True:
            return jsonify(
                results=[], source="catalog", can_search=trial.available("search")
            )
        try:
            found = trial.search(query)
        except ProviderError:
            raise Problem("Tạm thời chưa tìm được địa chỉ bên ngoài.", 503) from None
        if found is None:
            raise Problem("Tìm địa chỉ bên ngoài chưa bật hoặc đã hết lượt.", 503)
        matches = []
        for item in found:
            try:
                lat, lon = position(item["position"])
                name = (
                    item.get("poi", {}).get("name")
                    or item["address"]["freeformAddress"]
                )
                if isinstance(name, str) and name.strip():
                    matches.append(
                        {
                            "position": {"lat": lat, "lon": lon},
                            "poi": {"name": name[:200]},
                        }
                    )
            except (Problem, KeyError, ValueError, AttributeError, TypeError):
                continue
        return jsonify(source="tomtom", results=matches)

    @bp.post("/get-route")
    def single():
        data = payload()

        def pair(key):
            point = position(
                {"lat": data.get(key + "_lat"), "lon": data.get(key + "_lon")}
            )
            if not point:
                raise Problem("Thiếu điểm đầu hoặc điểm đến.")
            return point

        start, end = pair("start"), pair("end")
        if all(abs(a - b) < 0.0001 for a, b in zip(start, end)):
            raise Problem("Bạn đã ở gần điểm đến.")
        # A map marker does not need to be saved. Local routing does not
        # depend on the trial budget and never fails over to a remote provider.
        offline = local_roads()
        if offline:
            try:
                _, parts = local_plan([start, end], preserve=True)
                g.road_fault = not parts
            except ProviderError as error:
                g.road_fault = error.outcome != "outside"
                parts = []
        else:
            parts = trial.route([start, end], data.get("external") is True, 4.5)
        line = parts[0][0] if parts else []
        source = ("osrm" if offline else "tomtom") if line else "none"
        route_result("complete" if line else "unavailable", int(not line))
        emit("directions", provider=source, stops=1, has_origin=True)
        return jsonify(
            success=bool(line),
            route_source=source,
            coordinates=line,
            total_points=len(line),
            message="" if line else "Đã đánh dấu điểm đến. Chưa có dữ liệu đường phố.",
        )

    @bp.post("/chatbot/create-route")
    def plan():
        data = payload()
        ids = data.get("restaurant_ids")
        if (
            not isinstance(ids, list)
            or not 2 <= len(ids) <= 5
            or any(not isinstance(i, str) for i in ids)
            or len(set(ids)) != len(ids)
        ):
            raise Problem("Chọn từ 2 đến 5 quán khác nhau.")
        saved = set(database("favorites/" + g.uid) or [])
        if not set(ids).issubset(saved):
            raise Problem("Chỉ chọn các quán trong danh sách yêu thích của bạn.", 403)
        origin = data.get("user_location")
        if origin is not None and (
            not isinstance(origin, dict) or position(origin) is None
        ):
            raise Problem("Điểm xuất phát không hợp lệ.")
        values = ratings()[1]
        places = {rid: cat.card(rid, values) for rid in ids}
        preserve = data.get("preserve_order") is True
        offset = int(origin is not None)
        points = ([position(origin)] if offset else []) + [
            position(places[rid]) for rid in ids
        ]
        # A separate affirmative choice on the phone is required to use the
        # external matrix. Never send coordinates automatically on OSRM failure.
        matrix_requested = (
            data.get("external") is True and data.get("matrix") is True and not preserve
        )
        offline = local_roads() and not matrix_requested
        path, parts = None, []
        deadline = monotonic() + 4.5
        if matrix_requested:
            matrix = trial.matrix(points, deadline - monotonic())
            if matrix is not None:
                path = shortest_open_path(matrix)
        elif offline:
            try:
                path, parts = local_plan(points, preserve)
                g.road_fault = not parts
            except ProviderError as error:
                g.road_fault = error.outcome != "outside"
        if path is None:
            path = tuple(range(len(points))) if preserve else geographic_path(points)
            ordering = "geographic_tsp"
        else:
            ordering = "tomtom_tsp" if matrix_requested else "road_tsp"
        if preserve:
            ordering = "preserved"
        ordered_ids = [ids[i - offset] for i in path[offset:]]
        external = (
            not offline
            and data.get("external") is True
            and (not matrix_requested or ordering == "tomtom_tsp")
        )
        offer_matrix = (
            offline
            and not preserve
            and ordering == "geographic_tsp"
            and trial.available("matrix")
            and trial.available("routing")
        )
        source = "osrm" if parts else ("tomtom" if external else "none")

        def route_all(waypoints, seconds):
            if offline:
                return parts
            if not external:
                return []
            return trial.route(
                waypoints,
                True,
                min(seconds, deadline - monotonic()),
                fastest=matrix_requested,
            )

        response = itinerary_response(
            g.uid,
            dict(data, restaurant_ids=ordered_ids),
            places,
            route_all=route_all,
            ordered=True,
            v2=True,
            ordering=ordering,
            route_source=source,
            offer_matrix=offer_matrix,
        )
        actual_source = source if g.get("route_status") == "complete" else "none"
        current_app.extensions["telemetry"].plans.labels(ordering, actual_source).inc()
        emit(
            "itinerary",
            stops=len(ids),
            has_origin=origin is not None,
            ordering=ordering,
            provider=actual_source,
        )
        return response
