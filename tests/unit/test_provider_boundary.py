"""All provider requests go through an in-memory transport and synthetic key store."""
import asyncio
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI

from backend.api import auth
from backend.api.routes import model_settings
from backend.harness.providers import api_provider as api, ollama_provider as local
from backend.harness.providers import provider_registry as pr, transport as net
from backend.security import keystore

pytestmark = pytest.mark.asyncio
PRIVATE = "PRIVATE_FIXTURE"
MODEL = "gpt-4o-mini"
OLLAMA = "qwen2.5:3b"
REF = "openai_key"
CHAT = [{"role": "user", "content": "fixture"}]


class Body(httpx.AsyncByteStream):
    def __init__(self, *parts):
        self.parts = parts
        self.count = 0
        self.closed = False

    async def __aiter__(self):
        for chunk in self.parts:
            self.count += 1
            if chunk is None:
                await asyncio.Event().wait()
            yield chunk

    async def aclose(self):
        self.closed = True


@pytest.fixture
def wire(monkeypatch):
    client = httpx.AsyncClient
    requests, settings = [], []
    handler = Mock()

    def handle(req):
        requests.append(req)
        return handler(req)

    def make(**kwargs):
        if "transport" in kwargs:
            assert isinstance(kwargs["transport"], httpx.ASGITransport)
            return client(**kwargs)
        settings.append(kwargs)
        return client(**kwargs, transport=httpx.MockTransport(handle))

    monkeypatch.setattr(httpx, "AsyncClient", make)
    monkeypatch.setattr(keystore, "get_key", Mock(return_value="dummy_key"))
    monkeypatch.setattr(keystore, "storage_is_persistent", Mock(return_value=False))
    monkeypatch.setattr(pr, "key_is_configured", Mock(return_value=True))
    monkeypatch.setattr(pr, "save_key", Mock(return_value=Mock(key_ref=REF)))
    monkeypatch.setattr(pr, "delete_key", Mock())
    monkeypatch.setattr(pr, "get_connection", Mock())
    for attr in ("_api_config", "_current_mode", "_selection_revision"):
        monkeypatch.setattr(pr, attr, getattr(pr, attr))
    yield requests, handler
    for kw in settings:
        assert kw["trust_env"] is False and kw["follow_redirects"] is False
    for req in requests:
        assert req.headers["accept-encoding"] == "identity"
        assert ("authorization" in req.headers) == (req.url.host != "localhost")


def adapter(hosted):
    return api.APIProvider(key_ref=REF) if hosted else local.OllamaProvider()


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("health", [True, False])
@pytest.mark.parametrize("status", [301, 302, 307, 400, 401, 403, 404, 408, 429, 500, 502, 503, 529])
async def test_one_exchange(wire, hosted, health, status):
    seen, handler = wire
    body = Body(b"never read")
    handler.return_value = httpx.Response(status, stream=body, headers={
        "Location": "https://private_fixture.invalid/", "Retry-After": "9" * 1000,
    })
    provider = adapter(hosted)
    if health:
        result = await provider.health_check()
        assert not result.connected and PRIVATE.lower() not in str(result).lower()
    else:
        expected = {429: net.RateLimitError, 401: net.InvalidAPIKeyError,
                    403: net.InvalidAPIKeyError}.get(status, net.ProviderUnavailableError)
        with pytest.raises(expected) as error:
            await provider.generate(CHAT)
        assert PRIVATE.lower() not in str(error.value).lower()
    assert len(seen) == 1 and body.closed and body.count == 0


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("health", [True, False])
@pytest.mark.parametrize("headers", [
    {"Content-Encoding": "gzip"}, {"Content-Encoding": "br"}, {"Content-Encoding": "gzip, identity"},
    {"Content-Length": "999999999"}, {"Content-Length": "-1"}, {"Content-Length": "0" * 12},
    {"Content-Length": "3"}, {},
])
async def test_early_close(wire, hosted, health, headers):
    seen, handler = wire
    parts = [b"{}"] if headers else [b"x" * 65536] * 64
    body = Body(*parts)
    handler.return_value = httpx.Response(200, headers=headers, stream=body)
    if health:
        assert not (await adapter(hosted).health_check()).connected
    else:
        with pytest.raises(net.MalformedResponseError):
            await adapter(hosted).generate(CHAT)
    assert body.closed and len(seen) == 1
    assert body.count == (1 if headers.get("Content-Length") == "3" else 0 if headers else 5)


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("health", [True, False])
async def test_slow_stream_deadline(monkeypatch, wire, hosted, health):
    seen, handler = wire
    body = Body(b"{", None)
    handler.return_value = httpx.Response(200, stream=body)
    monkeypatch.setattr(net, "HEALTH_SECONDS" if health else "GENERATION_SECONDS", .05)
    if health:
        assert not (await adapter(hosted).health_check()).connected
    else:
        with pytest.raises(net.ModelTimeoutError):
            await adapter(hosted).generate(CHAT)
    assert body.closed and len(seen) == 1


