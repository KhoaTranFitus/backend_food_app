"""Per-process metrics. Static Flask endpoint names only, no URLs or payloads."""

from collections import deque
from datetime import datetime, timezone
import json
from threading import Lock
from time import monotonic
from uuid import uuid4

from flask import current_app, g, has_request_context, request
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1,
    1.5,
    2,
    3,
    4,
    4.5,
    5,
    6,
    8,
    10,
    15,
)


class Window:
    def __init__(self, clock=monotonic):
        self.clock = clock
        self.lock = Lock()
        self.times = deque(maxlen=3)

    def record(self):
        with self.lock:
            self.times.append(self.clock())

    def active(self):
        with self.lock:
            return int(len(self.times) == 3 and self.clock() - self.times[0] < 30)


class Telemetry:
    def __init__(self):
        self.registry = reg = CollectorRegistry()
        self.window = Window()
        self.requests = Counter(
            "foodapp_http_requests",
            "Business requests",
            ["endpoint", "status_class"],
            registry=reg,
        )
        self.duration = Histogram(
            "foodapp_http_request_duration_seconds",
            "HTTP time",
            ["endpoint"],
            buckets=BUCKETS,
            registry=reg,
        )
        self.routes = Counter("foodapp_routes", "Plans", ["status"], registry=reg)
        self.rejections = Counter(
            "foodapp_http_rejections", "HTTP rejections", ["code"], registry=reg
        )
        self.blocks = Counter(
            "foodapp_trial_blocks", "Rejected trial debits", ["service", "reason"], registry=reg
        )
        self.plans = Counter(
            "foodapp_local_plans", "Local itinerary outcomes",
            ["ordering", "source"], registry=reg
        )
        for code in ("401", "429"):
            self.rejections.labels(code)
        self.suggestions = Counter(
            "foodapp_suggestions", "Chat result source", ["source"], registry=reg
        )
        self.providers = Counter(
            "foodapp_dependency_requests",
            "Provider attempts",
            ["provider", "outcome"],
            registry=reg,
        )
        self.wait = Histogram(
            "foodapp_dependency_duration_seconds",
            "Provider time",
            ["provider"],
            buckets=BUCKETS,
            registry=reg,
        )
        Gauge(
            "foodapp_route_degradation_threshold_met",
            "Three incomplete plans in 30s",
            registry=reg,
        ).set_function(self.window.active)
        for status in ("complete", "partial", "unavailable"):
            self.routes.labels(status)


def emit(event, **fields):
    print(
        json.dumps(
            dict(
                utc=datetime.now(timezone.utc).isoformat(),
                event=event,
                request_id=g.request_id,
                version="3",
                endpoint=request.endpoint or "unknown",
                **fields,
            ),
            separators=(",", ":"),
        ),
        flush=True,
    )


def install(app):
    metrics = app.extensions["telemetry"] = Telemetry()

    # Expose a zero baseline before the first incident. Otherwise rate() misses
    # the first event on a newly created label combination.
    if app.config["FOODAPP_MODE"] in ("demo", "test"):
        for endpoint in (
            "chat",
            "login",
            "favorites",
            "get_profile",
            "search",
            "plan",
            "status",
        ):
            for family in ("2xx", "4xx", "5xx"):
                metrics.requests.labels("demo." + endpoint, family)
    for provider, outcomes in {
        "tomtom": (
            "network",
            "timeout",
            "empty",
            "transient",
            "rate_limited",
            "invalid",
            "upstream",
        ),
        "ai": ("timeout", "rate_limited", "invalid", "upstream", "network"),
        "firebase": ("invalid_token", "unavailable", "timeout", "network"),
    }.items():
        for outcome in outcomes:
            metrics.providers.labels(provider, outcome)

    @app.before_request
    def begin():
        g.request_id = uuid4().hex
        g.started = monotonic()

    @app.after_request
    def finish(response):
        response.headers["X-Request-ID"] = g.request_id
        if request.endpoint not in ("live", "readiness"):
            elapsed = monotonic() - g.started
            endpoint = request.endpoint or "unknown"
            metrics.requests.labels(endpoint, f"{response.status_code // 100}xx").inc()
            if response.status_code in (401, 429):
                metrics.rejections.labels(str(response.status_code)).inc()
            metrics.duration.labels(endpoint).observe(elapsed)
            emit(
                "http",
                status=response.status_code,
                elapsed_ms=round(elapsed * 1000, 2),
                route_status=g.get("route_status"),
                missing=g.get("missing"),
                skipped=g.get("skipped", 0),
                outcome=g.get("outcome"),
            )
        return response


def dependency(provider, outcome, started):
    if not has_request_context() or not g.get("request_id"):
        return
    metrics = current_app.extensions["telemetry"]
    elapsed = monotonic() - started
    metrics.providers.labels(provider, outcome).inc()
    metrics.wait.labels(provider).observe(elapsed)
    if outcome != "ok":
        g.outcome = outcome
    emit(
        "dependency",
        provider=provider,
        outcome=outcome,
        elapsed_ms=round(elapsed * 1000, 2),
    )


def route_result(status, missing):
    if has_request_context():
        metrics = current_app.extensions["telemetry"]
        g.route_status, g.missing = status, missing
        metrics.routes.labels(status).inc()
        if missing and (
            current_app.config.get("FOODAPP_MODE") != "local" or g.get("road_fault")
        ):
            metrics.window.record()


def blocked_trial(service, reason):
    if has_request_context() and "telemetry" in current_app.extensions:
        current_app.extensions["telemetry"].blocks.labels(service, reason).inc()
        emit("trial_blocked", service=service, reason=reason)
