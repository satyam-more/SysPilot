"""Synthetic system-agent boundaries. No collector, command, credential or provider access."""
import asyncio
import json
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from fastapi import FastAPI

from backend.api import auth
from backend.api.routes import sysagent as route
from backend.harness.providers import provider_registry as pr, api_provider as api
from backend.harness.providers.ollama_provider import OllamaProvider
from backend.mcp_server import agent_tools as tools, sysagent as agent

PRIVATE = "PRIVATE_FIXTURE"
NAME = "get_system_health"
pytestmark = pytest.mark.asyncio


def text(raw="DONE"):
    return {"message": {"content": raw}}


def call(name=NAME, args="{}", cid="a", local=False):
    item = {"function": {"name": name, "arguments": args}, "id": cid}
    msg = {"message": {"tool_calls": [item]}}
    return msg if local else {"choices": [msg]}


@pytest.fixture
def model(monkeypatch):
    provider = Mock(generate=AsyncMock(side_effect=[call(), text()]))
    monkeypatch.setattr(pr, "_selection_revision", 1)
    monkeypatch.setattr(pr, "get_active_provider", Mock(return_value=provider))
    monkeypatch.setattr(tools, "execute", Mock(return_value={
        "cpu": {"percent": 47.5}, "detail": PRIVATE, "matches": [{"name": PRIVATE}],
        "online": True, "mode": "disabled", "available_mb": 1024,
    }))
    return provider.generate


async def ask(valid=True, **extra):
    app = FastAPI()
    app.include_router(route.router)
    headers = {"Origin": "http://localhost:8000", "X-Session-Token": auth.get_session_token()} if valid else {}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://fixture") as client:
        return await client.post("/api/sys/ask", headers=headers, json={"question": "CPU?", **extra})


async def test_browser(model):
    response = await ask(history=[{"role": "user", "content": "health"},
                                  {"role": "assistant", "content": PRIVATE}])
    assert response.status_code == 200
    data = response.json()
    assert data["tool_calls"] == [{"tool": NAME}] and data["pending_action"] is None
    assert "cpu.percent: 47.5" in data["answer"] and "matches returned: 1" in data["answer"]
    last = model.await_args.kwargs
    assert last["messages"][-1]["role"] == "tool"
    assert PRIVATE not in response.text + json.dumps(last)
    assert "47.5" not in json.dumps(last)
    assert last["max_tokens"] == 512
    assert not agent.EXCLUDED.intersection(t["function"]["name"] for t in last["tools"])
    pr.get_active_provider.assert_called_once()


async def test_denied(model):
    assert (await ask(False)).status_code in (401, 403)
    assert (await ask(history=[{"role": "system", "content": PRIVATE}])).status_code == 422
    model.assert_not_awaited()


@pytest.mark.parametrize("bad", [
    None, {}, {"choices": []}, {"choices": {}}, {"choices": [text(), text()]},
    {"choices": [text()], **text()}, {"choices": [{"finish_reason": "length", **text()}]},
    {"done": False, **text()}, {"done_reason": "length", **text()},
    {"message": {"role": "system", "content": PRIVATE}}, {"message": {"tool_calls": {}}},
    {"message": {"tool_calls": [1, 2]}}, {"message": {"tool_calls": [{}], "content": PRIVATE}},
    {"message": {"tool_calls": [{"type": "other"}]}}, {"message": {"reasoning": PRIVATE}},
    text(""), text("x" * 17000), text("I measured 1% CPU"), text('{"tool":"x"}'),
    text('{"tool":"get_system_health","input":{}} trailing'), text('{"tool":"x","tool":"x"}'),
    text('{"tool":"get_system_health","input":{},"extra":1}'),
    call(args="{broken"), call(args=[]), call(args=" " * 4100), call(args={"unknown": PRIVATE}),
    call(cid="bad id"), call(cid=None), call("not_real"), call("get_large_files"),
    call("propose_action", {"command": PRIVATE}), call("generate_fix_guide", {"problem": PRIVATE}),
    call("propose_file_write", {"path": "~/fixture", "content": PRIVATE}),
    call("confirm_and_apply"), call("list_running_processes", {"limit": True}),
    RuntimeError(PRIVATE), httpx.ConnectError(PRIVATE),
])
async def test_reject_before_dispatch(model, bad):
    model.side_effect = [bad]
    result = await agent.run_system_agent("q")
    assert not result["tool_calls"] and result["pending_action"] is None
    assert PRIVATE not in json.dumps(result) and "1%" not in result["answer"]
    tools.execute.assert_not_called()
    model.assert_awaited_once()


