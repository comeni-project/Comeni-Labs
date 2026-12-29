"""Whether a Compose project is up: `docker compose ps --all --format json` on stdin.

Exit 0 when every service is running and every service with a healthcheck reports healthy;
exit 1 otherwise, printing what is not. Used by `tools/release_smoke.sh`.
"""

import json
import sys


def rows(text: str) -> list[dict]:
    """Compose prints one JSON object per line (newer) or one JSON list (older)."""
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) == 1 and lines[0].lstrip().startswith("["):
        return json.loads(lines[0])
    return [json.loads(line) for line in lines]


def not_ready(services: list[dict]) -> list[str]:
    if not services:
        return ["no services"]
    return [f"{s['Service']}: {s['State']} {s.get('Health', '')}".strip() for s in services
            if s["State"] != "running" or s.get("Health", "") not in ("", "healthy")]


def main() -> int:
    bad = not_ready(rows(sys.stdin.read()))
    print("\n".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
