"""Single-process privacy barrier. Workers only take the recording lock.

Lifecycle changes take the transition lock first. Close the recording gate
before stopping workers and never hold the recording lock across joins.
"""
import stat
import threading
import time
from functools import wraps
from pathlib import Path

_PRIVACY_FILE = Path.home() / ".config" / "syspilot" / "privacy_active"


class PrivacyError(RuntimeError):
    """Recording is blocked but a transition could not be verified."""


def _transition(fn):
    """Serialize state changes and status snapshots, never worker callbacks."""
    @wraps(fn)
    def serialized(self, *args, **kwargs):
        with self.transition:
            return fn(self, *args, **kwargs)
    return serialized


class PrivacyController:
    _instance = None
    _class_lock = threading.Lock()

    def __new__(cls):
        with cls._class_lock:
            if cls._instance is None:
                inst = super().__new__(cls)
                inst.transition = threading.RLock()
                inst.recording = threading.RLock()
                inst._privacy_file = _PRIVACY_FILE
                inst._collectors = {}
                inst._state = "paused"
                inst._draining = threading.Event()
                inst._verified = False
                inst._starting = None
                inst.epoch = 0
                inst.since_us = time.time_ns() // 1000
                try:
                    inst._verified = stat.S_ISREG(inst._privacy_file.lstat().st_mode)
                except FileNotFoundError:
                    inst._state = "active"
                except OSError:
                    pass  # Unknown marker state is private.
                cls._instance = inst
            return cls._instance

    def is_recording_permitted(self, source: str = "") -> bool:
        return self._state == "active" and not self._draining.is_set()

    def record(self, operation, *args):
        """Discard queued work crossing either side of a privacy transition."""
        epoch = self.epoch
        if not self.is_recording_permitted():
            return None
        with self.recording:
            if epoch != self.epoch or self._draining.is_set():
                return None
            return operation(*args)

    def _stop(self):
        failed = False
        for stop, status, _ in self._collectors.values():
            try:
                stop()
                if status() != "stopped":
                    failed = True
            except Exception:
                failed = True
        if failed:
            raise PrivacyError("Collector shutdown unverified")

    @_transition
    def activate_privacy(self) -> dict:
        # Stop admitting work immediately while a pre-existing transaction drains.
        self._draining.set()
        with self.recording:
            self._state = "paused"
            self._verified = False
            self.epoch += 1
            self._draining.clear()
        try:
            self._privacy_file.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive creation never follows a marker symlink.
            try:
                self._privacy_file.open("x").close()
            except FileExistsError:
                pass
            if not stat.S_ISREG(self._privacy_file.lstat().st_mode):
                raise PrivacyError("Invalid privacy marker")
        except OSError:
            raise PrivacyError("Pause persistence failed") from None
        finally:
            self._stop()
        self._verified = True
        return self.get_status()

    @_transition
    def deactivate_privacy(self) -> None:
        if self.is_recording_permitted():
            return
        # Resolve an earlier failure before touching configured data.
        if not self._verified:
            self.activate_privacy()
        self._stop()
        try:
            if not stat.S_ISREG(self._privacy_file.lstat().st_mode):
                raise PrivacyError("Invalid privacy marker")
            with self.recording:
                # Only the transition thread may discover configured browsers.
                # New workers cannot record until all starts and unlink succeed.
                self._starting = threading.get_ident()
                try:
                    for _, _, start in self._collectors.values():
                        if start:
                            start()
                    self._privacy_file.unlink()
                    self.since_us = time.time_ns() // 1000
                    self.epoch += 1
                    self._state = "active"
                finally:
                    self._starting = None
        except Exception:
            self._verified = False
            self._stop()
            raise PrivacyError("Resume failed") from None

    def can_configure(self):
        return self.is_recording_permitted() or self._starting == threading.get_ident()

    @_transition
    def register_collector(self, name, stop_fn, status_fn, start_fn=None):
        self._collectors[name] = (stop_fn, status_fn, start_fn)

    @_transition
    def get_status(self) -> dict:
        statuses = {}
        for name, (_, status, _) in self._collectors.items():
            try:
                statuses[name] = status()
            except Exception:
                statuses[name] = "error"
        result = {"state": self._state, "collectors": statuses}
        if self._state == "paused" and not self._verified:
            result["warning"] = "Pause unverified. Retry pause before restarting."
        return result

    @classmethod
    def _reset(cls):
        cls._instance = None


def lifecycle(fn):
    """Serialize collector reconfiguration with pause and resume."""
    @wraps(fn)
    def serialized(*args, **kwargs):
        with PrivacyController().transition:
            return fn(*args, **kwargs)
    return serialized


privacy_controller = PrivacyController()
