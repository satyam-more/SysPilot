"""
Provider registry — manages which provider is active.

Persists mode and API config to the provider_config table.
The agent loop calls get_active_provider() to get the current provider.
"""

from contextlib import contextmanager
from functools import partial, wraps
from threading import RLock
from datetime import datetime, timezone
from typing import Literal

from backend.database.db import get_connection
from backend.harness.providers.api_provider import APIProvider, PROVIDER_MODELS, endpoint, validate_key
from backend.harness.providers.base import ModelProvider, ProviderStatus
from backend.harness.providers.ollama_provider import OllamaProvider
from backend.security.keystore import delete_key, key_is_configured, mask_key, save_key

SUPPORTED_PROVIDERS = {
    name: {"name": label, "models": list(PROVIDER_MODELS[name]), "default_model": PROVIDER_MODELS[name][0]}
    for name, label in (("openai", "OpenAI"), ("groq", "Groq"))
}

# Zero is an unavailable sentinel, never a valid epoch. The high-water mark
# survives failed writes and reloads for the lifetime of this process.
_lock = RLock()
_epoch = 0
_writing = False
_selection_revision = 0
_current_mode: Literal["offline", "api"] = "offline"
_api_config: dict = {"provider": "openai", "model": "gpt-4o-mini", "key_ref": ""}


@contextmanager
def _read(expected=None):
    """Never queue a question behind a settings change and silently re-route it."""
    if not _lock.acquire(blocking=False):
        raise ValueError("Provider settings busy")
    try:
        if expected is not None and expected != _selection_revision:
            raise ValueError("Provider selection changed")
        yield
    finally:
        _lock.release()


def _changing(fn):
    """Serialize key and configuration changes, publishing only on success."""
    @wraps(fn)
    def update(*args, **kwargs):
        global _epoch, _selection_revision, _current_mode, _api_config, _writing
        with _lock:
            if _writing:
                raise ValueError("Nested provider update")
            _writing = True
            _epoch = max(_epoch, _selection_revision) + 1
            _selection_revision = 0
            try:
                result = fn(*args, **kwargs)
                # Only restore can return False (no usable saved selection).
                if result is not False:
                    _selection_revision = _epoch
                return result
            finally:
                _writing = False
                if not _selection_revision:
                    _current_mode = "offline"
                    _api_config = {"provider": "openai", "model": "gpt-4o-mini", "key_ref": ""}
    return update


@_changing
def _load_config() -> bool:
    """Restore the saved mode. A saved key alone never opts into hosted use."""
    global _current_mode, _api_config
    _current_mode = "offline"
    _api_config = {"provider": "openai", "model": "gpt-4o-mini", "key_ref": ""}
    row = get_connection().execute("SELECT * FROM provider_config WHERE id = 1").fetchone()
    if not row:
        return False
    # The existing writer stores the selected mode in persistent.
    offline = row["persistent"] == 0
    name = row["provider_name"]
    model = row["model"] if "model" in row.keys() else None
    if name not in PROVIDER_MODELS or row["key_ref"] != f"{name}_key":
        return offline
    if model not in PROVIDER_MODELS[name] or row["persistent"] not in (0, 1):
        return offline
    endpoint(name, model)
    _api_config = {"provider": name, "model": model, "key_ref": row["key_ref"]}
    if row["persistent"] == 1 and key_is_configured(name):
        _current_mode = "api"
    return offline or _current_mode == "api"


def selection_revision() -> int:
    """Zero when unavailable, otherwise a unique committed epoch."""
    return _selection_revision


def get_active_provider() -> ModelProvider:
    """Pin adapters and their future key reads to one committed epoch."""
    with _read():
        return _active()


def _active() -> ModelProvider:
    if not _selection_revision or _current_mode not in ("api", "offline"):
        raise ValueError("Select a provider mode first")
    if _current_mode == "api":
        endpoint(_api_config["provider"], _api_config["model"])
        if _api_config["key_ref"] != _api_config["provider"] + "_key":
            raise ValueError("Invalid provider binding")
        return APIProvider(
            provider=_api_config["provider"],
            model=_api_config["model"],
            key_ref=_api_config["key_ref"],
            guard=partial(_read, _selection_revision),
        )
    return OllamaProvider(guard=partial(_read, _selection_revision))


