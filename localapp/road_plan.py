"""Exact open itineraries over a directed, locally computed road distance matrix."""

from itertools import permutations, pairwise
from math import inf, isfinite
from time import monotonic

import requests
from core.itinerary import valid_segment
from core.providers import ProviderError, attempt
from core.search import calculate_haversine_distance

# Only the isolated Compose service is allowed. No public router or proxy fallback.
ROUTER = "http://roads:5000"
SNAP_METERS = 120


def shortest_open_path(matrix):
    """Node 0 is fixed (GPS or first selected restaurant). End anywhere."""
    size = len(matrix)
    if not 2 <= size <= 6 or any(len(row) != size for row in matrix):
        raise ValueError("Expected 2 to 6 points")
    best, best_cost = None, inf
    # At most 5! = 120 candidates. Input order breaks exact ties deterministically.
    for tail in permutations(range(1, size)):
        path = (0, *tail)
        cost = sum(matrix[i][j] for i, j in pairwise(path))
        if cost < best_cost:
            best, best_cost = path, cost
    return best


def geographic_path(points):
    return shortest_open_path(
        [[calculate_haversine_distance(*src, *dst) for dst in points] for src in points]
    )


def _finite_distance(value):
    return type(value) in (int, float) and isfinite(value) and 0 <= value <= 50_000_000


def _query(http, operation, points, deadline, **options):
    seconds = deadline - monotonic()
    if seconds < 0.05:
        raise ProviderError("timeout", 504)
    locations = ";".join(f"{lon:.7f},{lat:.7f}" for lat, lon in points)
    response = http.get(
        f"{ROUTER}/{operation}/v1/driving/{locations}",
        params={
            **options,
            "generate_hints": "false",
            "radiuses": ";".join([str(SNAP_METERS)] * len(points)),
        },
        timeout=(min(seconds, 0.6), seconds),
        allow_redirects=False,
    )
    if response.status_code == 400 and response.json().get("code") in (
        "NoSegment", "NoTable", "NoRoute"
    ):
        raise ProviderError("outside")
    if response.status_code != 200:
        raise ProviderError("unavailable")
    result = response.json()
    if result.get("code") != "Ok":
        raise ProviderError("unavailable")
    return result


def read_matrix(result, size):
    for key in ("sources", "destinations"):
        nodes = result[key]
        if len(nodes) != size or any(
            not _finite_distance(p["distance"]) or p["distance"] > SNAP_METERS
            for p in nodes
        ):
            raise ProviderError("unavailable")
    rows = result["distances"]
    if len(rows) != size or any(len(row) != size for row in rows):
        raise ProviderError("invalid")
    # OSRM null means unreachable. In particular, never substitute a straight
    # distance across a river, one-way street, or disconnected component.
    matrix = []
    for row in rows:
        if any(d is not None and not _finite_distance(d) for d in row):
            raise ProviderError("invalid")
        matrix.append([inf if d is None else round(d * 10) for d in row])
    return matrix


def read_legs(result, costs):
    route = result["routes"][0]
    if route.get("weight_name") != "distance" or len(route["legs"]) != len(costs):
        raise ProviderError("invalid")
    parts = []
    for leg, cost in zip(route["legs"], costs):
        meters = leg["distance"]
        if not _finite_distance(meters) or abs(meters - cost / 10) > 2:
            raise ProviderError("invalid")
        line = []
        for step in leg["steps"]:
            geometry = step["geometry"]
            if geometry["type"] != "LineString":
                raise ProviderError("invalid")
            coords = [
                dict(latitude=lat, longitude=lon)
                for lon, lat in geometry["coordinates"]
            ]
            if not coords or (line and line[-1] != coords[0]):
                raise ProviderError("invalid")
            line.extend(coords[1:] if line else coords)
        if not valid_segment(line) or (parts and parts[-1][0][-1] != line[0]):
            raise ProviderError("invalid")
        parts.append((line, round(meters)))
    return parts


def local_plan(points, preserve, seconds=4.5):
    deadline = monotonic() + seconds

    def calculate():
        with requests.Session() as http:
            http.trust_env = False
            table = _query(http, "table", points, deadline, annotations="distance")
            matrix = read_matrix(table, len(points))
            path = tuple(range(len(points))) if preserve else shortest_open_path(matrix)
            if not path:
                raise ProviderError("outside")
            costs = [matrix[i][j] for i, j in pairwise(path)]
            if not all(map(isfinite, costs)):
                raise ProviderError("outside")
            try:
                directions = _query(
                    http,
                    "route",
                    [points[i] for i in path],
                    deadline,
                    geometries="geojson",
                    overview="false",
                    steps="true",
                    continue_straight="false",
                )
                return path, read_legs(directions, costs)
            except (
                ProviderError,
                requests.RequestException,
                TypeError,
                ValueError,
                IndexError,
                KeyError,
                AttributeError,
            ):
                # A valid road order remains useful even when the line cannot be drawn.
                return path, []

    return attempt("osrm", calculate, seconds)
