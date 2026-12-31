"""ASGI-only fixtures. No services, commands, collectors or model calls."""
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from backend.api import auth
from backend.main import app
from backend.mcp_server import actions, diagnostics, server, tools

BASE = "http://127.0.0.1:8000"
HEADERS = {"Origin": BASE, "X-Session-Token": auth.get_session_token()}


@pytest.mark.parametrize("route", ["cancel", "confirm"])
def test_credentials_required(route):
    client = TestClient(app, client=("127.0.0.1", 50000), base_url=BASE)
    for headers in ({}, {"Origin": BASE}, {"X-Session-Token": auth.get_session_token()},
                    {**HEADERS, "X-Session-Token": "invalid"}, {**HEADERS, "Origin": "null"},
                    [*HEADERS.items(), ("X-Session-Token", "duplicate")]):
        assert client.post("/api/sys/" + route, headers=headers, json={"pending_id": "old"}).status_code == 403


def test_permanent_revocation(monkeypatch):
    apply = Mock(side_effect=AssertionError)
    for name in ("confirm_file_write", "confirm_and_apply"):
        monkeypatch.setattr(actions, name, apply)
    client = TestClient(app, client=("127.0.0.1", 50000), base_url=BASE, headers=HEADERS)
    for key in ("expired", "forged", "expired"):
        data = {"pending_id": key}
        assert client.post("/api/sys/confirm", json=data).status_code == 403
        assert client.post("/api/sys/cancel", json=data).json() == {"status": "revoked"}
        assert client.post("/api/sys/confirm", json=data).status_code == 403
    for bad in ("", "a/b", "a"*65, 2, None):
        assert client.post("/api/sys/cancel", json={"pending_id": bad}).status_code == 422
    assert client.post("/api/sys/cancel", json={"pending_id": "x", "command": "echo"}).status_code == 422
    apply.assert_not_called()


@pytest.mark.parametrize("origin", ["http://localhost.evil:8000", "http://127.0.0.1:0",
                                    "http://localhost:65536", "http://localhost:80/path"])
def test_invalid_registration(origin):
    with pytest.raises(ValueError):
        auth.register_origin(origin)


def test_dev_and_desktop(monkeypatch):
    monkeypatch.setattr(auth, "_BROWSER_ORIGINS", auth._BROWSER_ORIGINS.copy())
    monkeypatch.delenv("SYSPILOT_DEV", raising=False)
    desktop = "http://127.0.0.1:45678"
    auth.register_origin(desktop)
    assert TestClient(app, client=("127.0.0.1", 50000), base_url=desktop).get("/health", headers={"Origin": desktop}).status_code == 200
    client = TestClient(app, client=("127.0.0.1", 50000), base_url=BASE)
    assert client.get("/api/dev-token").status_code == 404
    vite = TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:5173")
    assert vite.get("/api/dev-token").status_code == 403
    monkeypatch.setenv("SYSPILOT_DEV", "1")
    assert vite.get("/api/dev-token").json() == {"token": auth.get_session_token()}
    for headers in ({"Origin": "http://localhost:8000"}, {"Host": "evil.invalid"},
                    {"Sec-Fetch-Site": "cross-site"}, [("Host", "localhost:8000")]*2,
                    [("Origin", BASE)]*2):
        response = client.get("/api/dev-token", headers=headers)
        assert response.status_code == 403 and auth.get_session_token() not in response.text


def test_no_broad_server_or_scan(monkeypatch):
    for url in ("/mcp", "/mcp-server/mcp"):
        assert TestClient(app, client=("127.0.0.1", 50000), base_url=BASE).get(url).status_code == 404
    with pytest.raises(RuntimeError):
        server.main()
    assert set(tools.__all__) == {"get_system_health", "ping"}
    run = Mock(side_effect=AssertionError)
    monkeypatch.setattr(diagnostics.subprocess, "run", run)
    assert diagnostics.get_large_files("synthetic")["status"] == "unavailable"
    run.assert_not_called()


@pytest.mark.asyncio
async def test_actual_registry():
    registered = await server.mcp.list_tools()
    assert sorted(tool.name for tool in registered) == ["get_system_health", "ping"]
    assert all(tool.annotations.read_only_hint for tool in registered)


def test_legacy_launchers_fail_closed():
    from backend.mcp_server import standalone
    assert not hasattr(standalone, "app")
    import runpy
    import warnings
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*found in sys.modules.*", category=RuntimeWarning)
        for module in ("server", "standalone"):
            with pytest.raises(RuntimeError, match="HTTP MCP is disabled"):
                runpy.run_module("backend.mcp_server." + module, run_name="__main__")


def test_preserve_authenticated_history(monkeypatch):
    from unittest.mock import AsyncMock
    from backend.mcp_server import sysagent
    agent = AsyncMock(return_value={"answer": "fixture"})
    monkeypatch.setattr(sysagent, "run_system_agent", agent)
    client = TestClient(app, client=("127.0.0.1", 50000), base_url=BASE, headers=HEADERS)
    history = [{"role": "user", "content": "sample"}]
    result = client.post("/api/sys/ask", json={"question": "check", "history": history})
    assert result.json() == {"answer": "fixture"}
    agent.assert_awaited_once_with("check", history=history)


@pytest.mark.asyncio
@pytest.mark.parametrize("peer", [
    None, (), ["127.0.0.1"], ("127.0.0.1", 0), ("::1", 65536), ("::1", True),
    ("localhost", 1000), ("127.1", 1000), ("::1%zone", 1000), (2130706433, 1000),
    ("192.0.2.5", 45000), ("2001:db8::1", 45000), ("0.0.0.0", 45000),
])
async def test_invalid_peer_never_reaches_app(peer, monkeypatch):
    import httpx
    monkeypatch.setenv("SYSPILOT_DEV", "1")
    transport = httpx.ASGITransport(app=app, client=peer)
    async with httpx.AsyncClient(transport=transport, base_url=BASE, headers=HEADERS) as client:
        for path in ("/health", "/api/dev-token", "/api/model/providers"):
            response = await client.get(path)
            assert response.status_code == 403 and auth.get_session_token() not in response.text
        assert (await client.get("/api/dev-token", headers={"X-Forwarded-For": "127.0.0.1"})).status_code == 403


@pytest.mark.parametrize("address", ["127.0.0.1", "127.0.0.2", "::1"])
def test_only_direct_loopback(address, monkeypatch):
    monkeypatch.setenv("SYSPILOT_DEV", "1")
    vite = "http://127.0.0.1:5173"
    client = TestClient(app, client=(address, 49000), base_url=vite, headers={"Origin": vite})
    assert client.get("/api/dev-token").status_code == 200
    for headers in ({"Forwarded": "for=127.0.0.1"}, {"X-Forwarded-For": "192.0.2.5"}):
        assert client.get("/api/dev-token", headers=headers).status_code == 403
