"""Run with the extracted alpha.3 virtual environment from its project root."""
import contextlib
import io
import json
import runpy
import sys
from pathlib import Path
from unittest.mock import patch

import psutil
from fixtures import Record, blocked, processes

sys.addaudithook(blocked)
sys.path.insert(0, str(Path.cwd()))
samples = []
with patch.object(psutil, "process_iter", processes), patch("subprocess.run", side_effect=[
    Record(stdout=b"03:00.0 VGA compatible controller: AMD Radeon RX 6600\n    Kernel driver in use: amdgpu"),
    Record(stdout=b"[  42.000] amdgpu 0000:03:00.0: [drm] *ERROR* flip_done timed out"),
]) as utility:
    for args in ("ram --show-names", "cpu --show-names", "gpu", "kernel"):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), patch.object(sys, "argv", ["diagnostic_cli", *args.split()]):
            try:
                runpy.run_module("backend.diagnostic_cli", run_name="__main__")
            except SystemExit as done:
                assert done.code == 0
            else:
                raise AssertionError("Expected CLI exit")
        samples.append(dict(command=".venv/bin/python -m backend.diagnostic_cli " + args,
                            output=output.getvalue()))
    assert utility.call_count == 2
print(json.dumps(samples, indent=2))
