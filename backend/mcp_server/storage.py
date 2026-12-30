"""Local, aggregate Linux storage checks on trusted kernel mounts."""
import json
import os
import sys
from functools import wraps

TOOLS = {}


def _tool(fn):
    @wraps(fn)
    def checked():
        try:
            return {"status": "ok", **fn()}
        except PermissionError:
            return {"status": "permission_denied"}
        except OSError:
            return {"status": "unavailable"}
        except ValueError:
            return {"status": "invalid_or_oversized"}

    TOOLS[fn.__name__] = checked
    return checked


@_tool
def get_root_inodes():
    """Report root filesystem inode use when finite counts are available."""
    info = os.statvfs("/")
    total, free = info.f_files, info.f_ffree
    if not total or total == 2**64 - 1:
        raise OSError
    if not 0 <= free <= total < 2**64:
        raise ValueError
    return {"total": total, "free": free, "used_percent": round(100 * (total - free) / total, 2)}


def main(argv):
    if len(argv) != 1 or argv[0] not in TOOLS:
        print("Choose one of " + ", ".join(TOOLS), file=sys.stderr)
        return 2
    result = TOOLS[argv[0]]()
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
