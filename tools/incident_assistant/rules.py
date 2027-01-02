"""Explain a single suspected fault. Conflicting observations are not a diagnosis."""

from .runbooks import GUIDE
from .validation import validate

WINDOW = 30


def diagnose(packet):
    rows = validate(packet)["evidence"]
    facts = {}
    for row in sorted(rows, key=lambda e: (e["age_s"], e["id"])):
        if row["age_s"] <= WINDOW:
            other = facts.setdefault(row["kind"], row)
            if other["age_s"] == row["age_s"] and other["value"] != row["value"]:
                return decision("gather", [])

    def has(key, value=None):
        if key not in facts:
            return False
        current = facts[key]["value"]
        return current > 0 if value is None else current == value

    matches = []

    def add(check, *keys):
        matches.append(decision(check, [facts[k]["id"] for k in keys]))

    down = "up" if has("up", 0) else "down_alert" if has("down_alert") else None
    if down and "ready" in facts:
        add("scrape" if has("ready") else "api_ready", down, "ready")
    if has("contract_mismatch"):
        add("compare_contract", "contract_mismatch")
    if has("candidate_ready", 0) and has("previous_ready"):
        add("compare_ready", "candidate_ready", "previous_ready")
    if has("auth_401") and has("auth_missing"):
        add("auth_header", "auth_401", "auth_missing")
    if has("firebase_unavailable"):
        add("auth_health", "firebase_unavailable")
    if has("ai_timeout"):
        add("chat_latency", "ai_timeout")
    if has("ai_429"):
        add("chat_quota", "ai_429")

    partial = (
        "partial" if has("partial") else "route_alert" if has("route_alert") else None
    )
    if partial and not (has("same_point") or has("outside_region")):
        if has("tomtom_timeout"):
            add("map_latency", partial, "tomtom_timeout")
        if has("osrm_offline"):
            add("roads_health", partial, "osrm_offline")
        if not (has("tomtom_timeout") or has("osrm_offline")):
            add("route_trace", partial)
    elif not partial and has("complete") and has("route_alert", 0) and has("up"):
        earlier = [
            r
            for r in rows
            if r["kind"] in ("partial", "route_alert")
            and r["value"]
            and r["age_s"] > facts["complete"]["age_s"]
            and r["age_s"] > facts["route_alert"]["age_s"]
        ]
        if earlier and not (has("osrm_offline") or has("tomtom_timeout")):
            prior = min(earlier, key=lambda r: (r["age_s"], r["id"]))
            matches.append(
                decision(
                    "verify_recovery",
                    [
                        prior["id"],
                        facts["complete"]["id"],
                        facts["route_alert"]["id"],
                        facts["up"]["id"],
                    ],
                )
            )
    if len(matches) != 1 or (
        down and matches[0]["service"] not in ("monitoring", "api")
    ):
        return decision("gather", [])
    return matches[0]


def decision(check, ids):
    return {"service": GUIDE[check].service, "check": check, "ids": sorted(ids)}
