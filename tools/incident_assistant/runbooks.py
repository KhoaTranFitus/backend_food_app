"""All actions and UI text are selected locally; a model can never supply a URL."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Guidance:
    service: str
    book: str
    impact: str
    alternative: str
    check: str


GUIDE = {
    "map_latency": Guidance(
        "tomtom",
        "tomtom-partial",
        "Some itineraries are missing directions.",
        "The API-to-provider link may be slow.",
        "Check TomTom timeouts and latency over the same window.",
    ),
    "roads_health": Guidance(
        "osrm",
        "routing",
        "Local directions are incomplete.",
        "The API may be unable to reach the road engine.",
        "Check OSRM health and connectivity from the API.",
    ),
    "route_trace": Guidance(
        "routing",
        "routing",
        "Some plans have missing directions.",
        "The provider is not identified.",
        "Compare missing legs with provider outcomes for the same request window.",
    ),
    "chat_quota": Guidance(
        "chat",
        "chat",
        "Live ranking is rate limited; catalog suggestions may remain.",
        "A transient upstream limit is possible; balance is not known.",
        "Check 429 responses and catalog fallback without retrying the provider.",
    ),
    "chat_latency": Guidance(
        "chat",
        "chat",
        "Live suggestions may be delayed or replaced by catalog matches.",
        "The upstream network path may be slow.",
        "Check model timeout counters and the fallback trend.",
    ),
    "auth_header": Guidance(
        "credentials",
        "auth",
        "Some requests were rejected without credentials.",
        "The client session may have expired.",
        "Check whether the client supplied authentication without inspecting the token.",
    ),
    "auth_health": Guidance(
        "firebase",
        "auth",
        "Users may not be able to sign in.",
        "Connectivity to the identity service may be down.",
        "Compare identity service availability with API readiness.",
    ),
    "compare_ready": Guidance(
        "release",
        "release-recovery",
        "The candidate is not ready to serve traffic.",
        "Configuration may differ between versions.",
        "Compare candidate and previous readiness using the same fixture.",
    ),
    "compare_contract": Guidance(
        "contract",
        "release-recovery",
        "The client may not understand the API response.",
        "The test client may target the wrong version.",
        "Compare the failed contract and response schema across versions.",
    ),
    "scrape": Guidance(
        "monitoring",
        "telemetry",
        "Metrics may be unavailable while the API is ready.",
        "The target address may have changed.",
        "Inspect the scrape target, job and last successful scrape.",
    ),
    "api_ready": Guidance(
        "api",
        "release-recovery",
        "The API is not ready; requests may fail.",
        "The probe path may be unavailable.",
        "Check the API readiness probe and service state in the same environment.",
    ),
    "verify_recovery": Guidance(
        "recovered",
        "routing",
        "New complete routes were observed after an earlier fault.",
        "A transient failure may recur.",
        "Confirm a new complete plan and a cleared route alert in the same job.",
    ),
    "gather": Guidance(
        "unknown",
        "telemetry",
        "Insufficient evidence to establish a single cause.",
        "Signals may be missing, stale or inconsistent.",
        "Obtain current API readiness, route outcomes and dependency signals for one window.",
    ),
}

BOOKS = {
    "tomtom-partial": "docs/runbooks/tomtom-partial.md",
    "release-recovery": "docs/runbooks/release-recovery.md",
    "routing": "docs/operations/routing.md",
    "auth": "docs/operations/auth.md",
    "chat": "docs/operations/chat.md",
    "telemetry": "docs/operations/telemetry.md",
}
