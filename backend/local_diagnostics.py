"""One local, read-only diagnostic at a time. No model or server."""
import re
import sys

from backend.mcp_server import diagnostic_tools, system_report

USAGE = """Usage: python -m backend.local_diagnostics list
       python -m backend.local_diagnostics run TOOL [options]
Options depend on the tool. See docs/local-diagnostics.md for the full list.
--limit N   --sort-by memory|cpu   --name QUERY   --show-names"""
MAX_BYTES = 4096


def _parse(argv):
    if not 2 <= len(argv) <= 7 or argv[0] != "run":
        raise ValueError
    name = argv[1]
    args = {}
    show = False
    options = iter(argv[2:])
    for flag in options:
        if flag == "--show-names" and not show and name in system_report.PROCESS_FIELDS:
            show = True
            continue
        key = {"--limit": "limit", "--sort-by": "sort_by", "--name": "name"}.get(flag)
        value = next(options, "")
        if not key or key in args or not value:
            raise ValueError
        if key == "limit":
            if not re.fullmatch("[1-9][0-9]?", value):
                raise ValueError
            value = int(value)
        elif key == "name" and not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.+-]{0,63}", value):
            raise ValueError
        args[key] = value
    diagnostic_tools.validate(name, args)
    return name, args, show


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv in (["--help"], ["-h"]):
        print(USAGE)
        return 0
    registry = diagnostic_tools._TOOLS
    if argv == ["list"]:
        print("\n".join(sorted(registry)))
        return 0
    try:
        name, args, show = _parse(argv)
    except ValueError:
        print(USAGE, file=sys.stderr)
        return 2

    try:
        spec = registry[name]
        sample = spec["fn"](**args)
        text, measured = system_report.render(
            name, sample, "show process names" if show else "", spec["description"])
        if (not text or len(text.encode("utf-8")) > MAX_BYTES - 1
                or not text.replace("\n", "").isprintable()):
            raise ValueError
    except Exception:
        print("Diagnostic unavailable. Check local support and permissions.", file=sys.stderr)
        return 1
    print(text)
    return 0 if measured else 1


if __name__ == "__main__":
    raise SystemExit(main())