@pytest.mark.parametrize("bad", [None, [], {"error": PRIVATE}, {"status": "unavailable"},
                                 {"available": False}, dict.fromkeys(range(65)), {"detail": PRIVATE}])
async def test_no_raw_failure(model, bad):
    tools.execute.return_value = bad
    result = await agent.run_system_agent("q")
    assert PRIVATE not in json.dumps(result)
    assert "available" in result["answer"]


@pytest.mark.parametrize("second", [call(cid="b"), call("get_battery"), call("propose_action", {"command": "x"})])
async def test_no_replay(model, second):
    model.side_effect = [call(), second]
    assert (await agent.run_system_agent("q"))["pending_action"] is None
    tools.execute.assert_called_once()


async def test_budget(model):
    model.side_effect = [call(name, cid=str(i)) for i, name in enumerate(
        [NAME, "get_battery", "get_gpu", "get_cpu_info", "get_memory_details"])]
    result = await agent.run_system_agent("q")
    assert len(result["tool_calls"]) == 4 and model.await_count == 5
    assert sum(a.kwargs["max_tokens"] for a in model.await_args_list) == 2560


@pytest.mark.parametrize("question,history", [
    (" ", []), ("x" * 1001, []), ("q", [{"role": "system", "content": "x"}]),
    ("q", [{"role": "user", "content": "x" * 4001}]),
    ("q", [{"role": "user", "content": "界" * 4000}] * 6),
])
async def test_budget_input(model, question, history):
    await agent.run_system_agent(question, history)
    model.assert_not_awaited()


@pytest.mark.parametrize("during", ["model", "tool"])
async def test_mode_change(model, during):
    def switch(*args, **kwargs):
        pr._selection_revision += 1
        return call() if during == "model" else {"count": 1}

    (model if during == "model" else tools.execute).side_effect = switch
    assert not (await agent.run_system_agent("q"))["tool_calls"]
    model.assert_awaited_once()
    assert tools.execute.call_count == int(during == "tool")