def capture_selection() -> tuple[int, ModelProvider | None]:
    with _read():
        revision = selection_revision()
        return revision, get_active_provider() if revision else None


def get_status() -> ProviderStatus:
    """Return current provider status without making a network call."""
    try:
        with _read():
            return _status()
    except ValueError:
        return ProviderStatus("offline", "", False, error="Provider selection unavailable")


def _status():
    from backend.security.keystore import storage_is_persistent

    model = _active().get_active_model()
    # Always report the REAL key state, regardless of mode. Previously this
    # hardcoded True in offline mode, which made the UI falsely claim a key
    # was configured when none existed.
    configured = bool(_api_config["key_ref"]) and key_is_configured(_api_config["provider"])
    persistent = configured and storage_is_persistent(_api_config["provider"])
    return ProviderStatus(
        mode=_current_mode,
        model=model,
        connected=False,  # not checked here — use health_check for that
        error=None,
        key_configured=configured,
        key_persistent=persistent,
    )


async def health_check() -> ProviderStatus:
    """Run the active provider's health check."""
    try:
        _, provider = capture_selection()
    except ValueError:
        provider = None
    if provider is None:
        return ProviderStatus("offline", "", False, error="Provider selection unavailable")
    return await provider.health_check()


@_changing
def set_mode(mode: Literal["offline", "api"]) -> None:
    """Set the active mode. Raises ValueError if switching to api with no key."""
    if mode not in ("api", "offline"):
        raise ValueError("Invalid mode")
    if mode == "api":
        name = _api_config["provider"]
        endpoint(name, _api_config["model"])
        if _api_config["key_ref"] != name + "_key" or not key_is_configured(name):
            raise ValueError("Cannot switch to API mode without a configured key")
    global _current_mode
    _current_mode = mode
    _persist()


@_changing
def set_api_config(provider: str, model: str, key: str) -> dict:
    """
    Save API key and update config. Automatically switches to API mode so the
    saved key is used immediately — the user does not need a separate toggle.
    Returns {"status": "saved", "masked_key": "sk-••••••••"}.
    """
    global _api_config, _current_mode
    endpoint(provider, model)
    validate_key(key)
    result = save_key(provider, key)
    if result.key_ref != provider + "_key":
        raise ValueError("Invalid stored key reference")
    _api_config = {
        "provider": provider,
        "model": model,
        "key_ref": result.key_ref,
    }
    # Auto-switch to API mode now that a key is configured.
    _current_mode = "api"
    _persist()
    return {"status": "saved", "masked_key": mask_key(key), "mode": "api"}


@_changing
def remove_api_key() -> None:
    """Delete the API key and reset to offline mode."""
    global _current_mode, _api_config
    key_ref = _api_config.get("key_ref", "")
    if key_ref:
        delete_key(key_ref)
    _current_mode = "offline"
    _api_config = {"provider": "openai", "model": "gpt-4o-mini", "key_ref": ""}
    _persist()


def get_providers() -> list[dict]:
    """Return list of supported providers and their models."""
    return [
        {"name": key, "models": val["models"]}
        for key, val in SUPPORTED_PROVIDERS.items()
    ]


def _persist() -> None:
    """Save current config to the provider_config table."""
    try:
        _write_config()
    except Exception:
        raise ValueError("Provider settings were not saved") from None


def _write_config() -> None:
    conn = get_connection()
    now = datetime.now(timezone.utc).isoformat()
    persistent = 1 if _current_mode == "api" else 0
    key_ref = _api_config.get("key_ref") or None
    conn.execute(
        """
        INSERT INTO provider_config (id, provider_name, model, key_ref, persistent, updated_at)
        VALUES (1, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            provider_name = excluded.provider_name,
            model = excluded.model,
            key_ref = excluded.key_ref,
            persistent = excluded.persistent,
            updated_at = excluded.updated_at
        """,
        (
            _api_config["provider"],
            _api_config.get("model"),
            key_ref,
            persistent,
            now,
        ),
    )
