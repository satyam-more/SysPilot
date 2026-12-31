"""Independent synthetic privacy boundaries: never read actual browser/file history."""
from contextlib import contextmanager
from threading import Event, Thread
from unittest.mock import Mock
from types import SimpleNamespace
import pytest

from backend.privacy import controller
from backend.memory import events
from backend.memory.models import EventCreate

def new_fixture(monkeypatch,tmp_path):
    marker=tmp_path/"privacy_active"
    monkeypatch.setattr(controller,"_PRIVACY_FILE",marker)
    monkeypatch.setattr(controller.PrivacyController,"_instance",None)
    obj=controller.PrivacyController()
    return obj,marker

def test_persisted_pause_survives_fresh_controller(monkeypatch,tmp_path):
    obj,marker=new_fixture(monkeypatch,tmp_path)
    obj.activate_privacy()
    assert marker.exists()
    controller.PrivacyController._reset()
    restarted=controller.PrivacyController()
    assert not restarted.is_recording_permitted("filesystem")
    assert restarted.get_status()["state"]=="paused"

def test_acknowledged_pause_prevents_later_commit(monkeypatch,tmp_path):
    obj,marker=new_fixture(monkeypatch,tmp_path)
    entered,release,finished,paused=Event(),Event(),Event(),Event()
    writes=[]
    errors=[]
    @contextmanager
    def transaction():
        entered.set()
        if not release.wait(2):raise RuntimeError("fixture timed out")
        yield SimpleNamespace(execute=lambda *a,**k:writes.append(a[0]))
    monkeypatch.setattr(events,"_transaction",transaction)
    def writer():
        try:
            events.ingest_event(EventCreate(source="filesystem",event_type="fixture",title="SYNTHETIC"))
        except BaseException as exc:errors.append(exc)
        finally:finished.set()
    def pause():
        try:obj.activate_privacy()
        except BaseException as exc:errors.append(exc)
        finally:paused.set()
    t=Thread(target=writer);t.start()
    assert entered.wait(1)
    pt=Thread(target=pause);pt.start()
    try:
        replied_before_commit=paused.wait(.25)
    finally:
        release.set();t.join(2);pt.join(2)
    assert not errors and finished.is_set() and paused.is_set()
    assert not (replied_before_commit and writes),"Privacy pause acknowledged before a later event write"

def test_collector_start_blocked_while_privacy_paused(monkeypatch,tmp_path):
    obj,_=new_fixture(monkeypatch,tmp_path)
    obj.activate_privacy()
    from backend.collectors import filesystem
    # No real watched directories or observer start.
    monkeypatch.setattr(filesystem,"list_watched_directories",Mock(return_value=[str(tmp_path)]))
    fake=Mock()
    monkeypatch.setattr(filesystem,"Observer",Mock(return_value=fake))
    inst=filesystem.FilesystemCollector()
    inst.start()
    fake.start.assert_not_called()

def test_browser_poll_does_not_enumerate_history_while_paused(monkeypatch,tmp_path):
    obj,_=new_fixture(monkeypatch,tmp_path)
    obj.activate_privacy()
    from backend.collectors import browser_history as b
    lookup=Mock(return_value=[])
    monkeypatch.setattr(b.tracking_config,"list_enabled_browsers",lookup)
    monkeypatch.setattr(b.tracking_config,"get_excluded_domains",lambda:[])
    assert b.BrowserHistoryCollector()._poll_once()==0
    lookup.assert_not_called()