async def test_cancel_closes(wire):
    seen, handler = wire
    body = Body(None)
    handler.return_value = httpx.Response(200, stream=body)
    task = asyncio.create_task(adapter(True).generate(CHAT))
    async with asyncio.timeout(1):
        while not body.count:
            await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert body.closed and len(seen) == 1


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("data", [
    b"[]", b"null", b"{", b"{}", b"\xff", b'{"error":"PRIVATE_FIXTURE"}', b'{"x":NaN}',
    b'{"a":1,"a":2}', b'{"n":1e999}', b'{"message":{},"choices":[{"message":{}}]}',
    b'{"choices":[{}]}', b'{"choices":[null]}', b'{"message":{},"done":false}',
])
async def test_malformed(wire, hosted, data):
    seen, handler = wire
    handler.return_value = httpx.Response(200, stream=Body(data))
    with pytest.raises(net.MalformedResponseError) as exc:
        await adapter(hosted).generate(CHAT)
    assert PRIVATE not in str(exc.value) and len(seen) == 1


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("found", [True, False])
async def test_exact_model(wire, hosted, found):
    seen, handler = wire
    key, label, model = ("data", "id", MODEL) if hosted else ("models", "name", OLLAMA)
    handler.return_value = httpx.Response(200, json={key: [None, {label: model if found else model + "-extra"}]})
    result = await adapter(hosted).health_check()
    assert result.connected is found and result.model == model
    assert seen[0].method == "GET" and len(seen) == 1


@pytest.mark.parametrize("params", [
    {"provider": "unknown"}, {"provider": "groq", "model": MODEL}, {"model": None},
    {"model": "unlisted"}, {"key_ref": "groq_key"}, {"key_ref": "../x"}, {"key_ref": "unexpected"},
    {"key_ref": ""}, {"key_ref": None}, {"key_ref": "openai_key\n"},
])
async def test_invalid_binding_no_keystore_or_wire(wire, params):
    instance = api.APIProvider(**{"key_ref": REF, **params})
    with pytest.raises((ValueError, net.InvalidAPIKeyError)):
        await instance.generate(CHAT)
    assert not (await instance.health_check()).connected
    keystore.get_key.assert_not_called()
    assert not wire[0]


@pytest.mark.parametrize("hosted", [True, False])
async def test_endpoint_before_key(monkeypatch, wire, hosted):
    if hosted:
        monkeypatch.setitem(api._VALIDATED_ENDPOINTS, "openai", api._VALIDATED_ENDPOINTS["groq"])
    else:
        monkeypatch.setattr(local, "_OLLAMA_BASE_URL", "http://localhost:1234")
    with pytest.raises((api.UntrustedEndpointError, ValueError)):
        await adapter(hosted).generate(CHAT)
    assert not (await adapter(hosted).health_check()).connected
    assert not wire[0]
    keystore.get_key.assert_not_called()


@pytest.mark.parametrize("key", ["", "x\ny", "a b", "x" * 501, None, RuntimeError(PRIVATE)])
async def test_key_boundary(wire, key):
    keystore.get_key.side_effect = [key]
    with pytest.raises(net.InvalidAPIKeyError) as err:
        await adapter(True).generate(CHAT)
    assert PRIVATE not in str(err.value) and not wire[0]


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("amount", [-1, True, "100", 4097])
async def test_invalid_budget(wire, amount, hosted):
    with pytest.raises(ValueError):
        await adapter(hosted).generate(CHAT, max_tokens=amount)
    assert not wire[0]
    keystore.get_key.assert_not_called()


