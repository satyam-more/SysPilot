"""Synthetic regression targets for independent authorization boundaries."""
from unittest.mock import Mock, AsyncMock
from pathlib import Path
import httpx
import pytest
from fastapi import FastAPI
from backend.mcp_server import actions, tools as mcp_tools, sysagent
from backend.api import auth
from backend.api.routes import sysagent as route

def test_mcp_has_no_direct_confirmation_path(monkeypatch):
    executed=Mock(return_value={"status":"ok"})
    monkeypatch.setattr(actions,"confirm_and_apply",executed)
    # No actual command or real pending ID; prove the MCP path cannot call apply.
    fn=getattr(mcp_tools,"confirm_and_apply",None)
    if callable(fn):
        try: fn("synthetic-only-id")
        except (PermissionError,ValueError,RuntimeError): pass
    executed.assert_not_called()

def test_sibling_prefix_not_inside_allowed_root(monkeypatch,tmp_path):
    home=tmp_path/"home";home.mkdir()
    sibling=tmp_path/"home-other";sibling.mkdir()
    monkeypatch.setattr(actions,"_WRITE_ROOT",home)
    assert not actions._write_allowed(str(sibling/"synthetic.txt"))

def test_create_mode_never_overwrites_existing_fixture(monkeypatch,tmp_path):
    fake_home=tmp_path/"home";fake_home.mkdir()
    existing=fake_home/"fixture.txt";existing.write_text("original fixture")
    monkeypatch.setattr(actions,"_WRITE_ROOT",fake_home)
    actions.clear_pending_writes()
    proposal=actions.propose_file_write(str(existing),"new synthetic fixture",mode="create")
    if proposal.get("pending_id"):
        result=actions.confirm_file_write(proposal["pending_id"])
        assert result.get("status")!="ok" or existing.read_text()=="original fixture"
    assert existing.read_text()=="original fixture"

@pytest.mark.asyncio
async def test_cancel_route_revokes_pending_id(monkeypatch):
    apply=Mock(return_value={"status":"ok","stdout":"synthetic"})
    monkeypatch.setattr(actions,"confirm_and_apply",apply)
    monkeypatch.setattr(actions,"confirm_file_write",Mock(return_value={"status":"error","message":"No matching pending file write"}))
    monkeypatch.setattr(sysagent,"interpret_command_result",AsyncMock(return_value="synthetic"))
    app=FastAPI();app.include_router(route.router)
    headers={"Origin":"http://localhost:8000","X-Session-Token":auth.get_session_token()}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://fixture") as client:
        response=await client.post("/api/sys/cancel",headers=headers,json={"pending_id":"synthetic-only"})
        assert response.status_code!=404,"Dismissal must have a server-side revocation route"

@pytest.mark.asyncio
async def test_local_browser_token_not_returned_to_foreign_origin():
    from backend import main
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url="http://fixture") as client:
        result=await client.get("/api/dev-token",headers={"Origin":"http://untrusted.invalid","Host":"untrusted.invalid"})
        assert result.status_code>=400 and auth.get_session_token() not in result.text

@pytest.mark.asyncio
async def test_untrusted_host_cannot_request_browser_api_with_forged_origin():
    from backend import main
    # Authentication headers intentionally fixture-only; host gate should reject.
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app),base_url="http://untrusted.invalid") as client:
        result=await client.get("/api/model/providers",headers={"Origin":"http://localhost:8000","X-Session-Token":auth.get_session_token()})
        assert result.status_code>=400

def test_pending_command_never_auto_applies_in_read_only_preview(monkeypatch):
    run=Mock(return_value=Mock(returncode=0,stdout="fixture",stderr=""))
    monkeypatch.setattr(actions.subprocess,"run",run)
    actions.clear_pending()
    proposal=actions.propose_action("echo synthetic","fixture")
    if proposal.get("pending_id"):
        actions.confirm_and_apply(proposal["pending_id"])
    run.assert_not_called()
    actions.clear_pending()

@pytest.mark.asyncio
async def test_remote_peer_cannot_claim_loopback_host_for_dev_token(monkeypatch):
    from backend import main
    monkeypatch.setenv("SYSPILOT_DEV","1")
    # Synthetic ASGI peer, no sockets; a Host header is not source authentication.
    transport=httpx.ASGITransport(app=main.app,client=("192.0.2.5",45678))
    async with httpx.AsyncClient(transport=transport,base_url="http://127.0.0.1:8000") as client:
        result=await client.get("/api/dev-token")
        assert result.status_code>=400 and auth.get_session_token() not in result.text

@pytest.mark.asyncio
async def test_remote_peer_cannot_reuse_loopback_host_token():
    from backend import main
    transport=httpx.ASGITransport(app=main.app,client=("192.0.2.5",45678))
    async with httpx.AsyncClient(transport=transport,base_url="http://127.0.0.1:8000") as client:
        result=await client.get("/api/model/providers",headers={"X-Session-Token":auth.get_session_token()})
        assert result.status_code>=400
