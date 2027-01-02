"""Explain one small, sanitized incident packet without changing any service."""

import argparse
import json

from .render import report, text
from .rules import diagnose
from .validation import load


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", required=True)
    parser.add_argument("--mode", choices=["rules", "local"], default="rules")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    args = parser.parse_args()
    try:
        packet = load(args.input)
    except (OSError, ValueError):
        parser.exit(2, "incident input rejected: check file and schema\n")
    if args.mode == "local":
        from .model import assist

        result = assist(packet).result
    else:
        result = report(diagnose(packet), "rules")
    print(
        json.dumps(result, indent=2) if args.format == "json" else text(packet, result)
    )


if __name__ == "__main__":
    main()
