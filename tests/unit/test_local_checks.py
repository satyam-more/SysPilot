"""In-process requests only. No lifespan, sockets, providers or real diagnostic calls."""
import asyncio
from unittest.mock import Mock

import httpx
import pytest

from backend.api import auth
from backend.api.routes.local_checks import diagnostics as d
from backend.main import app

ORIGIN = "http://127.0.0.1:8000"


@pytest.fixture(autouse=True)
def fixture(monkeypatch):
    monkeypatch.setattr(auth, "_SESSION_TOKEN", "fixture")
    monkeypatch.setattr(d, "get_gpu", Mock(return_value={"gpus": [
        {"driver": "amdgpu", "name": "PRIVATE"}, {"driver": "/PRIVATE"}, None]}))
    monkeypatch.setattr(d, "list_running_processes", Mock(return_value={"processes": [
        {"name": "/PRIVATE", "memory_mb": 20}, {"name": "Editor", "memory_mb": 55.5, "pid": 666},
        None, {"memory_mb": float("nan")}, {"name": "PRIVATE", "memory_mb": 0}]}))
    monkeypatch.setattr(d, "get_kernel_errors", Mock(return_value={"recent": ["PRIVATE"], "count": 0}))


def fetch(kind, token="fixture", origin=ORIGIN, peer="127.0.0.1", method="GET", host=ORIGIN):
    async def send():
        transport = httpx.ASGITransport(app=app, client=(peer, 8001))
        async with httpx.AsyncClient(transport=transport, base_url=host) as client:
            headers = {"Origin": origin}
            if token:
                headers["X-Session-Token"] = token
            return await client.request(method, "/api/sys/checks/"+kind, headers=headers)
    return asyncio.run(send())


@pytest.mark.parametrize("kind,rows", [
    ("ram", ["Process · 55.5 MiB", "Process · 20.0 MiB"]),
    ("ram-names", ["Editor · 55.5 MiB", "name withheld · 20.0 MiB"]),
    ("graphics", ["Adapter 1 · kernel driver amdgpu", "Adapter 2 · kernel driver unknown"]),
    ("warnings", ["Kernel warning or error lines in sample: 0"])])
def test_evidence(kind, rows):
    r = fetch(kind)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    assert r.json() == {"kind": kind, "rows": rows}
    if kind.startswith("ram"):
        d.list_running_processes.assert_called_once_with(limit=5, sort_by="memory")


@pytest.mark.parametrize("kind,options", [
    ("ram-names", {"token": None}), ("graphics", {"token": "forged"}),
    ("warnings", {"origin": "https://untrusted.invalid"}), ("ram", {"peer": "192.0.2.1"}),
    ("ram", {"host": "http://foreign.invalid"}), ("graphics", {"method": "POST"}),
    ("confirm", {}), ("ram?names=true", {}), ("propose_action", {})])
def test_denied(kind, options):
    assert fetch(kind, **options).status_code in (400,403,405,422)
    for collector in (d.get_gpu, d.get_kernel_errors, d.list_running_processes):
        collector.assert_not_called()


@pytest.mark.parametrize("count", [-1,16,True,"1",None])
def test_bad_counts(count):
    d.get_kernel_errors.return_value = {"count": count}
    assert fetch("warnings").json()["rows"] == []


def test_unavailable():
    d.get_kernel_errors.return_value = {"status": "unavailable", "count": 0}
    d.get_gpu.return_value = {"gpus": "PRIVATE"}
    d.list_running_processes.side_effect = PermissionError("PRIVATE")
    for kind in ("ram", "warnings", "graphics"):
        assert fetch(kind).json() == {"kind": kind, "rows": []}
