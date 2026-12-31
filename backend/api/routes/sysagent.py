"""
System-agent REST routes for the web front end.

POST /api/sys/ask        — ask the system-health agent a question
POST /api/sys/confirm    — deny legacy confirmations
POST /api/sys/cancel     — acknowledge permanent revocation
GET  /api/sys/health     — quick read-only health snapshot (no model)

All require browser auth (Origin + session token).
"""

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.api.auth import validate_browser_request
from backend.api.routes import local_checks
from backend.mcp_server import diagnostics, sysagent

router = APIRouter(prefix="/api/sys", tags=["sysagent"])
router.include_router(local_checks.router)


class HistoryTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=12)


class CancelRequest(BaseModel, extra="forbid"):
    pending_id: str = Field(strict=True, pattern=r"^[a-zA-Z0-9_-]{1,64}$")


class ConfirmRequest(CancelRequest):
    question: str = Field(default="", max_length=1000)


@router.post("/ask")
async def ask(
    body: AskRequest,
    request: Request,
    _auth: None = Depends(validate_browser_request),
) -> dict:
    history = [{"role": t.role, "content": t.content} for t in body.history]
    return await sysagent.run_system_agent(body.question, history=history)


@router.post("/confirm")
async def confirm(
    body: ConfirmRequest,
    request: Request,
    _auth: None = Depends(validate_browser_request),
) -> dict:
    raise HTTPException(403, "System actions are disabled.")


@router.post("/cancel")
async def cancel(body: CancelRequest, _auth: None = Depends(validate_browser_request)) -> dict:
    # No staging store or executor exists. Every legacy ID is already revoked.
    return {"status": "revoked"}


@router.get("/health")
def health(
    request: Request,
    _auth: None = Depends(validate_browser_request),
) -> dict:
    return diagnostics.get_system_health()
