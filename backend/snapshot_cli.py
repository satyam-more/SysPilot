"""Show one read-only SysPilot snapshot in the terminal, then exit."""

import argparse
import asyncio
import json
import math
import sys

import psutil

from backend.mcp_server import snapshot

USAGE = {
    "cpu_percent": "CPU",
    "memory_percent": "Memory",
    "root_disk_percent": "Root disk",
}


def _percent(value: str) -> int:
    percent = int(value)
    if not 1 <= percent <= 100:
        raise argparse.ArgumentTypeError("choose a whole percentage from 1 to 100")
    return percent


def _validate(raw: dict[str, float]) -> dict[str, float]:
    # Keep the CLI output limited to the same four metrics, even if MCP evolves.
    values = {}
    for name in (*USAGE, "uptime_hours"):
        value = raw[name]
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("Invalid reading")
        if name in USAGE and value > 100:
            raise ValueError("Invalid percentage")
        values[name] = value
    return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes: 0 success, 1 threshold reached, 2 input or sampling error.",
        allow_abbrev=False,
    )
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    parser.add_argument(
        "--warn-at",
        type=_percent,
        metavar="PERCENT",
        help="exit 1 if CPU, memory or root disk usage reaches this percentage",
    )
    args = parser.parse_args(argv)
    try:
        readings = _validate(asyncio.run(snapshot.get_system_health()))
    except (psutil.Error, OSError, ValueError, TypeError, KeyError, OverflowError):
        print(
            "SysPilot could not read a complete snapshot. Try again.", file=sys.stderr
        )
        return 2
    except KeyboardInterrupt:
        return 130

    if args.json:
        print(json.dumps(readings, allow_nan=False))
    else:
        print("SysPilot  |  Local snapshot")
        for name, label in USAGE.items():
            print(f"{label:<12}{readings[name]:>7.1f}%")
        print(f"Uptime      {readings['uptime_hours']:>7.1f} h")

    if args.warn_at is not None:
        high = [
            label for name, label in USAGE.items() if readings[name] >= args.warn_at
        ]
        if high:
            print(f"At or above {args.warn_at}%: {', '.join(high)}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
