"""Local synthetic provider-boundary failure reproductions; no real keys/network."""
import asyncio
import json
from unittest.mock import AsyncMock, Mock
import httpx
import pytest
from backend.harness.providers import api_provider as api

pytestmark=pytest.mark.asyncio

@pytest.fixture
def provider_fixture(monkeypatch):
    requests=[]
    handler=Mock()
    def transport(req):
        requests.append(req)
        return handler(req)
    cls=httpx.AsyncClient
    monkeypatch.setattr(api.httpx,"AsyncClient",lambda *a,**kw:cls(*a,**kw,transport=httpx.MockTransport(transport)))
    monkeypatch.setattr(api,"get_key",Mock(return_value="SYNTHETIC_KEY"))
    sleep=AsyncMock()
    monkeypatch.setattr(asyncio,"sleep",sleep)
    return requests,handler,sleep

async def test_unknown_provider_rejected_without_key_or_request(provider_fixture):
    requests,handler,sleep=provider_fixture
    handler.return_value=httpx.Response(200,json={"choices":[]})
    with pytest.raises((ValueError,api.ProviderUnavailableError,api.UntrustedEndpointError)):
        await api.APIProvider(provider="unknown",key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    assert not requests
    api.get_key.assert_not_called()

async def test_retry_after_is_bounded(provider_fixture):
    requests,handler,sleep=provider_fixture
    handler.side_effect=[httpx.Response(429,headers={"Retry-After":"999999999"}),httpx.Response(200,json={"choices":[]})]
    try:
        await api.APIProvider(key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    except (api.RateLimitError,api.ProviderUnavailableError):
        pass
    assert all(call.args[0] <= 5 for call in sleep.await_args_list)

async def test_bad_request_is_not_retried(provider_fixture):
    requests,handler,sleep=provider_fixture
    handler.return_value=httpx.Response(400,json={"error":"fixture bad request"})
    with pytest.raises(Exception):
        await api.APIProvider(key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    assert len(requests)==1

async def test_read_timeout_not_replayed(provider_fixture):
    requests,handler,sleep=provider_fixture
    handler.side_effect=httpx.ReadTimeout("fixture read failure")
    with pytest.raises(Exception):
        await api.APIProvider(key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    assert len(requests)==1

async def test_oversized_response_rejected(provider_fixture):
    requests,handler,sleep=provider_fixture
    handler.return_value=httpx.Response(200,json={"choices":[{"message":{"content":"x"*2_000_000}}]})
    with pytest.raises(Exception):
        await api.APIProvider(key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    assert len(requests)==1

async def test_health_redirect_not_connected(provider_fixture,monkeypatch):
    requests,handler,sleep=provider_fixture
    monkeypatch.setattr(api,"key_is_configured",lambda _:True)
    from backend.security import keystore
    monkeypatch.setattr(keystore,"storage_is_persistent",lambda _:False)
    handler.return_value=httpx.Response(302,headers={"Location":"https://fixture.invalid/redirect"})
    status=await api.APIProvider(key_ref="synthetic").health_check()
    assert not status.connected and len(requests)==1

async def test_oversized_stream_stops_reading(provider_fixture):
    requests,handler,sleep=provider_fixture
    class LongBody(httpx.AsyncByteStream):
        count=0
        closed=False
        async def __aiter__(self):
            for _ in range(64):
                self.count+=1
                yield b"x"*65536
        async def aclose(self):
            self.closed=True
    stream=LongBody()
    handler.return_value=httpx.Response(200,stream=stream)
    with pytest.raises(Exception):
        await api.APIProvider(key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    assert stream.closed and stream.count<64

async def test_redirect_message_never_echoes_location(provider_fixture):
    requests,handler,sleep=provider_fixture
    handler.return_value=httpx.Response(302,headers={"Location":"https://SYNTHETIC_PRIVATE.fixture.invalid/"})
    with pytest.raises(Exception) as err:
        await api.APIProvider(key_ref="synthetic").generate([{"role":"user","content":"fixture"}])
    assert "synthetic_private" not in str(err.value).lower() and len(requests)==1

@pytest.fixture
def local_provider_fixture(monkeypatch):
    from backend.harness.providers import ollama_provider as ollama
    handler=Mock()
    requests=[]
    settings=[]
    cls=httpx.AsyncClient
    def transport(req):
        requests.append(req)
        return handler(req)
    def client(*a,**kw):
        settings.append(dict(kw))
        return cls(*a,**kw,transport=httpx.MockTransport(transport))
    monkeypatch.setattr(ollama.httpx,"AsyncClient",client)
    return ollama,handler,requests,settings

async def test_ollama_health_no_proxy_and_no_prefix_match(local_provider_fixture):
    ollama,handler,requests,settings=local_provider_fixture
    handler.return_value=httpx.Response(200,json={"models":[{"name":"qwen2.5:3b-incorrect"}]})
    status=await ollama.OllamaProvider().health_check()
    assert not status.connected and len(requests)==1
    assert settings[0].get("trust_env") is False

async def test_ollama_health_malformed_json_fails_closed(local_provider_fixture):
    ollama,handler,requests,settings=local_provider_fixture
    handler.return_value=httpx.Response(200,json={"models":"SYNTHETIC_PRIVATE"})
    status=await ollama.OllamaProvider().health_check()
    assert not status.connected and "SYNTHETIC_PRIVATE" not in str(status)

async def test_ollama_generation_bounded_stream(local_provider_fixture):
    ollama,handler,requests,settings=local_provider_fixture
    class LongBody(httpx.AsyncByteStream):
        count=0
        closed=False
        async def __aiter__(self):
            for _ in range(64):
                self.count+=1
                yield b"x"*65536
        async def aclose(self):
            self.closed=True
    stream=LongBody()
    handler.return_value=httpx.Response(200,stream=stream)
    with pytest.raises(Exception):
        await ollama.OllamaProvider().generate([{"role":"user","content":"fixture"}])
    assert stream.closed and stream.count<64

async def test_pending_mode_change_cannot_route_with_old_revision(monkeypatch):
    """Simulate a settings write in flight while another system question starts."""
    from backend.harness.providers import provider_registry as reg
    monkeypatch.setattr(reg,"_current_mode","offline")
    monkeypatch.setattr(reg,"_selection_revision",7)
    monkeypatch.setattr(reg,"_api_config",{"provider":"openai","model":"gpt-4o-mini","key_ref":"openai_key"})
    monkeypatch.setattr(reg,"key_is_configured",lambda _:True)
    observed=[]
    def write():
        try:
            p=reg.get_active_provider()
            observed.append((reg.selection_revision(),type(p).__name__))
        except (ValueError,RuntimeError):
            observed.append((None,"blocked"))
    monkeypatch.setattr(reg,"_write_config",write)
    reg.set_mode("api")
    assert observed[0]!=(7,"APIProvider"),"Provider changed while previous revision remained current"
    assert reg.selection_revision()!=7
