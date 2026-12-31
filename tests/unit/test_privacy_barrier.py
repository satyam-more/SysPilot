"""Local synthetic data only. No observer, polling thread or real history."""
import sqlite3
from unittest.mock import Mock
from types import SimpleNamespace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.auth import get_session_token
from backend.collectors import browser_history as browser, filesystem as fs, tracking_config as config
from backend.privacy import controller as c
from backend.main import app


@pytest.fixture
def gate(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "_PRIVACY_FILE", tmp_path / "marker")
    monkeypatch.setattr(c.PrivacyController, "_instance", None)
    return c.PrivacyController()


def client():
    origin = "http://127.0.0.1:8000"
    return TestClient(app, base_url=origin, client=("127.0.0.1", 34000),
                      headers={"Origin": origin, "X-Session-Token": get_session_token()})


def test_routes(gate, monkeypatch):
    api = client()
    url = "/api/privacy/"
    assert api.get(url+"status", headers={"X-Session-Token": ""}).status_code == 403
    assert api.post(url+"pause").json()["state"] == "paused"
    assert api.post(url+"pause").status_code == 200
    assert api.get(url+"status").json()["state"] == "paused"
    assert api.post("/api/browsers/enabled", json={"names": []}).status_code == 409
    assert api.post("/api/tracking/directories", json={"path": "fixture"}).status_code == 409
    assert api.post(url+"resume").json()["state"] == "active"
    assert api.post(url+"resume").status_code == 200
    gate._privacy_file.mkdir()
    assert api.post(url+"pause").status_code == 503
    assert api.post(url+"resume").status_code == 503
    assert not gate.is_recording_permitted()


def test_unreadable_marker(gate, monkeypatch):
    c.PrivacyController._reset()
    with monkeypatch.context() as m:
        m.setattr(Path, "lstat", Mock(side_effect=PermissionError))
        assert not c.PrivacyController().is_recording_permitted()


def test_cannot_persist(gate, monkeypatch):
    stopped = Mock()
    gate.register_collector("fixture", stopped, lambda: "stopped")
    with monkeypatch.context() as m:
        m.setattr(Path, "open", Mock(side_effect=PermissionError))
        with pytest.raises(c.PrivacyError):
            gate.activate_privacy()
    stopped.assert_called_once()
    assert not gate.is_recording_permitted()


def test_stop_start_failures(gate):
    gate.register_collector("one", Mock(side_effect=RuntimeError), Mock(side_effect=RuntimeError))
    gate.register_collector("two", Mock(), lambda: "running")
    with pytest.raises(c.PrivacyError):
        gate.activate_privacy()
    assert gate.get_status()["collectors"]["one"] == "error"
    gate.register_collector("one", Mock(), lambda: "stopped")
    gate.register_collector("two", Mock(), lambda: "stopped", Mock(side_effect=RuntimeError))
    with pytest.raises(c.PrivacyError):
        gate.deactivate_privacy()
    assert gate._privacy_file.exists() and not gate.is_recording_permitted()


@pytest.mark.parametrize("kind,offset", [("firefox", 0), ("chromium", 11644473600000000)])
def test_history_floor(gate, kind, offset, tmp_path, monkeypatch):
    clock = Mock(return_value=100000000000)
    monkeypatch.setattr(browser, "time", SimpleNamespace(time_ns=clock))
    monkeypatch.setattr(c, "time", browser.time)
    path = tmp_path / "fixture ?#.sqlite"
    table, column = ("urls", "last_visit_time") if offset else ("moz_places", "last_visit_date")
    db = sqlite3.connect(path)
    db.execute(f"CREATE TABLE {table}(url, title, {column} INTEGER)")
    def add(sec, title):
        db.execute(f"INSERT INTO {table} VALUES (?,?,?)", ("https://fixture.invalid", title, offset+sec*1000000))
        db.commit()
    add(130, "private")
    add(140, "boundary")
    add(150, "public")
    add(151, "public")
    add(900, "future")
    db.close()
    monkeypatch.setattr(config, "list_enabled_browsers", lambda: [
        dict(name="mock", path=str(path), kind=kind),
        dict(name="missing", path=str(tmp_path/"missing"), kind=kind)])
    monkeypatch.setattr(config, "get_excluded_domains", lambda: [])
    ingest = Mock()
    monkeypatch.setattr(browser, "ingest_event", ingest)
    collector = browser.BrowserHistoryCollector()
    collector._last_ts["mock"] = offset
    gate.activate_privacy()
    assert collector._poll_once() == 0
    clock.return_value = 140000000000
    gate.deactivate_privacy()
    clock.return_value = 160000000000
    assert collector._poll_once() == 1
    assert ingest.call_args.args[0].title == "public"
    assert collector._poll_once() == 0
    c.PrivacyController._reset()
    assert browser.BrowserHistoryCollector()._poll_once() == 0
    ingest.assert_called_once()


