"""Bound wall time including DNS or a body that keeps a read timeout alive."""

from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from time import monotonic

from requests import RequestException, Timeout
import requests

from core.telemetry import dependency


class ProviderError(Exception):
    def __init__(self, outcome, status=500):
        self.outcome, self.status = outcome, status


# Bound outstanding work even when an upstream keeps streaming past the caller deadline.
_POOL = ThreadPoolExecutor(max_workers=8)
_SLOTS = BoundedSemaphore(8)


def attempt(provider, work, seconds):
    started = monotonic()
    if not _SLOTS.acquire(blocking=False):
        raise ProviderError("busy", 503)
    try:
        future = _POOL.submit(work)
    except Exception:
        _SLOTS.release()
        raise
    future.add_done_callback(lambda _: _SLOTS.release())
    outcome = "ok"
    try:
        result = future.result(timeout=max(0, seconds - (monotonic() - started)))
        if monotonic() - started > seconds:
            raise TimeoutError
        return result
    except (TimeoutError, Timeout):
        outcome = "timeout"
        raise ProviderError(outcome, 504) from None
    except ProviderError as error:
        outcome = error.outcome
        raise
    except (ValueError, KeyError, IndexError, AttributeError, TypeError):
        outcome = "invalid"
        raise ProviderError(outcome) from None
    except RequestException:
        outcome = "network"
        raise ProviderError(outcome) from None
    finally:
        dependency(provider, outcome, started)


def chat_reply(url, headers, payload):
    def send():
        response = requests.post(
            url, headers=headers, json=payload, timeout=(1, 5), allow_redirects=False
        )
        if response.status_code == 429:
            raise ProviderError("rate_limited", 429)
        if response.status_code == 504:
            raise ProviderError("timeout", 504)
        if response.status_code != 200:
            raise ProviderError("upstream")
        text = response.json()["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("invalid")
        return text

    return attempt("ai", send, 6)


def demo_identity(host):
    def verify():
        if (
            requests.get(
                host + "/auth", timeout=(0.3, 0.6), allow_redirects=False
            ).status_code
            != 200
        ):
            raise ProviderError("unavailable", 503)

    attempt("firebase", verify, 1)
