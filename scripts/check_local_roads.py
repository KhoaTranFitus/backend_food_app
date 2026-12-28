import time
from itertools import permutations
import check_local as qa


def main():
    _, _, token = qa.create("Road QA")

    def api(name, data=None):
        return qa.call(name, data, token=token)

    added = []
    try:
        assert api("features").get("local_roads") is True
        names = [
            "ĂN VẶT Bột’s Food",
            "Trạm Hầm Quận 3",
            "Jollibee Tô Hiến Thành",
            "Haidilao Van Hanh Mall",
            "Haidilao Huoguo 海底捞火锅 Hung Vuong Plaza",
        ]
        gps = {"lat": 10.7766, "lon": 106.7009}
        for name in names:
            rows = api("map/address", dict(query=name, external=False))["results"]
            place = next(p for p in rows if p["name"] == name)
            if not added:
                assert not api("chatbot/favorites-for-route")["favorites"]
                def directions(origin):
                    return api("get-route", dict(
                        start_lat=origin["lat"], start_lon=origin["lon"],
                        end_lat=place["lat"], end_lon=place["lon"], external=False,
                    ))

                single = directions(gps)
                assert single["success"] and single["route_source"] == "osrm"
                assert len(single["coordinates"]) == single["total_points"] >= 2
                outside = directions(dict(lat=21.028, lon=105.834))
                assert not outside["success"] and not outside["coordinates"]
                assert outside["route_source"] == "none"
                print("PASS single unsaved pin via OSRM and outside coverage", flush=True)
            api(
                "favorite/toggle-restaurant",
                dict(restaurant_id=place["id"], favorite=True),
            )
            added.append(place["id"])

        def plan(indices, start=None, preserve=False):
            ids = [added[i - 1] for i in indices]
            before = time.monotonic()
            r = api(
                "chatbot/create-route",
                dict(
                    restaurant_ids=ids,
                    user_location=start,
                    external=False,
                    preserve_order=preserve,
                ),
            )
            visited = [added.index(x["id"]) + 1 for x in r["route"]]
            print(
                "GPS sample" if start else "First selected",
                list(indices),
                "->",
                visited,
                r.get("ordering"),
                r.get("route_source"),
                r["route_status"],
                r.get("road_distance_m"),
                "m",
                r["total_segments"],
                "legs",
                len(r["route_coordinates"]),
                "points",
                round(time.monotonic() - before, 2),
                "s",
                flush=True,
            )
            assert r["has_origin"] == (start is not None) and r[
                "total_segments"
            ] == len(ids) - int(start is None)
            assert set(ids) == {p["id"] for p in r["route"]}
            if preserve:
                assert visited == list(indices)
            return r

        base = plan([1, 2, 3])
        assert base["route_source"] == "osrm" and base["route_status"] == "complete"
        assert (
            base["route"][0]["id"] == added[0]
            and base["route"][0]["road_distance_m"] == 0
        )
        gpsroute = plan([3, 1, 2], gps)
        assert (
            gpsroute["route_status"] == "complete"
            and gpsroute["ordering"] == "road_tsp"
        )
        alternatives = [plan(order, gps, True) for order in permutations((1, 2, 3))]
        assert all(r["route_status"] == "complete" for r in alternatives)
        assert (
            gpsroute["road_distance_m"]
            <= min(r["road_distance_m"] for r in alternatives) + 1
        )
        print("All six visit orders checked", flush=True)
        bigger = plan([1, 2, 3, 4, 5], gps)
        assert bigger["route_status"] == "complete"
        outside = plan([2, 1, 3], dict(lat=21.028, lon=105.834))
        assert (
            outside["ordering"] == "geographic_tsp" and not outside["route_coordinates"]
        )
        print("PASS local route matrix and fallback", flush=True)
    finally:
        for rid in added:
            api("favorite/toggle-restaurant", dict(restaurant_id=rid, favorite=False))
        api("logout", {})


if __name__ == "__main__":
    main()
