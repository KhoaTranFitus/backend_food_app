"""No external network: prove open-path optimality and the local OSRM boundary."""

from math import inf
from random import Random

import pytest
from core.providers import ProviderError
from localapp import road_plan as rp


def test_shortest_open_path_may_skip_nearest_first():
    # The cheapest open order depends on the cost of the last hop from 3 to 2.
    matrix = [[0, 1, 2, 5], [9, 0, 1, 3], [8, 1, 0, 90], [1, 80, 1, 0]]
    assert rp.shortest_open_path(matrix) == (0, 1, 3, 2)
    matrix[3][2] = 4
    assert rp.shortest_open_path(matrix) == (0, 2, 1, 3)
    # The order changes if one mistakenly charges for returning to the origin.
    matrix[3][0] = 1000
    assert rp.shortest_open_path(matrix) == (0, 2, 1, 3)


def test_one_way_unreachable_and_stable_ties():
    assert rp.shortest_open_path([[0, inf, 4], [2, 0, inf], [1, 5, 0]]) == (0, 2, 1)
    assert rp.shortest_open_path([[0, inf, 1], [8, 0, 1], [2, inf, 0]]) is None
    assert rp.shortest_open_path([[0] * 6 for _ in range(6)]) == tuple(range(6))
    with pytest.raises(ValueError):
        rp.shortest_open_path([[0] * 7 for _ in range(7)])


@pytest.mark.parametrize("size", range(2, 7))
def test_minimum_matches_independent_subset_dynamic_programming(size):
    rng = Random(size)
    for _ in range(20):
        d = [[rng.randint(1, 9000) for j in range(size)] for i in range(size)]
        path = rp.shortest_open_path(d)
        assert path[0] == 0 and sorted(path) == list(range(size))
        costs = {(1, 0): 0}
        for mask in range(1, 1 << size, 2):
            for i in range(size):
                if (mask, i) not in costs:
                    continue
                for j in range(1, size):
                    if mask & (1 << j):
                        continue
                    key = (mask | (1 << j), j)
                    costs[key] = min(costs.get(key, inf), costs[mask, i] + d[i][j])
        optimum = min(costs[(1 << size) - 1, j] for j in range(1, size))
        assert sum(d[i][j] for i, j in zip(path, path[1:])) == optimum


@pytest.mark.parametrize("bad", [True, -1, "12", float("nan"), float("inf")])
def test_bad_matrix_cells_are_not_distances(bad):
    nodes = [dict(distance=1)] * 2
    with pytest.raises(ProviderError):
        rp.read_matrix(
            dict(sources=nodes, destinations=nodes, distances=[[0, bad], [1, 0]]), 2
        )


def test_osrm_uses_geojson_lon_lat_preserves_direction_and_checks_snap(monkeypatch):
    points = [(10, 106), (11, 107), (12, 108)]
    nodes = [dict(distance=2)] * 3
    table = dict(
        code="Ok",
        sources=nodes,
        destinations=nodes,
        distances=[[0, 5, 6], [10, 0, 80], [15, 2, 0]],
    )

    def leg(a, b, d):
        return dict(
            distance=d,
            steps=[dict(geometry=dict(type="LineString", coordinates=[a, b]))],
        )

    legs = [leg([106, 10], [108, 12], 6), leg([108, 12], [107, 11], 2)]
    calls = []

    def fake(http, url, **kw):
        calls.append(url)
        assert not http.trust_env and not kw["allow_redirects"]
        assert url.startswith("http://roads:5000/")
        data = (
            table
            if "/table/" in url
            else dict(code="Ok", routes=[dict(weight_name="distance", legs=legs)])
        )
        return type("Response", (), {"status_code": 200, "json": lambda self: data})()

    monkeypatch.setattr(rp.requests.Session, "get", fake)
    path, line = rp.local_plan(points, False)
    assert path == (0, 2, 1) and [meters for _, meters in line] == [6, 2]
    assert line[0][0][0] == dict(latitude=10, longitude=106)
    assert len(calls) == 2 and calls[1].endswith(
        "106.0000000,10.0000000;108.0000000,12.0000000;107.0000000,11.0000000"
    )
    legs[0]["distance"] = 801
    assert rp.local_plan(points, False) == ((0, 2, 1), [])
    nodes[0]["distance"] = 900
    with pytest.raises(ProviderError):
        rp.local_plan(points, False)
