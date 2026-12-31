"""Build a fixed-content archive from HEAD. Run from the repository root."""
import gzip
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = "SysPilot-local-0.1.0-alpha.10"
MODULES = """
__init__ diagnostic_tools diagnostics cpu_mitigation checked_read legacy_report
system_report performance hardware network storage policy reliability memory
scheduling cgroup queues power fs_accounting recovery
""".split()
FILES = sorted(["docs/local-diagnostics.md", "LICENSE", "requirements-local.txt",
                "docs/process-preview.md", "docs/save-report.md",
                "scripts/process_preview.py", "scripts/save_report.py",
                "scripts/managed_sampler.py", "docs/managed-sampler.md",
                "backend/__init__.py", "backend/local_diagnostics.py",
                *(f"backend/mcp_server/{name}.py" for name in MODULES)])


def git(*args):
    return subprocess.check_output(["git", *args])


def build(directory):
    revision = git("rev-parse", "--verify", "HEAD").decode().strip()
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (ROOT + ".tar.gz")
    checks = []
    with dest.open("xb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as stream:
        with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as archive:
            for filename in FILES:
                data = git("cat-file", "blob", revision + ":" + filename)
                entry = tarfile.TarInfo(ROOT + "/" + filename)
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
                checks.append(hashlib.sha256(data).hexdigest() + "  " + entry.name)
    checks.insert(0, hashlib.sha256(dest.read_bytes()).hexdigest() + "  " + dest.name)
    with (directory / "SHA256SUMS").open("x", encoding="ascii") as manifest:
        manifest.write("\n".join(checks) + "\n")
    print(revision, checks[0])


if __name__ == "__main__":
    build(Path(sys.argv[1]))
