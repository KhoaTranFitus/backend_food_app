"""Test identities only. The device receives an opaque session, never an emulator JWT."""

import base64
import binascii
from collections import OrderedDict
from email.message import EmailMessage
from hashlib import sha256
import re
import secrets
import smtplib
from time import time

from flask import request, g, jsonify

from .store import database, identity, payload, text, Problem, LOCK

OTP_SECONDS = 300
SESSION_SECONDS = 86400
PUBLIC = {
    "local.register",
    "local.login",
    "local.forgot",
    "local.verify",
    "local.reset",
}


def email(data, key="email"):
    address = text(data, key, 120).lower()
    if not re.fullmatch(r"[a-z0-9_+.-]+@[a-z0-9.-]+\.[a-z]{2,}", address):
        raise Problem("Email không hợp lệ.")
    return address


def password(data, key="password"):
    value = data.get(key)
    if not isinstance(value, str) or not 6 <= len(value) <= 128 or not value.strip():
        raise Problem("Mật khẩu cần từ 6 đến 128 ký tự.")
    return value


def lookup(address):
    users = identity("lookup", admin=True, email=[address]).get("users") or []
    return users[0] if users else None


def sign_in(address, secret):
    return identity(
        "signInWithPassword", email=address, password=secret, returnSecureToken=True
    )


def profile(uid):
    row = database("profiles/" + uid)
    if not row:
        raise Problem("Phiên không hợp lệ.", 401)
    return dict(
        uid=uid,
        name=row["name"],
        email=row["email"],
        avatar_url=row.get("avatar_url"),
        favorites=database("favorites/" + uid) or [],
    )


def avatar(value):
    if not value:
        return ""
    if not isinstance(value, str) or len(value) > 1500000:
        raise Problem("Ảnh quá lớn.")
    match = re.fullmatch(r"data:image/(jpeg|png);base64,([A-Za-z0-9+/]+=*)", value)
    if not match:
        raise Problem("Ảnh không hợp lệ.")
    try:
        image = base64.b64decode(match[2], validate=True)
    except binascii.Error:
        raise Problem("Ảnh không hợp lệ.") from None
    if image.startswith(b"\xff\xd8\xff") and image.endswith(b"\xff\xd9"):
        fmt = "jpeg"
    elif image.startswith(b"\x89PNG\r\n\x1a\n") and image.endswith(
        b"IEND\xaeB\x60\x82"
    ):
        fmt = "png"
    else:
        raise Problem("Vui lòng chọn ảnh JPEG hoặc PNG.")
    return "data:image/" + fmt + ";base64," + match[2]


def send(address, code, purpose):
    msg = EmailMessage()
    msg["From"] = "foodapp@demo.test"
    msg["To"] = address
    msg["Subject"] = "FoodApp local - " + purpose
    msg.set_content(f"FoodApp OTP: {code}\nExpires in 5 minutes.")
    try:
        with smtplib.SMTP("mailpit", 1025, timeout=4) as mail:
            mail.send_message(msg)
    except (OSError, smtplib.SMTPException):
        raise Problem("Chưa gửi được mã đến Mailpit. Vui lòng thử lại.", 503) from None


class Codes:
    def __init__(self):
        self.pending = OrderedDict()

    def issue(self, address, uid, purpose):
        key = (address, purpose)
        now = time()
        if self.pending.get(key, {}).get("sent", 0) > now - 30:
            raise Problem("Vui lòng đợi 30 giây trước khi yêu cầu mã mới.", 429)
        code = f"{secrets.randbelow(1000000):06d}"
        send(address, code, purpose)
        if len(self.pending) >= 200:
            self.pending.popitem(last=False)
        self.pending[key] = dict(uid=uid, code=code, sent=now, tries=5)

    def consume(self, address, purpose, value, uid=None):
        key = (address, purpose)
        row = self.pending.get(key)
        if not row or row["sent"] + OTP_SECONDS < time() or (uid and uid != row["uid"]):
            raise Problem("Mã không đúng hoặc đã hết hạn.")
        row["tries"] -= 1
        if not re.fullmatch("[0-9]{6}", value) or not secrets.compare_digest(
            row["code"], value
        ):
            if row["tries"] <= 0:
                self.pending.pop(key, None)
            raise Problem("Mã không đúng hoặc đã hết hạn.")
        self.pending.pop(key)
        return row["uid"]

    def invalidate(self, uid):
        for key, row in list(self.pending.items()):
            if row["uid"] == uid:
                del self.pending[key]


def authenticate():
    header = request.headers.get("Authorization", "")
    if not re.fullmatch(r"Bearer local-[a-zA-Z0-9_-]{43}", header):
        raise Problem("Vui lòng đăng nhập lại.", 401)
    key = sha256(header[7:].encode()).hexdigest()
    session = database("sessions/" + key)
    if (
        not session
        or session["expires"] <= time()
        or database("active/" + session["uid"]) != key
    ):
        raise Problem("Phiên đã hết hạn. Vui lòng đăng nhập lại.", 401)
    g.uid = session["uid"]
    g.session = key
    return g.uid


def revoke(uid):
    previous = database("active/" + uid)
    if previous:
        database("active/" + uid, "DELETE")
        database("sessions/" + previous, "DELETE")


