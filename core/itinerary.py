"""Shared route planner for the mobile route picker and the offline demo."""

from datetime import datetime, timezone
from math import isfinite

from time import monotonic
from flask import g, has_request_context, jsonify, request
from core.search import calculate_haversine_distance
from core.telemetry import route_result


def valid_segment(points):
    return (
        isinstance(points, list)
        and len(points) >= 2
        and all(
            isinstance(p, dict)
            and all(
                type(p.get(k)) in (int, float) and -limit <= p[k] <= limit
                for k, limit in (("latitude", 90), ("longitude", 180))
            )
            for p in points
        )
    )


def card(place):
    return {
        "id": place["id"],
        "name": place["name"],
        "address": place.get("address"),
        "rating": place.get("rating"),
        "image_url": place.get("image_url"),
        "coordinates": {"lat": place["lat"], "lon": place["lon"]},
    }


def favorites_response(uid, places):
    return jsonify(
        user_id=uid, favorites=[card(place) for place in places], total=len(places)
    )


def point(place):
    if any(isinstance(place[key], bool) for key in ("lat", "lon")):
        raise ValueError
    lat, lon = float(place["lat"]), float(place["lon"])
    if not (isfinite(lat) and isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180):
        raise ValueError
    return lat, lon


def nearest_stops(places, origin, *, ordered=False):
    """Greedy nearest unvisited stop, using full precision and stable selection ties."""
    remaining = list(places)
    current = origin if origin is not None else point(remaining[0])
    while remaining:

        def distance(place):
            return calculate_haversine_distance(*current, *point(place))

        # Without GPS, the explicitly selected first restaurant is the start.
        chosen = remaining[0] if ordered else min(remaining, key=distance)
        remaining.remove(chosen)
        km = distance(chosen)
        current = point(chosen)
        yield chosen, current, km


def itinerary_response(
    uid,
    data,
    restaurants,
    segment=None,
    *,
    ordered=False,
    v2=False,
    route_all=None,
    ordering=None,
    route_source=None,
    offer_matrix=False,
):
    if not isinstance(data, dict):
        return jsonify(error="Expected a JSON object"), 400
    ids = data.get("restaurant_ids")
    if not isinstance(ids, list) or len(ids) < 2:
        return jsonify(error="Vui lòng chọn ít nhất 2 quán để tạo lộ trình"), 400
    remaining = [restaurants.get(str(key).strip()) for key in ids]
    if None in remaining:
        return jsonify(error="Không tìm thấy thông tin nhà hàng"), 404
    previous = data.get("user_location")
    try:
        origin = point(previous) if previous is not None else None
        for item in remaining:
            point(item)
    except (KeyError, TypeError, ValueError, OverflowError):
        return jsonify(error="Invalid coordinates"), 400

    stops, coordinates = [], []
    waypoints = [origin] if origin is not None else []
    total = 0.0
    for place, target, km in nearest_stops(remaining, origin, ordered=ordered):
        stops.append(
            dict(card(place), order=len(stops) + 1, distance_from_previous=round(km, 2))
        )
        waypoints.append(target)
        total += km

    legs = len(waypoints) - 1
    missing = 0
    deadline = monotonic() + 4.5
    if has_request_context():
        g.route_deadline = deadline
        g.route_retried = False

    # Both the local and external routers can supply a continuous set of legs.
    # The demo and original provider still return one segment at a time.
    parts = route_all(waypoints, deadline - monotonic()) if route_all else None
    lengths = []
    for index, (start, end) in enumerate(zip(waypoints, waypoints[1:])):
        meters = None
        if monotonic() >= deadline:
            if has_request_context():
                g.skipped = g.get("skipped", 0) + 1
            points = []
        elif route_all:
            points, meters = (
                parts[index] if parts and len(parts) == legs else ([], None)
            )
        else:
            points = segment(*start, *end)
        if monotonic() >= deadline or not valid_segment(points):
            missing += 1
            continue
        if missing:
            continue
        if coordinates and points[0] != coordinates[-1]:
            # Never bridge a gap in the supplied road with a straight line.
            if route_all:
                missing += 1
                continue
        coordinates.extend(
            points[1:] if coordinates and points[0] == coordinates[-1] else points
        )
        if meters is not None:
            lengths.append(meters)

    status = (
        "complete" if not missing else ("unavailable" if missing == legs else "partial")
    )
    route_result(status, missing)
    result = dict(
        user_id=uid,
        route=stops,
        total_stops=len(stops),
        total_distance_km=round(total, 2),
        route_coordinates=[] if missing else coordinates,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    if v2 or (
        has_request_context() and request.headers.get("X-FoodApp-Contract") == "2"
    ):
        result.update(
            route_status=status,
            missing_segments=missing,
            total_segments=legs,
            has_origin=previous is not None,
            distance_estimated=True,
        )
        if offer_matrix:
            result["can_request_matrix"] = True
        if ordering is not None:
            result.update(
                ordering=ordering, route_source=route_source if not missing else "none"
            )
        if not missing and len(lengths) == legs:
            # Keep v2 geographic estimates intact for older builds.
            if origin is None:
                lengths.insert(0, 0)
            for stop, meters in zip(stops, lengths):
                stop["road_distance_m"] = meters
            result["road_distance_m"] = sum(lengths)
    elif missing:
        return jsonify(error="Route temporarily unavailable"), 503
    return jsonify(result)
