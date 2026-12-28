"""Exercise only a loopback FoodApp demo. Do not print response bodies or headers."""
import argparse
import http.client
import json
import socket
import time


def call(port, path, payload=None, token=None, timeout=3):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    headers = {"Content-Type":"application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        conn.request("GET" if payload is None else "POST", path,
                     None if payload is None else json.dumps(payload), headers)
        res = conn.getresponse()
        if res.status != 200:
            raise RuntimeError(f"{path} HTTP {res.status}")
        return json.loads(res.read())
    finally:
        conn.close()


def check(port):
    if call(port,"/health/ready") != {"status":"ready","mode":"demo"}:
        raise RuntimeError("Not a ready demo")
    for uid, ids in (("an",[1,2,3]), ("binh",[4,5,6])):
        user = call(port,"/api/demo/login",{"account":uid})
        token = user["token"]
        if not token.startswith("demo-") or user["user"]["uid"] != uid:
            raise RuntimeError("Unexpected identity")
        found = call(port,"/api/search",{"query":"pho"},token)
        fav = call(port,"/api/chatbot/favorites-for-route",token=token)
        matches = sorted((p["id"], p["name"]) for p in found["places"])
        if matches != [(1, "Phở Mây"), (5, "Phở Gừng")] or [p["id"] for p in fav["favorites"]] != ids:
            raise RuntimeError("Search or favorite mismatch")
        result = call(port,"/api/chatbot/create-route",{"restaurant_ids":ids},token)
        if (result["total_stops"] != 3 or result["user_id"] != uid
                or [p["id"] for p in result["route"]] != ids
                or len(result["route_coordinates"]) != 5):
            raise RuntimeError("Invalid itinerary")


def idle_regression(port):
    for _ in range(3):
        with socket.create_connection(("127.0.0.1",port),timeout=2):
            time.sleep(.12)
            start = time.monotonic()
            call(port,"/health/ready",timeout=2)
            elapsed = time.monotonic() - start
            if elapsed >= 2:
                raise RuntimeError("Readiness blocked")
            check(port)
            print(f"PASS idle socket, readiness {elapsed*1000:.1f} ms and both accounts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--idle", action="store_true")
    args = parser.parse_args()
    if args.idle:
        idle_regression(args.port)
    else:
        check(args.port)
    print("PASS demo API")
