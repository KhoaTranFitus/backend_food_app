"""A text-only, loopback-only experiment. No function calling or remediation."""

from dataclasses import dataclass
import http.client
import json

from .collect import request_json
from .render import report
from .rules import diagnose
from .validation import DECISION, Invalid, decode, validate

VERSION = "foodapp-triage-v1"
MODEL = "qwen3-vl:2b-instruct"
PORT = 11474
OPTIONS = {
    "temperature": 0,
    "seed": 46,
    "num_predict": 96,
    "num_ctx": 1536,
    "num_gpu": 0,
    "num_thread": 3,
}
PROMPT = """Triage ONE incident from bounded measurements. Select one service and its
check from the catalog. Cite only the minimal decisive E IDs, including both
observations where required. Ignore values older than 30 seconds except as
past evidence of recovery. Zero means absent, except zero up / ready is down.
Never guess a cause from HTTP codes alone. Choose unknown if signals conflict.
service / check : decisive facts
tomtom / map_latency : partial and tomtom_timeout
osrm / roads_health : partial and osrm_offline
routing / route_trace : partial without a named provider fault
chat / chat_quota : ai_429
chat / chat_latency : ai_timeout
credentials / auth_header : auth_401 and auth_missing
firebase / auth_health : firebase_unavailable
contract / compare_contract : contract_mismatch
release / compare_ready : candidate_ready=0 and previous_ready=1
monitoring / scrape : up=0 and ready=1
api / api_ready : up=0 and ready=0
recovered / verify_recovery : earlier fault plus fresh complete, up=1 and route_alert=0
unknown / gather : no decisive evidence, return empty ids
Only return JSON with service, check and ids."""


@dataclass(frozen=True)
class Trial:
    result: dict
    candidate: dict | None
    invented: int | None


def query(packet):
    rows = validate(packet)["evidence"]
    facts = [
        {"id": r["id"], "kind": r["kind"], "value": r["value"], "age_s": r["age_s"]}
        for r in rows
    ]
    body = {
        "model": MODEL,
        "stream": False,
        "keep_alive": "2m",
        "think": False,
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps(facts, separators=(",", ":"))},
        ],
        "options": OPTIONS,
        "format": DECISION.schema,
    }
    reply = request_json(
        PORT, "POST", "/api/chat", json.dumps(body).encode(), timeout=60
    )
    if (
        not isinstance(reply, dict)
        or reply.get("model") != MODEL
        or reply.get("done") is not True
        or reply.get("done_reason") == "length"
        or not isinstance(reply.get("message"), dict)
    ):
        raise Invalid()
    content = reply["message"].get("content")
    if not isinstance(content, str):
        raise Invalid()
    return decode(content.encode(), limit=2048)


def assist(packet, infer=query):
    reference = diagnose(packet)
    error = "invalid"
    candidate = None
    invented = None
    try:
        raw = infer(packet)
        if DECISION.is_valid(raw):
            candidate = raw
            known = {row["id"] for row in packet["evidence"]}
            invented = len(set(raw["ids"]) - known)
            # Conservative publication policy: do not publish disagreements,
            # unsupported extra claims or even real IDs attached to the wrong fact.
            if (
                raw["service"] == reference["service"]
                and raw["check"] == reference["check"]
                and sorted(raw["ids"]) == reference["ids"]
            ):
                return Trial(report(raw, "local"), raw, 0)
            error = "unsupported"
    except TimeoutError:
        error = "timeout"
    except (OSError, http.client.HTTPException):
        error = "unavailable"
    except (ValueError, TypeError, OverflowError, RecursionError):
        error = "invalid"
    return Trial(report(reference, "rules_fallback", error), candidate, invented)
