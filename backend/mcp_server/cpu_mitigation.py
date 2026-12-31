"""Count selected kernel CPU status labels without exposing the underlying text."""
from contextlib import ExitStack
import os
import stat

_ROOT = ("/", "sys", "devices", "system", "cpu", "vulnerabilities")
_CHECKS = (
    "spectre_v1", "spectre_v2", "meltdown", "spec_store_bypass", "l1tf",
    "mds", "tsx_async_abort", "itlb_multihit", "retbleed", "mmio_stale_data",
)
_FIELDS = ("mitigated", "not_affected", "vulnerable", "unknown", "unavailable")
_LIMIT = 1024


def _classify(raw: bytes) -> str:
    if not raw or len(raw) > _LIMIT:
        return "unknown"
    text = raw.removesuffix(b"\n")
    if any(byte < 32 or byte > 126 for byte in text):
        return "unknown"
    if text == b"Not affected":
        return "not_affected"
    if text == b"Vulnerable" or text.startswith(b"Vulnerable: "):
        return "vulnerable"
    if text.startswith(b"Mitigation: ") and text[12:].strip():
        # Some kernel lines include a partial mitigation and a residual warning.
        detail = text.lower()
        if b"vulnerable" in detail:
            return "vulnerable"
        if b"unknown" not in detail:
            return "mitigated"
    return "unknown"


def _read(directory: int, name: str) -> str:
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    fd = os.open(name, flags, dir_fd=directory)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return "unavailable"
        raw = os.read(fd, _LIMIT + 1)
        # A short first read must not hide a trailing warning.
        if len(raw) <= _LIMIT and os.read(fd, 1):
            return "unknown"
        return _classify(raw)
    finally:
        os.close(fd)


def get_cpu_mitigation_status() -> dict:
    """Count kernel-reported CPU mitigation states for ten selected checks."""
    counts = dict.fromkeys(_FIELDS, 0)
    try:
        with ExitStack() as stack:
            directory = None
            for part in _ROOT:
                directory = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                    dir_fd=directory)
                stack.callback(os.close, directory)
            for name in _CHECKS:
                try:
                    label = _read(directory, name)
                except OSError:
                    label = "unavailable"
                counts[label] += 1
    except OSError:
        counts = dict.fromkeys(_FIELDS, 0)
        counts["unavailable"] = len(_CHECKS)
    status = "unavailable" if counts["unavailable"] == len(_CHECKS) else "ok"
    return {"status": status, **counts}


def describe(result: dict) -> tuple[str, bool]:
    """Render only validated integer totals and fixed advice locally."""
    counts = [result.get(key) for key in _FIELDS]
    if any(type(n) is not int or not 0 <= n <= len(_CHECKS) for n in counts):
        raise ValueError
    if sum(counts) != len(_CHECKS):
        raise ValueError
    mitigated, unaffected, vulnerable, unknown, missing = counts
    if result.get("status") != ("unavailable" if missing == len(_CHECKS) else "ok"):
        raise ValueError
    report = (f"Of {len(_CHECKS)} selected CPU checks, the kernel reported "
              f"{mitigated} mitigated, {unaffected} not affected and {vulnerable} vulnerable. "
              f"{unknown} unknown and {missing} unavailable. ")
    if vulnerable:
        report += "Review your distribution’s kernel and CPU microcode updates. "
    elif unknown or missing:
        report += "Some results are inconclusive. Check kernel and virtual machine support. "
    return report + "These labels cannot establish overall safety or detect malware.", missing < len(_CHECKS)
