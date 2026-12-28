"""Local-only A-D acceptance. Uses disposable identities and the private Mailpit inbox."""

import os
import re
import secrets
import time
from statistics import median
import requests

URL = "http://127.0.0.1:15536"
INBOX = "http://127.0.0.1:18036/api/v1"
if os.getenv("FOODAPP_ACCEPTANCE") == "1":
    URL = "http://127.0.0.1:15636"
    INBOX = "http://127.0.0.1:18136/api/v1"
http = requests.Session()
http.trust_env = False
assert http.get(URL + "/health/ready", timeout=5).json() == dict(
    mode="local", status="ready"
)
count = 0


def call(path, data=None, token="", status=200, method=None):
    global count
    headers = {"Authorization": "Bearer " + token} if token else {}
    res = http.request(
        method or ("POST" if data is not None else "GET"),
        URL + "/api/" + path,
        headers=headers,
        json=data,
        timeout=10,
        allow_redirects=False,
    )
    count += 1
    if res.status_code != status:
        raise RuntimeError((path, status, res.status_code, res.json().get("error")))
    assert re.fullmatch("[a-f0-9]{32}", res.headers["X-Request-ID"])
    return res.json()


def otp(address, purpose):
    for _ in range(20):
        for m in http.get(INBOX + "/messages", timeout=5).json()["messages"]:
            if (
                m["To"][0]["Address"] == address
                and m["Subject"] == "FoodApp local - " + purpose
            ):
                raw = http.get(INBOX + "/message/" + m["ID"], timeout=5).json()["Text"]
                return re.search(r"OTP: (\d{6})", raw)[1]
        time.sleep(0.15)
    raise RuntimeError("No test message in Mailpit")


def create(name):
    address = secrets.token_hex(7) + "@demo.test"
    secret = secrets.token_urlsafe(16)
    reg = dict(email=address, password=secret, name=name)
    call("register", reg)
    call("login", reg, status=403)
    code = otp(address, "register")
    call(
        "verify",
        dict(email=address, code=str((int(code) + 1) % 1000000).zfill(6)),
        status=400,
    )
    call("verify", dict(email=address, code=code, purpose="reset"), status=400)
    call("verify", dict(email=address, code=code))
    call("verify", dict(email=address, code=code), status=400)
    return address, secret, call("login", reg)["token"]


if __name__ == "__main__":
    a, pw, ta = create("An")
    b, _, tb = create("Bình")
    print("PASS register, verify, reject wrong/reused/cross-purpose code, login x2")
    uidb = call("profile", token=tb)["user"]["uid"]
    avatar = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
    call("user/update-profile", dict(uid=uidb, name="An 36", avatar_url=avatar), ta)
    assert call("profile", token=tb)["user"]["name"] == "Bình"
    assert call("profile", token=ta)["user"]["avatar_url"] == avatar
    new = secrets.token_hex(6) + "@demo.test"
    call("user/update-email", dict(new_email=new, password=pw), ta)
    assert call("profile", token=ta)["user"]["email"] == a
    call("verify", dict(email=new, code=otp(new, "email"), purpose="email"), ta)
    assert call("profile", token=ta)["user"]["email"] == new
    changed = secrets.token_urlsafe(14)
    call("user/update-password", dict(old_password=pw, new_password=changed), ta)
    call("login", dict(email=new, password=pw), status=401)
    ta = call("login", dict(email=new, password=changed))["token"]
    call("forgot-password", dict(email=new))
    ticket = call("verify", dict(email=new, code=otp(new, "reset"), purpose="reset"))[
        "reset_ticket"
    ]
    reset = dict(email=new, code=ticket, new_password=secrets.token_urlsafe(17))
    call("change-password", reset)
    call("change-password", reset, status=400)
    call("profile", token=ta, status=401)
    call("login", dict(email=new, password=changed), status=401)
    ta = call("login", dict(email=new, password=reset["new_password"]))["token"]
    print(
        "PASS owner checks, avatar, email verification, password change/reset and revocation"
    )
    all_ids = set()
    for offset in range(0, 1458, 100):
        items = call("restaurants?limit=100&offset=" + str(offset), token=ta)
        all_ids.update(r["id"] for r in items["restaurants"])
    assert len(all_ids) == 1458

    def search(**kwargs):
        return call("search", kwargs, ta)

    near = search(query="Haidilao", province="Ho Chi Minh")
    assert near["total"] > 0
    rid = near["places"][0]["id"]
    assert call("restaurants/" + rid, token=ta)["restaurant"]["id"] == rid
    assert search(query="pho")["total"] == search(query="phở")["total"] > 0
    assert search(query="xyz-no-such-food-abc")["total"] == 0
    p = near["places"][0]
    pos = dict(lat=p["lat"], lon=p["lon"])
    assert any(
        row["id"] == rid
        for row in call(
            "map/filter", dict(**pos, radius=2, categories=[p["category_id"]]), ta
        )["places"]
    )
    assert call("map/filter", dict(**pos, radius=2, categories=[]), ta)["total"] == 0
    assert call("foods/restaurant/" + rid, token=ta)["menu"]
    print("PASS 1458 unique IDs, menu, filters, accent search")
    body = dict(restaurant_id=rid, favorite=True)
    for i in range(2):
        assert call("favorite/toggle-restaurant", body, ta)["favorites"] == [rid]
    assert not call("profile", token=tb)["user"]["favorites"]
    assert (
        call("restaurants/details-by-ids", dict(ids=[rid]), ta)["restaurants"][0]["id"]
        == rid
    )
    review = call(
        "reviews", dict(target_id=rid, rating=4, comment="Local acceptance"), ta
    )["review"]
    assert any(
        x["id"] == review["id"]
        for x in call("reviews/restaurant/" + rid, token=tb)["reviews"]
    )
    call("reviews/" + review["id"], token=tb, status=403, method="DELETE")
    call("reviews/" + review["id"], token=ta, method="DELETE")
    call("reviews", dict(target_id=rid, rating=6), ta, status=400)
    call("logout", {}, ta)
    call("profile", token=ta, status=401)
    ta = call("login", dict(email=new, password=reset["new_password"]))["token"]
    assert call("profile", token=ta)["user"]["favorites"] == [rid]
    assert (
        call("favorite/toggle-restaurant", dict(restaurant_id=rid, favorite=False), ta)[
            "favorites"
        ]
        == []
    )
    print("PASS separate favorites, review ownership, logout and relogin")
    timings = []
    for _ in range(30):
        start = time.monotonic()
        search(query="pho", **pos)
        timings.append(round((time.monotonic() - start) * 1000, 1))
    call("logout", {}, ta)
    call("logout", {}, tb)
    print(
        "PASS",
        count,
        "API calls. Local search n=30 p50",
        median(timings),
        "p95",
        sorted(timings)[28],
        "ms",
    )
