"""Server-only clients for the isolated demo-foodapp36 Firebase emulators."""

import re
from threading import RLock
import requests
from flask import request

# No environment-derived endpoint, remote credentials or production fallback.
AUTH = "http://firebase:9099/identitytoolkit.googleapis.com/v1/accounts:"
DB = "http://firebase:9000/"
LOCK = RLock()  # local Compose runs exactly one threaded Gunicorn worker


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message = message
        self.status = status


def payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise Problem("Dữ liệu không hợp lệ.")
    return data


def text(data, key, size, required=True):
    value = data.get(key, "")
    if (
        not isinstance(value, str)
        or len(value) > size
        or (required and not value.strip())
    ):
        raise Problem("Dữ liệu thiếu hoặc quá dài.")
    return value.strip()


def call(method, url, *, admin=False, **kwargs):
    try:
        with requests.Session() as transport:
            transport.trust_env = False
            if admin:
                transport.headers["Authorization"] = "Bearer owner"
            res = transport.request(
                method, url, timeout=(2, 5), allow_redirects=False, **kwargs
            )
            if res.status_code == 400 and url.startswith(AUTH):
                msg = res.json().get("error", {}).get("message")
                if msg == "EMAIL_EXISTS":
                    raise Problem("Email đã được sử dụng.", 409)
                if msg in (
                    "INVALID_LOGIN_CREDENTIALS",
                    "INVALID_PASSWORD",
                    "EMAIL_NOT_FOUND",
                    "USER_DISABLED",
                ):
                    raise Problem("Email hoặc mật khẩu không đúng.", 401)
                raise Problem("Không thể cập nhật thông tin xác thực.")
            if res.status_code != 200:
                raise ValueError
            return res.json()
    except (requests.RequestException, ValueError):
        raise Problem("Dịch vụ cục bộ chưa sẵn sàng.", 503) from None


def identity(action, *, admin=False, **body):
    return call("POST", AUTH + action + "?key=local-test", admin=admin, json=body)


def database(path, method="GET", data=None):
    if not re.fullmatch(r"[a-zA-Z0-9_/-]+", path):
        raise Problem("ID không hợp lệ.")
    return call(
        method,
        DB + path + ".json?ns=demo-foodapp36-default-rtdb",
        admin=True,
        json=data,
    )


def ready():
    try:
        database("health")
        identity("lookup", admin=True, email=["health@demo.test"])
        return True
    except Problem:
        return False
