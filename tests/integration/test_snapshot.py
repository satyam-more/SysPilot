"""Check the model-free route with isolated readings and no desktop services."""

from fastapi.testclient import TestClient

from backend import main
from backend.api.auth import get_session_token
from backend.mcp_server import diagnostics, sysagent


def test_snapshot_requires_session(monkeypatch):
    def unexpected():
        raise AssertionError("Unauthenticated requests must not collect diagnostics")

    monkeypatch.setattr(diagnostics, "get_system_health", unexpected)
    assert TestClient(main.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000").get("/api/sys/health").status_code == 403


def test_snapshot_reads_once_without_chat(monkeypatch):
    readings = []

    def sample():
        readings.append(1)
        return {
            "cpu": {"percent": 12.5, "cores": 4},
            "memory": {"percent": 25, "available_mb": 6144},
            "disk": {"percent": 50, "free_gb": 60},
            "uptime_hours": 2,
        }

    monkeypatch.setattr(diagnostics, "get_system_health", sample)
    response = TestClient(main.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000").get(
        "/api/sys/health", headers={"X-Session-Token": get_session_token()}
    )
    assert response.status_code == 200
    assert response.json()["memory"]["available_mb"] == 6144
    assert readings == [1]


def test_session_responses_are_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "_FRONTEND_DIST", tmp_path)
    (tmp_path / "index.html").write_text(
        '<meta name="tb-session" content="" id="tb-session-token" />', encoding="utf-8"
    )
    monkeypatch.setenv("SYSPILOT_DEV", "1")
    page = main._serve_index()
    assert page.headers["cache-control"] == "no-store"
    assert get_session_token().encode() in page.body
    assert (
        TestClient(main.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000").get("/api/dev-token").headers["cache-control"]
        == "no-store"
    )


def test_chat_without_key_points_to_snapshot(monkeypatch):
    def unexpected():
        raise AssertionError("An unconfigured chat must not contact a model")

    monkeypatch.setattr(sysagent.provider_registry, "selection_revision", lambda: 0)
    monkeypatch.setattr(sysagent.provider_registry, "get_active_provider", unexpected)
    response = TestClient(main.app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1:8000").post(
        "/api/sys/ask",
        headers={
            "X-Session-Token": get_session_token(),
            "Origin": "http://127.0.0.1:8000",
        },
        json={"question": "Is my computer healthy?"},
    )
    assert response.status_code == 200
    body = response.json()
    assert "Check this computer" in body["answer"]
    assert body["tool_calls"] == []
    assert body["pending_action"] is None