def test_paused_no_metadata(gate, monkeypatch):
    gate.activate_privacy()
    blocked = Mock(side_effect=AssertionError)
    monkeypatch.setattr(browser, "_home", blocked)
    monkeypatch.setattr(fs._Handler, "_should_skip", blocked)
    monkeypatch.setattr(config, "list_enabled_browsers", blocked)
    monkeypatch.setattr(fs, "list_watched_directories", blocked)
    assert browser.detect_browsers() == []
    browser.BrowserHistoryCollector().restart()
    fs.FilesystemCollector().restart()
    fs._Handler()._emit("fixture", "created")
    blocked.assert_not_called()


@pytest.mark.parametrize("is_browser", [True, False])
def test_configured_lifecycle(gate, monkeypatch, tmp_path, is_browser):
    worker = Mock()
    worker.is_alive.return_value = False
    if is_browser:
        obj = browser.BrowserHistoryCollector()
        monkeypatch.setattr(browser, "threading", SimpleNamespace(Thread=Mock(return_value=worker)))
        monkeypatch.setattr(config, "list_enabled_browsers", lambda: [])
        obj.start()
        monkeypatch.setattr(config, "list_enabled_browsers", lambda: ["fixture"])
    else:
        obj = fs.FilesystemCollector()
        monkeypatch.setattr(fs, "Observer", Mock(return_value=worker))
        monkeypatch.setattr(fs, "list_watched_directories", lambda: [])
        obj.start()
        monkeypatch.setattr(fs, "list_watched_directories", lambda: [str(tmp_path/"missing")])
        obj.start()
        monkeypatch.setattr(fs, "list_watched_directories", lambda: [str(tmp_path)])
    worker.start.assert_not_called()
    gate.register_collector("test", obj.suspend, obj.status, obj.resume)
    obj.start()
    obj.start()
    assert obj.status() == "running"
    worker.is_alive.side_effect = [True, False]
    gate.activate_privacy()
    assert obj.status() == "stopped"
    gate.deactivate_privacy()
    assert worker.start.call_count == 2
    worker.is_alive.side_effect = None
    obj.stop()
    gate.activate_privacy()
    gate.deactivate_privacy()
    assert obj.status() == "stopped"
    obj.restart()
    worker.is_alive.return_value = True
    with pytest.raises(c.PrivacyError):
        gate.activate_privacy()
    assert not gate.is_recording_permitted()


def test_partial_resume_cannot_commit(gate):
    from threading import Thread
    writes = Mock()
    workers = []
    def start():
        assert gate.can_configure() and gate._privacy_file.exists()
        worker = Thread(target=gate.record, args=(writes,))
        workers.append(worker)
        worker.start()
    gate.register_collector("first", Mock(), lambda: "stopped", start)
    gate.register_collector("second", Mock(), lambda: "stopped", Mock(side_effect=RuntimeError))
    gate.activate_privacy()
    with pytest.raises(c.PrivacyError):
        gate.deactivate_privacy()
    workers[0].join(2)
    assert not workers[0].is_alive() and gate._privacy_file.exists()
    writes.assert_not_called()


def test_queued_work_discarded(gate, monkeypatch):
    from threading import Event, Thread
    entered = Event()
    writes = Mock()
    original = gate.is_recording_permitted
    def checked():
        result = original()
        entered.set()
        return result
    monkeypatch.setattr(gate, "is_recording_permitted", checked)
    with gate.recording:
        worker = Thread(target=gate.record, args=(writes,))
        worker.start()
        assert entered.wait(1)
        gate.activate_privacy()
        gate.deactivate_privacy()
    worker.join(2)
    assert not worker.is_alive()
    writes.assert_not_called()