@pytest.mark.parametrize("boundary", ["MODEL_SECONDS", "REQUEST_SECONDS", "READ_SECONDS", "cancel"])
async def test_deadline(model, monkeypatch, boundary):
    started = asyncio.Event()

    async def stall(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()

    if boundary == "READ_SECONDS":
        monkeypatch.setattr(asyncio, "to_thread", stall)
    else:
        model.side_effect = stall
    if boundary == "cancel":
        task = asyncio.create_task(agent.run_system_agent("q"))
        await asyncio.wait_for(started.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    else:
        monkeypatch.setattr(agent, boundary, 0.03)
        assert not (await agent.run_system_agent("q"))["tool_calls"]
        assert started.is_set()


@pytest.mark.parametrize("name", sorted(tools._TOOLS))
async def test_each_registry_entry(monkeypatch, name):
    target = Mock(return_value={"count": 1})
    monkeypatch.setitem(tools._TOOLS[name], "fn", target)
    schema = tools._TOOLS[name]["parameters"]
    assert schema["additionalProperties"] is False
    assert "error" in tools.execute(name, {"extra": "x"})
    target.assert_not_called()
    args = {key: "~/fixture" if key == "path" else "fixture" for key in schema.get("required", [])}
    assert tools.execute(name, args) == {"count": 1}
    target.assert_called_once_with(**args)


@pytest.mark.parametrize("name,args", [
    ("get_process_by_name", {}), ("get_process_by_name", {"name": 12}),
    ("get_process_by_name", {"name": " "}), ("get_process_by_name", {"name": "x" * 129}),
    ("get_process_by_name", {"name": "a\nb"}), ("get_top_cpu_processes", {"limit": 31}),
    ("list_running_processes", {"limit": "4"}), ("list_running_processes", {"limit": 0}),
    ("list_running_processes", {"sort_by": "unknown"}), ("get_large_files", {"path": "/"}),
    ("get_large_files", {"path": "~/../other"}), ("unknown", {}), ([], {}), (NAME, None),
])
async def test_bad_inputs(name, args):
    with pytest.raises(ValueError):
        tools.validate(name, args)


async def test_dispatch(monkeypatch):
    tools.validate("list_running_processes", {"sort_by": "cpu", "limit": 50})
    target = Mock(side_effect=RuntimeError(PRIVATE))
    monkeypatch.setitem(tools._TOOLS[NAME], "fn", target)
    assert tools.execute(NAME, {}) == {"error": "Tool unavailable"}
    assert tools.execute("get_cpu_pressure", {"x": 1}) == {"error": "Expected an empty object"}
    for code in (0, 1):
        assert PRIVATE not in await agent.interpret_command_result(PRIVATE, PRIVATE, PRIVATE, code)


@pytest.mark.parametrize("kind", ["local", "fenced", "native", "api", "api_text", "429", "timeout"])
async def test_wire(monkeypatch, model, kind):
    hosted = kind in {"api", "api_text", "429", "timeout"}
    client = httpx.AsyncClient
    bodies = []

    def transport(req):
        assert req.url.host == ("api.openai.com" if hosted else "localhost")
        bodies.append(json.loads(req.content))
        if kind == "429":
            return httpx.Response(429, headers={"Retry-After": "100"})
        if kind == "timeout":
            raise httpx.ReadTimeout(PRIVATE)
        raw = json.dumps({"tool": NAME, "input": {}})
        if len(bodies) > 1:
            reply = text("Invented health claim")
        elif kind == "native":
            reply = call(args={}, cid=None, local=True)
        elif kind == "api":
            return httpx.Response(200, json=call())
        elif kind == "fenced":
            reply = text("```json\n" + raw + "\n```")
        else:
            reply = text(raw)
        return httpx.Response(200, json={"choices": [reply]} if hosted else reply)

    def factory(**kw):
        if not hosted:
            assert kw["trust_env"] is False
        return client(transport=httpx.MockTransport(transport), **kw)

    monkeypatch.setattr(httpx, "AsyncClient", factory)
    monkeypatch.setattr(api, "get_key", Mock(return_value="fixture"))
    pr.get_active_provider.return_value = api.APIProvider(key_ref="openai_key") if hosted else OllamaProvider()
    result = await agent.run_system_agent("q")
    assert PRIVATE not in json.dumps(bodies) and "Invented" not in result["answer"]
    if kind in {"429", "timeout"}:
        assert len(bodies) == 1
        tools.execute.assert_not_called()
    else:
        assert len(bodies) == 2 and "47.5" in result["answer"]
        last = bodies[-1]["messages"][-1]
        assert last["role"] == "tool" and ("tool_call_id" in last) == hosted
        assert "47.5" not in json.dumps(bodies)
    assert api.get_key.called == hosted


@pytest.mark.parametrize("saved,key,expected", [
    (None, False, None), (0, True, OllamaProvider), (1, True, api.APIProvider), (1, False, None),
])
async def test_reload(monkeypatch, saved, key, expected):
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = None if saved is None else {
        "persistent": saved, "provider_name": "openai", "key_ref": "openai_key", "model": "gpt-4o-mini",
    }
    for field in ("_current_mode", "_selection_revision", "_api_config"):
        monkeypatch.setattr(pr, field, getattr(pr, field))
    monkeypatch.setattr(pr, "get_connection", lambda: conn)
    monkeypatch.setattr(pr, "key_is_configured", Mock(return_value=key))
    pr._load_config()
    if expected:
        assert isinstance(pr.get_active_provider(), expected)
    else:
        assert "Check this computer" in (await agent.run_system_agent("q"))["answer"]
    if saved == 0:
        pr.key_is_configured.assert_not_called()
    before = pr.selection_revision()
    pr.set_mode("offline")
    assert pr.selection_revision() > before
    assert isinstance(pr.get_active_provider(), OllamaProvider)
    with pytest.raises(ValueError):
        pr.set_api_config("unknown", "fixture", "fixture")


async def test_real_wrappers_only_with_stubs(monkeypatch):
    for name, spec in tools._TOOLS.items():
        if name in tools._LOCAL_TOOLS:
            continue
        module = (tools.actions if name.startswith("propose_") else
                  tools.fixes if name == "generate_fix_guide" else tools.diagnostics)
        stub = Mock(return_value={"count": 1})
        monkeypatch.setattr(module, name, stub)
        args = {key: "~/fixture" if key == "path" else "fixture"
                for key in spec["parameters"].get("required", [])}
        assert tools.execute(name, args) == {"count": 1}
        stub.assert_called_once()


@pytest.mark.parametrize("failure", ["timeout", "500", "429", "integer", "date", "missing"])
async def test_adapter_never_replays(monkeypatch, failure):
    """All workflows use one attempt. No network or delays."""
    requests = []
    client = httpx.AsyncClient

    def reply(req):
        requests.append(req)
        if failure == "timeout":
            raise httpx.ReadTimeout(PRIVATE)
        headers = {"integer": {"Retry-After": "1"}, "date": {"Retry-After": "ignored"}}
        return httpx.Response(500 if failure == "500" else 429, headers=headers.get(failure, {}))

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(reply), **kw))
    monkeypatch.setattr(asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(api, "get_key", Mock(return_value="fixture"))
    provider = api.APIProvider(key_ref="" if failure == "missing" else "openai_key")
    with pytest.raises((api.InvalidAPIKeyError, api.ModelTimeoutError, api.ProviderUnavailableError)):
        await provider.generate([])
    assert len(requests) == (0 if failure == "missing" else 1)


@pytest.mark.parametrize("provider,key", [(None, None), ("unknown", "fixture"), ("openai", "")])
async def test_invalid_saved_provider(monkeypatch, provider, key):
    for field in ("_current_mode", "_selection_revision", "_api_config"):
        monkeypatch.setattr(pr, field, getattr(pr, field))
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {
        "provider_name": provider, "key_ref": key, "persistent": 1, "model": "fixture",
    }
    monkeypatch.setattr(pr, "get_connection", lambda: conn)
    monkeypatch.setattr(pr, "key_is_configured", Mock(return_value=False))
    monkeypatch.setattr(pr, "save_key", Mock(return_value=Mock(key_ref="groq_key")))
    monkeypatch.setattr(pr, "mask_key", lambda key: "masked")
    pr._load_config()
    assert not pr.selection_revision()
    with pytest.raises(ValueError):
        pr.set_mode("api")
    pr.set_api_config("groq", "openai/gpt-oss-20b", "fixture")
    assert isinstance(pr.get_active_provider(), api.APIProvider)
    pr.key_is_configured.return_value = True
    pr.set_mode("api")
    assert conn.execute.call_args.args[1][3] == 1


@pytest.mark.parametrize("suppressed", [False, True])
async def test_local_transport_failure_never_falls_back(monkeypatch, model, suppressed):
    from unittest.mock import MagicMock
    context = MagicMock()
    context.__aenter__.return_value.stream = Mock(side_effect=httpx.ConnectError(PRIVATE))
    context.__aexit__.return_value = suppressed
    monkeypatch.setattr(httpx, "AsyncClient", Mock(return_value=context))
    monkeypatch.setattr(api, "get_key", Mock(side_effect=AssertionError))
    pr.get_active_provider.return_value = OllamaProvider()
    answer = await agent.run_system_agent("q")
    assert PRIVATE not in json.dumps(answer) and not answer["tool_calls"]
    pr.get_active_provider.assert_called_once()
    context.__aenter__.return_value.stream.assert_called_once()
    api.get_key.assert_not_called()
    tools.execute.assert_not_called()


@pytest.mark.parametrize("nested", [False, True])
async def test_ambiguous_call(model, nested):
    reply = call()
    outer = reply["choices"][0]["message"]["tool_calls"][0]
    (outer["function"] if nested else outer)["tool"] = NAME
    model.side_effect = [reply]
    await agent.run_system_agent("q")
    tools.execute.assert_not_called()


@pytest.mark.parametrize("question,name,output,expected", [
    ("Which process uses RAM?", "list_running_processes",
     {"processes": [{"name": "fixture_browser", "memory_mb": 512}]}, "fixture_browser"),
    ("Which graphics driver is in use?", "get_gpu",
     {"gpus": [{"driver": "amdgpu", "name": PRIVATE}]}, "amdgpu"),
    ("Which idle governor is active?", "get_cpu_idle_governor",
     {"status": "ok", "governor": "menu"}, "governor: menu"),
    ("What is my CPU quota?", "get_cgroup_cpu_quota",
     {"status": "ok", "quota_us": None, "period_us": 100000}, "unlimited CPU time"),
])
async def test_local_report_route(model, question, name, output, expected):
    tools.execute.return_value = output
    model.side_effect = [call(name), text(PRIVATE)]
    response = await ask(question=question, history=[{"role": "assistant", "content": "prior_fixture"}])
    assert response.status_code == 200 and expected in response.json()["answer"]
    assert PRIVATE not in response.text
    assert response.json()["tool_calls"] == [{"tool": name}]
    for req in model.await_args_list:
        wire = json.dumps(req.kwargs["messages"])
        assert all(x not in wire for x in (expected, PRIVATE, "prior_fixture", "100000", "512"))
