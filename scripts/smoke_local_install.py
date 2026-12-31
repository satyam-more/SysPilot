"""Offline Python 3.12 smoke check of the pinned Linux x86-64 alpha.8 archive."""
from hashlib import sha256
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = "SysPilot-local-0.1.0-alpha.8"
ARCHIVE = "08731aca908a4048fa47d1888b1962e11a94ec29b557d7188a4e6fbe9039eb67"
WHEEL = "psutil-7.2.2-cp36-abi3-manylinux2010_x86_64.manylinux_2_12_x86_64.manylinux_2_28_x86_64.whl"
DIGEST = "076a2d2f923fd4821644f5ba89f059523da90dc9014e85f8e45a5774ca5bc6f9"


def verified(path, digest):
    with path.open("rb") as handle:
        data = handle.read(1_000_001)
    if sha256(data).hexdigest() != digest:
        raise ValueError("Input checksum mismatch")
    return data


def check(directory, archive, wheels):
    with tarfile.open(fileobj=io.BytesIO(verified(archive, ARCHIVE)), mode="r:gz") as src:
        src.extractall(directory, filter="data")
    (directory / WHEEL).write_bytes(verified(wheels / WHEEL, DIGEST))
    home = directory / ROOT
    env = {"HOME": str(directory), "PATH": "/usr/bin:/bin", "PIP_CONFIG_FILE": os.devnull,
           "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYTHONUTF8": "1"}

    def run(*args, timeout=10, expected=0):
        proc = subprocess.run(args, cwd=home, env=env, timeout=timeout, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if proc.returncode not in (expected if isinstance(expected, tuple) else (expected,)) or len(proc.stdout) > 16384:
            raise RuntimeError("Step failed")
        text = proc.stdout.decode()
        if proc.returncode == 1:
            if "unavailable" not in text or len(proc.stdout) > 4096:
                raise RuntimeError("Missing unavailable status")
            return None
        return text

    python = ".venv/bin/python"
    run(sys.executable, "-I", "-m", "venv", ".venv", timeout=60)
    run(python, "-m", "pip", "install", "--quiet", "--no-index", "--only-binary=:all:",
        "--find-links", str(directory), "-r", "requirements-local.txt", timeout=60)
    run(python, "-m", "pip", "check")
    cli = (python, "-m", "backend.local_diagnostics")
    names = run(*cli, "list").splitlines()
    if len(names) != 100 or names != sorted(set(names)):
        raise RuntimeError("Inventory mismatch")
    run(*cli, "run", "propose_action", expected=2)
    run(*cli, "run", "get_cpu_info", "--path", "invalid", expected=2)
    for tool, field in (("get_cpu_info", "usage percent:"), ("get_uptime", "uptime hours:")):
        report = run(*cli, "run", tool)
        if field not in report or len(report.encode()) > 4096:
            raise RuntimeError("Invalid report")
    pressure = run(*cli, "run", "get_cpu_pressure", expected=(0, 1))
    if pressure is None:
        print("CPU pressure unavailable. Validated explicit failure only.")
    elif "some.avg10:" not in pressure or len(pressure.encode()) > 4096:
        raise RuntimeError("Invalid pressure report")
    else:
        print("CPU pressure report passed.")


def main():
    if sys.version_info[:2] != (3, 12) or sys.platform != "linux" or os.geteuid() == 0:
        raise SystemExit("Use unprivileged Linux with Python 3.12.")
    if len(sys.argv) != 3:
        raise SystemExit("Supply the local archive and wheel directory.")
    try:
        with tempfile.TemporaryDirectory() as temp:
            check(Path(temp), Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, tarfile.TarError):
        raise SystemExit("Smoke check failed. Verify inputs, platform and CPU pressure support.") from None
    print("PASS: offline venv, dependency check, 100 names, two denials, CPU and uptime reports.")


if __name__ == "__main__":
    main()