def test_bad_history_and_fallback(gate, monkeypatch, tmp_path):
    path = tmp_path/"fake"
    path.write_bytes(b"invalid sqlite")
    monkeypatch.setattr(config, "list_enabled_browsers", lambda: [dict(name="fake", path=str(path), kind="firefox")])
    monkeypatch.setattr(config, "get_excluded_domains", lambda: ["blocked.invalid"])
    obj = browser.BrowserHistoryCollector()
    assert obj._poll_once() == 0
    clock = obj._default_since("firefox")
    monkeypatch.setattr(browser, "time", SimpleNamespace(time_ns=lambda: (clock+20)*1000))
    rows = [("https://blocked.invalid", "", clock+1), ("https://demo.invalid", None, clock+2),
            ("https://demo.invalid", "again", clock+2), ("https://demo.invalid", "bad", None),
            ("https://demo.invalid", "third", clock+3), ("https://demo.invalid", "  ", clock+4)]
    monkeypatch.setattr(browser, "_read_firefox_visits", lambda *args: rows)
    ingest = Mock(side_effect=[None, ValueError, object()])
    monkeypatch.setattr(browser, "ingest_event", ingest)
    assert obj._poll_once() == 1
    assert ingest.call_count == 3


def test_configured_detection(gate, monkeypatch):
    detect = Mock(return_value=[{"name": "chosen"}, {"name": "other"}])
    monkeypatch.setattr(browser, "_detect", detect)
    monkeypatch.setattr(config, "get_enabled_browser_names", lambda: [])
    assert config.list_enabled_browsers() == []
    detect.assert_not_called()
    monkeypatch.setattr(config, "get_enabled_browser_names", lambda: ["chosen"])
    assert config.list_enabled_browsers() == [{"name": "chosen"}]
    gate.activate_privacy()
    assert config.list_enabled_browsers() == []
    detect.assert_called_once()


def test_watch_callback(gate, monkeypatch):
    handler = fs._Handler()
    record = Mock()
    monkeypatch.setattr(handler, "_record", record)
    handler._emit("sample", "test")
    record.assert_called_once_with("sample", "test")


def test_marker_disappears_before_resume(gate):
    gate.activate_privacy()
    gate._privacy_file.unlink()
    with pytest.raises(c.PrivacyError):
        gate.deactivate_privacy()
    assert "warning" in gate.get_status()
    gate.activate_privacy()
    assert "warning" not in gate.get_status()


def test_marker_replaced_before_resume(gate):
    gate.activate_privacy()
    gate._privacy_file.unlink()
    gate._privacy_file.mkdir()
    with pytest.raises(c.PrivacyError):
        gate.deactivate_privacy()
    assert not gate.is_recording_permitted()


def test_resume_after_repaired_storage(gate, monkeypatch):
    gate.activate_privacy()
    with monkeypatch.context() as m:
        m.setattr(Path, "unlink", Mock(side_effect=PermissionError))
        with pytest.raises(c.PrivacyError):
            gate.deactivate_privacy()
    assert gate._privacy_file.exists()
    gate.deactivate_privacy()
    assert gate.is_recording_permitted()


def test_config_routes(gate, monkeypatch, tmp_path):
    from backend.api.routes import tracking, browsers
    watch = Mock(return_value="stopped")
    monkeypatch.setattr(tracking, "filesystem_collector", SimpleNamespace(restart=Mock(), status=watch))
    monkeypatch.setattr(browsers, "browser_collector", SimpleNamespace(restart=Mock(), status=watch))
    monkeypatch.setattr(config, "list_watched_directories", lambda: [])
    monkeypatch.setattr(config, "add_watched_directory", Mock())
    monkeypatch.setattr(config, "set_enabled_browser_names", Mock())
    monkeypatch.setattr(browser, "_detect", lambda: [{"name": "fixture"}])
    api = client()
    assert api.post("/api/tracking/directories", json={"path": str(tmp_path/"missing")}).status_code == 400
    assert api.post("/api/tracking/directories", json={"path": str(tmp_path)}).status_code == 200
    result = api.post("/api/browsers/enabled", json={"names": ["fixture", "unknown"]})
    assert result.json()["enabled"] == ["fixture"]


def test_draining_blocks_new_work(gate):
    from threading import Thread
    work = Mock()
    with gate.recording:
        pause = Thread(target=gate.activate_privacy)
        pause.start()
        assert gate._draining.wait(1)
        assert not gate.is_recording_permitted()
        gate.record(work)
        assert pause.is_alive()
    pause.join(2)
    assert not pause.is_alive() and gate._privacy_file.is_file()
    work.assert_not_called()


def test_drain_between_check_and_lock(gate, monkeypatch):
    check = gate.is_recording_permitted
    def before_drain():
        allowed = check()
        gate._draining.set()
        return allowed
    monkeypatch.setattr(gate, "is_recording_permitted", before_drain)
    work = Mock()
    gate.record(work)
    work.assert_not_called()