async def test_groq_only(wire):
    instance = api.APIProvider("groq", "openai/gpt-oss-20b", "groq_key")
    body = Body(b'{"choices":[{"message":', b'{"content":"ok"}}]}')
    wire[1].return_value = httpx.Response(200, stream=body)
    result = await instance.generate(CHAT, tools=[{"type": "function"}])
    assert result["choices"][0]["message"]["content"] == "ok"
    keystore.get_key.assert_called_once_with("groq_key")
    assert str(wire[0][0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert body.closed


@pytest.mark.parametrize("hosted", [True, False])
async def test_transport_exception(wire, hosted):
    wire[1].side_effect = httpx.ConnectError(PRIVATE)
    with pytest.raises(net.ProviderUnavailableError) as exc:
        await adapter(hosted).generate(CHAT)
    assert PRIVATE not in str(exc.value) and len(wire[0]) == 1


@pytest.mark.parametrize("changes", [
    {"provider_name": "bad"}, {"model": "missing"}, {"key_ref": "groq_key"}, {"persistent": 2},
])
async def test_invalid_restore(wire, changes):
    row = dict(provider_name="openai", model=MODEL, key_ref=REF, persistent=1)
    pr.get_connection.return_value.execute.return_value.fetchone.return_value = {**row, **changes}
    pr._load_config()
    assert not pr.selection_revision()
    assert not (await pr.health_check()).connected
    with pytest.raises(ValueError):
        pr.get_active_provider()
    pr.key_is_configured.assert_not_called()
    assert not wire[0]


async def test_settings_flow(wire):
    app = FastAPI()
    app.include_router(model_settings.router)
    headers = {"Origin": "http://localhost:8000", "X-Session-Token": auth.get_session_token()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://fixture/api/model/",
                                 headers=headers) as client:
        data = {"provider": "openai", "model": MODEL, "key": PRIVATE}
        assert (await client.post("api-key", json={**data, "model": "other"})).status_code == 400
        pr.save_key.assert_not_called()
        pr.save_key.side_effect = RuntimeError(PRIVATE)
        error = await client.post("api-key", json=data)
        assert error.status_code == 500 and PRIVATE not in error.text
        pr.save_key.side_effect = None
        assert (await client.post("api-key", json=data)).status_code == 200
        assert (await client.get("status")).json()["mode"] == "api"
        assert (await client.get("providers")).status_code == 200
        assert not wire[0]
        wire[1].return_value = httpx.Response(200, json={"data": [{"id": MODEL}]})
        assert (await client.post("test-connection")).json()["success"]
        assert len(wire[0]) == 1
        assert (await client.post("mode", json={"mode": "offline"})).status_code == 200
        assert pr.get_active_provider().get_active_model() == OLLAMA
        assert (await client.delete("api-key")).status_code == 204
        assert (await client.post("mode", json={"mode": "api"})).status_code == 400
        assert len(wire[0]) == 1


async def test_fail_closed_on_config_error(wire):
    pr.save_key.return_value.key_ref = "groq_key"
    with pytest.raises(ValueError):
        pr.set_api_config("openai", MODEL, PRIVATE)
    with pytest.raises(ValueError):
        pr.set_mode("unknown")
    pr.save_key.return_value.key_ref = REF
    pr.get_connection.side_effect = OSError(PRIVATE)
    with pytest.raises(ValueError):
        pr.set_api_config("openai", MODEL, PRIVATE)
    assert not pr.selection_revision() and not wire[0]


async def test_settings_no_implicit_health():
    page = (Path(__file__).resolve().parents[2] / "frontend/src/pages/SettingsPage.tsx").read_text()
    assert page.count("modelAPI.testConnection()") == 1
    assert "modelAPI.testConnection()" in page.split("const testConnection = async () => {")[1]


@pytest.mark.parametrize("mode", ["offline", "api"])
async def test_settings_preserve_cancellation(monkeypatch, wire, mode):
    monkeypatch.setattr(pr, "set_mode", Mock(side_effect=asyncio.CancelledError))
    monkeypatch.setattr(pr, "set_api_config", Mock(side_effect=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):
        model_settings.set_mode(model_settings.SetModeRequest(mode=mode), None)
    with pytest.raises(asyncio.CancelledError):
        model_settings.save_api_key(model_settings.SaveKeyRequest(provider="openai", model=MODEL, key=PRIVATE), None)
    assert not wire[0]


async def test_reject_corrupt_in_memory_reference(wire):
    pr._selection_revision = 1
    pr._current_mode = "api"
    pr._api_config = dict(provider="openai", model=MODEL, key_ref="groq_key")
    with pytest.raises(ValueError):
        pr.get_active_provider()
    keystore.get_key.assert_not_called()
    assert not wire[0]


async def test_unlisted_local_model(wire):
    provider = local.OllamaProvider("qwen2.5:3b-cloud")
    with pytest.raises(ValueError):
        await provider.generate(CHAT)
    assert not (await provider.health_check()).connected and not wire[0]


@pytest.mark.parametrize("hosted", [True, False])
async def test_invalid_listing(wire, hosted):
    wire[1].return_value = httpx.Response(200, json={"data": PRIVATE, "models": PRIVATE})
    status = await adapter(hosted).health_check()
    assert not status.connected and PRIVATE not in str(status)


@pytest.mark.parametrize("hosted", [True, False])
async def test_cancel_health(wire, hosted):
    wire[1].side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        await adapter(hosted).health_check()
    assert len(wire[0]) == 1


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("message", [{}, {"content": None}, {"content": 5}, {"tool_calls": []},
                                      {"role": "system", "content": "fixture"}])
async def test_invalid_message(wire, hosted, message):
    payload = {"message": message}
    wire[1].return_value = httpx.Response(200, json={"choices": [payload]} if hosted else payload)
    with pytest.raises(net.MalformedResponseError):
        await adapter(hosted).generate(CHAT)


@pytest.mark.parametrize("step", ["credential", "database", "delete"])
async def test_unpublished_settings_block_reads(monkeypatch, wire, step):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor

    pr.set_api_config("openai", MODEL, PRIVATE)
    before, stale = pr.capture_selection()
    entered, release = Event(), Event()

    def pause(*args):
        entered.set()
        assert release.wait(5)
        return Mock(key_ref=REF)

    target = {"credential": "save_key", "database": "_write_config", "delete": "delete_key"}[step]
    monkeypatch.setattr(pr, target, pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = (pool.submit(pr.remove_api_key) if step == "delete"
                   else pool.submit(pr.set_api_config, "openai", MODEL, "next_fixture"))
        try:
            assert entered.wait(5)
            assert not pr.selection_revision()
            assert not pr.get_status().key_configured
            assert not (await pr.health_check()).connected
            with pytest.raises(ValueError):
                pr.capture_selection()
            with pytest.raises(ValueError):
                await stale.generate(CHAT)
            assert not (await stale.health_check()).connected
            keystore.get_key.assert_not_called()
            assert not wire[0]
        finally:
            release.set()
        pending.result(timeout=5)
    assert pr.selection_revision() > before


async def test_failed_save_and_reload_never_reuse_epochs(monkeypatch, wire):
    monkeypatch.setattr(pr, "_selection_revision", 1)
    pr._api_config = {"provider": "openai", "model": MODEL, "key_ref": REF}
    pr._current_mode = "api"
    initial, stale = pr.capture_selection()
    conn = pr.get_connection.return_value
    conn.execute.side_effect = OSError(PRIVATE)
    with pytest.raises(ValueError):
        pr.set_api_config("openai", MODEL, "rotated")
    assert pr.selection_revision() == 0
    with pytest.raises(ValueError):
        pr.get_active_provider()
    conn.execute.side_effect = None
    pr.set_api_config("openai", MODEL, "rotated_again")
    second, previous = pr.capture_selection()
    conn.execute.return_value.fetchone.return_value = {
        "provider_name": "openai", "model": MODEL, "key_ref": REF, "persistent": 1,
    }
    pr._load_config()
    assert initial < second < pr.selection_revision()
    for provider in (stale, previous):
        with pytest.raises(ValueError):
            await provider.generate(CHAT)
        assert not (await provider.health_check()).connected
    keystore.get_key.assert_not_called()
    assert not wire[0]


@pytest.mark.parametrize("hosted", [True, False])
@pytest.mark.parametrize("health", [True, False])
async def test_rotation_after_capture_before_dispatch(wire, monkeypatch, hosted, health):
    if hosted:
        pr.set_api_config("openai", MODEL, PRIVATE)
    else:
        pr.set_mode("offline")
    revision, pinned = pr.capture_selection()
    factory = httpx.AsyncClient

    def rotate(**kwargs):
        pr.set_api_config("openai", MODEL, "rotated")
        return factory(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", rotate)
    if health:
        assert not (await pinned.health_check()).connected
    else:
        with pytest.raises(net.ProviderUnavailableError):
            await pinned.generate(CHAT)
    assert pr.selection_revision() > revision and not wire[0]
    assert keystore.get_key.call_count == int(hosted)


async def test_response_after_mode_switch_is_discarded(wire):
    pr.set_api_config("openai", MODEL, PRIVATE)
    pinned = pr.get_active_provider()

    def change_mode(req):
        pr.set_mode("offline")
        return httpx.Response(200, json={"choices": [{"message": {"content": PRIVATE}}]})

    wire[1].side_effect = change_mode
    with pytest.raises(net.ProviderUnavailableError) as error:
        await pinned.generate(CHAT)
    assert PRIVATE not in str(error.value)
    assert len(wire[0]) == 1
    assert isinstance(pr.get_active_provider(), local.OllamaProvider)


async def test_nested_writer_cannot_publish_early(wire, monkeypatch):
    def write():
        with pytest.raises(ValueError):
            pr.set_mode("offline")
        assert pr.capture_selection() == (0, None)
    monkeypatch.setattr(pr, "_write_config", write)
    pr.set_api_config("openai", MODEL, PRIVATE)
    assert isinstance(pr.get_active_provider(), api.APIProvider)
    assert not wire[0]


async def test_offline_without_binding_after_failed_write(wire):
    pr.set_mode("offline")
    pr.remove_api_key()
    status = pr.get_status()
    assert not status.key_configured and not status.key_persistent
    assert status.model == OLLAMA
    pr.set_api_config("openai", MODEL, PRIVATE)
    pr.key_is_configured.return_value = False
    with pytest.raises(ValueError):
        pr.set_mode("api")
    assert not pr.get_status().key_configured
    assert not (await pr.health_check()).connected
    assert not wire[0]


async def test_two_writers_publish_in_order(monkeypatch, wire):
    from threading import Event
    from concurrent.futures import ThreadPoolExecutor

    pr.set_mode("offline")
    start = pr.selection_revision()
    first, second, release = Event(), Event(), Event()
    writes = []

    def write():
        assert not pr.selection_revision()
        writes.append(pr._current_mode)
        if len(writes) == 1:
            first.set()
            assert release.wait(5)

    def switch():
        second.set()
        pr.set_mode("offline")

    monkeypatch.setattr(pr, "_write_config", write)
    with ThreadPoolExecutor(max_workers=2) as pool:
        hosted = pool.submit(pr.set_api_config, "openai", MODEL, PRIVATE)
        try:
            assert first.wait(5)
            offline = pool.submit(switch)
            assert second.wait(5)
            assert writes == ["api"] and not offline.done()
        finally:
            release.set()
        hosted.result(timeout=5)
        offline.result(timeout=5)
    revision, provider = pr.capture_selection()
    assert writes == ["api", "offline"] and revision >= start + 2
    assert isinstance(provider, local.OllamaProvider)
    assert not wire[0]


async def test_corrupt_mode_cannot_capture(wire):
    pr._selection_revision = 7
    pr._current_mode = "unknown"
    with pytest.raises(ValueError):
        pr.capture_selection()
    assert not pr.get_status().key_configured
    assert not wire[0]
