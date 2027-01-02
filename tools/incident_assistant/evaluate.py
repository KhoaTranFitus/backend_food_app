"""Predict without labels, then score in a separate pass. No raw text is saved."""

import argparse
import hashlib
import json
from pathlib import Path
import time

from .model import assist
from .rules import diagnose
from .validation import load, read_json


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root, with_key=False):
    lock = read_json(root / "lock.json")
    hashes = lock["sha256"]
    # The distributable manifest uses a descriptive label digest field.
    if "labels" in hashes:
        if "key" in hashes:
            raise ValueError("ambiguous label digest")
        hashes["key"] = hashes.pop("labels")
    files = sorted((root / "inputs").glob("*.json"))
    if len(files) != 12 or set(hashes) != {p.stem for p in files} | {"key"}:
        raise ValueError("invalid suite")
    for path in files:
        packet = load(path)
        if checksum(path) != hashes[path.stem] or packet["case"] != path.stem:
            raise ValueError("case changed")
    if with_key and checksum(root / "truth/key.json") != hashes["key"]:
        raise ValueError("key changed")
    return files


def predict(packet, local=False, trial=assist):
    start = time.perf_counter_ns()
    rules = diagnose(packet)
    result = {
        "case": packet["case"],
        "rules": rules,
        "rules_ms": round((time.perf_counter_ns() - start) / 1e6, 4),
    }
    if local:
        start = time.perf_counter_ns()
        record = trial(packet)
        final = record.result
        result.update(
            candidate=record.candidate,
            invented=record.invented,
            reason=final["fallback_reason"],
            final={
                "service": final["suspected_service"],
                "check": final["next_check_id"],
                "ids": final["evidence_ids"],
            },
            local_ms=round((time.perf_counter_ns() - start) / 1e6, 2),
        )
    return result


def grade(rows, labels, method):
    if {r["case"] for r in rows} != set(labels) or len(rows) != len(labels):
        raise ValueError("incomplete or duplicated run")
    if any(method not in r for r in rows):
        return None
    scores = {
        "cases": len(rows),
        "service": 0,
        "check": 0,
        "correct_abstain": 0,
        "expected_abstain": 0,
        "incorrect_abstain": 0,
        "failed": 0,
    }
    for row in rows:
        expected = labels[row["case"]]
        observed = row[method]
        should = expected["service"] == "unknown"
        scores["expected_abstain"] += int(should)
        if observed is None:
            scores["failed"] += 1
            continue
        for key in ("service", "check"):
            scores[key] += int(observed[key] == expected[key])
        if observed["service"] == "unknown":
            scores["correct_abstain" if should else "incorrect_abstain"] += 1
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("rules", "local", "score"))
    parser.add_argument("suite", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    files = verify(args.suite, with_key=args.action == "score")
    if args.action == "score":
        labels = read_json(args.suite / "truth/key.json")
        rows = [read_json(args.results / f.name) for f in files]
        print(
            json.dumps(
                {m: grade(rows, labels, m) for m in ("rules", "candidate", "final")},
                indent=2,
            )
        )
        return
    args.results.mkdir(exist_ok=False, parents=True)
    for path in files:
        row = predict(load(path), args.action == "local")
        with (args.results / path.name).open("x", encoding="utf-8") as handle:
            json.dump(row, handle, indent=2)
    verify(args.suite)


if __name__ == "__main__":
    main()
