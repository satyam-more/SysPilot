"""No processes or live diagnostics. Exercise the install smoke policy on fakes."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from scripts import smoke_local_install as smoke


@pytest.mark.parametrize("case", ["ok", "unavailable", "unexplained", "pressure", "usage", "oversize", "long", "long-pressure", "long-unavailable",
                                  "duplicate", "status", "bad-cli", "version", "root", "platform"])
def test_policy(monkeypatch, case, capsys):
    fake = MagicMock()
    fake.argv = ["test", "archive", "wheels"] if case != "bad-cli" else ["test"]
    fake.platform = "linux" if case != "platform" else "other"
    fake.version_info = (3, 11) if case == "version" else (3, 12)
    monkeypatch.setattr(smoke, "sys", fake)
    monkeypatch.setattr(smoke, "os", SimpleNamespace(geteuid=lambda: int(case != "root"), devnull="/dev/null"))
    monkeypatch.setattr(smoke, "verified", lambda *_: b"fixture")
    monkeypatch.setattr(smoke, "tarfile", SimpleNamespace(open=MagicMock(), TarError=ValueError))

    def run(args, **kwargs):
        assert kwargs["timeout"] <= 60 and kwargs["env"]["PIP_NO_INDEX"] == "1"
        code, data = 0, b""
        if args[-1] == "list":
            data = b"same\n"*100 if case == "duplicate" else b"".join(b"tool%02d\n" % i for i in range(100))
        elif args[-1] in ("invalid", "propose_action"):
            code = 0 if case == "status" else 2
        elif args[-1] == "get_cpu_info":
            data = b"x"*17000 if case == "oversize" else b"" if case == "usage" else b"usage percent:" + b"x"*4096 if case=="long" else b"usage percent:"
        elif args[-1] == "get_uptime":
            data = b"uptime hours:"
        elif args[-1] == "get_cpu_pressure":
            code = int(case in ("unavailable", "unexplained", "long-unavailable"))
            data = b"unavailable" if case == "unavailable" else b"some.avg10:" if case == "ok" else b"PRIVATE"
            if case == "long-pressure": data = b"some.avg10:" + b"x"*4096
            if case == "long-unavailable": data = b"unavailable" + b"x"*4096
        return SimpleNamespace(returncode=code, stdout=data)
    monkeypatch.setattr(smoke.subprocess, "run", run)
    if case in ("ok", "unavailable"):
        smoke.main()
    else:
        with pytest.raises(SystemExit):
            smoke.main()
    assert "PRIVATE" not in capsys.readouterr().out


def test_pins(tmp_path):
    f = tmp_path / "sample"
    f.write_bytes(b"fixture")
    assert smoke.verified(f, smoke.sha256(b"fixture").hexdigest()) == b"fixture"
    with pytest.raises(ValueError):
        smoke.verified(f, "incorrect")