def register_accounts(bp):
    codes = Codes()
    # Bound unauthenticated attempts per local instance.
    attempts = []

    @bp.before_request
    def guard():
        if request.endpoint not in PUBLIC:
            authenticate()
        else:
            with LOCK:
                attempts[:] = [t for t in attempts if t > time() - 60]
                if len(attempts) >= 60:
                    raise Problem("Vui lòng thử lại sau.", 429)
                attempts.append(time())

    @bp.post("/register")
    def register():
        data = payload()
        address = email(data)
        name = text(data, "name", 70)
        secret = password(data)
        with LOCK:
            user = lookup(address)
            if user:
                if user.get("emailVerified"):
                    raise Problem("Email đã được đăng ký.", 409)
                uid = sign_in(address, secret)["localId"]
            else:
                uid = identity(
                    "signUp", email=address, password=secret, returnSecureToken=True
                )["localId"]
            database("profiles/" + uid, "PUT", dict(name=name, email=address))
            codes.issue(address, uid, "register")
        return jsonify(message="Đã gửi mã xác thực đến Mailpit.")

    @bp.post("/login")
    def login():
        data = payload()
        address = email(data)
        with LOCK:
            uid = sign_in(address, password(data))["localId"]
            user = lookup(address)
            if not user or user["localId"] != uid or not user.get("emailVerified"):
                raise Problem("Email chưa được xác thực. Hãy kiểm tra Mailpit.", 403)
            result = profile(uid)
            token = "local-" + secrets.token_urlsafe(32)
            key = sha256(token.encode()).hexdigest()
            revoke(uid)
            database(
                "sessions/" + key,
                "PUT",
                dict(uid=uid, expires=time() + SESSION_SECONDS),
            )
            database("active/" + uid, "PUT", key)
        return jsonify(token=token, user=result)

    @bp.post("/logout")
    def logout():
        with LOCK:
            if database("active/" + g.uid) == g.session:
                revoke(g.uid)
            codes.invalidate(g.uid)
        return jsonify(success=True)

    @bp.get("/profile")
    def get_profile():
        return jsonify(user=profile(g.uid))

    @bp.post("/forgot-password")
    def forgot():
        address = email(payload())
        with LOCK:
            row = lookup(address)
            if row and row.get("emailVerified"):
                codes.issue(address, row["localId"], "reset")
        return jsonify(message="Kiểm tra Mailpit nếu email đã đăng ký.")

    @bp.post("/verify")
    def verify():
        data = payload()
        address = email(data)
        purpose = data.get("purpose", "register")
        if purpose not in ("register", "reset", "email"):
            raise Problem("Yêu cầu không hợp lệ.")
        with LOCK:
            current = authenticate() if purpose == "email" else None
            uid = codes.consume(address, purpose, text(data, "code", 6), current)
            if purpose == "reset":
                # Issue a separate single-use reset ticket. The OTP is already spent.
                ticket = secrets.token_urlsafe(32)
                codes.pending[address, "ticket"] = dict(
                    uid=uid, code=ticket, sent=time(), tries=1
                )
                return jsonify(reset_ticket=ticket)
            if purpose == "register":
                row = lookup(address)
                if not row or row["localId"] != uid:
                    raise Problem("Tài khoản không hợp lệ.")
            identity(
                "update", admin=True, localId=uid, email=address, emailVerified=True
            )
            database("profiles/" + uid, "PATCH", {"email": address})
            codes.invalidate(uid)
        return jsonify(success=True)

    @bp.post("/change-password")
    def reset():
        data = payload()
        address = email(data)
        secret = password(data, "new_password")
        with LOCK:
            grant = codes.pending.get((address, "ticket"))
            ticket = text(data, "code", 60)
            if (
                not grant
                or grant["sent"] + 300 < time()
                or not ticket.isascii()
                or not secrets.compare_digest(grant["code"], ticket)
            ):
                raise Problem("Phiên đặt lại mật khẩu không hợp lệ.")
            uid = grant["uid"]
            codes.invalidate(uid)
            revoke(uid)
            identity("update", admin=True, localId=uid, password=secret)
        return jsonify(success=True)

    @bp.post("/user/update-profile")
    def update_profile():
        data = payload()
        with LOCK:
            patch = {"name": text(data, "name", 70)}
            if "avatar_url" in data:
                patch["avatar_url"] = avatar(data["avatar_url"])
            database("profiles/" + g.uid, "PATCH", patch)
            return jsonify(user=profile(g.uid))

    @bp.post("/user/update-password")
    def change_password():
        data = payload()
        with LOCK:
            account = profile(g.uid)
            sign_in(account["email"], password(data, "old_password"))
            identity(
                "update",
                admin=True,
                localId=g.uid,
                password=password(data, "new_password"),
            )
            codes.invalidate(g.uid)
        return jsonify(success=True)

    @bp.post("/user/update-email")
    def change_email():
        data = payload()
        address = email(data, "new_email")
        with LOCK:
            account = profile(g.uid)
            sign_in(account["email"], password(data))
            if lookup(address):
                raise Problem("Email đã được sử dụng.", 409)
            codes.issue(address, g.uid, "email")
        return jsonify(success=True)
