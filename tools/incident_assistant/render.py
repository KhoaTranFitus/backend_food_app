"""Only render catalog text and verified identifiers, never raw model prose."""

from .runbooks import BOOKS, GUIDE
from .validation import require_report


def report(decision, source, reason="none"):
    code = decision["check"]
    guide = GUIDE[code]
    status = {"unknown": "insufficient", "recovered": "recovered"}.get(
        guide.service, "suspected"
    )
    return require_report(
        {
            "status": status,
            "suspected_service": guide.service,
            "user_impact": guide.impact,
            "alternative": guide.alternative,
            "evidence_ids": decision["ids"],
            "next_check_id": code,
            "next_check": guide.check,
            "runbook_id": guide.book,
            "runbook": BOOKS[guide.book],
            "source": source,
            "fallback_reason": reason,
        }
    )


def text(packet, result):
    details = [
        f"FoodApp | {packet['case']} | {result['status']} | {result['suspected_service']}",
        f"Source: {result['source']}   Fallback: {result['fallback_reason']}",
        "Impact: " + result["user_impact"],
        "Evidence (* supports the first check)",
    ]
    if any(
        r["source"] == "prometheus" and r["unit"] == "count" for r in packet["evidence"]
    ):
        details.append(
            "Prometheus counts are rounded 30s increase estimates, not exact event counts."
        )
    for row in packet["evidence"]:
        marker = "*" if row["id"] in result["evidence_ids"] else " "
        details.append(
            f"{marker} {row['id']} {row['kind']}={row['value']} "
            f"({row['source']}, {row['age_s']}s ago)"
        )
    return "\n".join(
        details
        + [
            "Alternative: " + result["alternative"],
            "First check: " + result["next_check"],
            "Runbook: " + result["runbook"],
        ]
    )
