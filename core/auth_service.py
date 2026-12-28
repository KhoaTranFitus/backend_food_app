"""Live authentication only. The demo has a separate blueprint and identity store."""
from time import monotonic
from core.telemetry import dependency
import json
import os
import smtplib
from email.mime.text import MIMEText
from pathlib import Path
from threading import Lock

import firebase_admin
from firebase_admin import auth, credentials
from flask import current_app, g, request

BASE_DIR = Path(__file__).resolve().parent.parent
USERS_PATH = BASE_DIR / "data" / "users.json"
KEY_PATH = Path(os.getenv("GOOGLE_APPLICATION_CREDENTIALS") or BASE_DIR / "firebase_auth.json")
API_KEY = os.getenv("GOOGLE_API_KEY")
DB_URL = os.getenv("FIREBASE_DB_URL")
CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_APP_PASSWORD = os.getenv("SENDER_APP_PASSWORD")
_init_lock = Lock()


def check_config():
    missing = [key for key in ("GOOGLE_API_KEY", "FIREBASE_DB_URL") if not os.getenv(key)]
    if not KEY_PATH.is_file():
        missing.append("GOOGLE_APPLICATION_CREDENTIALS")
    if os.getenv("FIREBASE_AUTH_EMULATOR_HOST"):
        raise RuntimeError("Live authentication cannot use the Firebase emulator")
    if missing:
        raise RuntimeError("Missing live configuration: " + ", ".join(missing))


def connect():
    """Initialize the local SDK once. Never perform an upstream health probe."""
    with _init_lock:
        try:
            firebase_admin.get_app()
        except ValueError:
            try:
                firebase_admin.initialize_app(credentials.Certificate(str(KEY_PATH)),
                                              {"databaseURL": DB_URL})
            except Exception:
                current_app.logger.error("Firebase initialization failed")
                return False
    return True


def send_verification_email(to_email, code):
    try:
        msg = MIMEText(f"Mã xác thực của bạn là {code}")
        msg["Subject"] = "Xác thực tài khoản Food App"
        msg["From"] = SENDER_EMAIL
        msg["To"] = to_email
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
            server.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
            server.send_message(msg)
    except Exception:
        current_app.logger.error("Verification email delivery failed")


def load_users():
    if not USERS_PATH.is_file():
        return {}
    with USERS_PATH.open(encoding="utf-8") as source:
        return json.load(source)


def get_uid_from_auth_header():
    if "verified_uid" in g:
        return g.verified_uid
    parts = request.headers.get("Authorization", "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer" or parts[1].startswith("demo-"):
        raise ValueError("Invalid authorization header")
    started = monotonic()
    try:
        claims = auth.verify_id_token(parts[1], clock_skew_seconds=5)
    except auth.CertificateFetchError:
        dependency("firebase","unavailable",started)
        raise AuthUnavailable() from None
    except (auth.InvalidIdTokenError, ValueError):
        dependency("firebase","invalid_token",started)
        raise ValueError("Invalid or expired token") from None
    except Exception:
        dependency("firebase","unavailable",started)
        raise AuthUnavailable() from None
    if not isinstance(claims, dict) or not isinstance(claims.get("uid"), str) or not claims["uid"]:
        dependency("firebase","invalid_token",started)
        raise ValueError("Invalid token")
    dependency("firebase","ok",started)
    g.verified_uid = claims["uid"]
    return g.verified_uid


class AuthUnavailable(RuntimeError):
    """The SDK could not establish identity. Never grant access in this case."""
