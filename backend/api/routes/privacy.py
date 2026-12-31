"""
Privacy API routes.

POST /api/privacy/pause   — activate privacy mode
POST /api/privacy/resume  — deactivate privacy mode
GET  /api/privacy/status  — current state + collector acknowledgment

All mutable endpoints require browser auth (Origin + session token).
"""

from fastapi import APIRouter, Depends, Request

from backend.api.auth import validate_browser_request
from backend.privacy.controller import PrivacyController

router = APIRouter(prefix="/api/privacy", tags=["privacy"])


@router.post("/pause")
def pause(
    request: Request,
    _auth: None = Depends(validate_browser_request),
) -> dict:
    """Activate privacy mode. Drops all subsequent ingestion until resumed."""
    return PrivacyController().activate_privacy()


@router.post("/resume")
def resume(_auth: None = Depends(validate_browser_request)) -> dict:
    PrivacyController().deactivate_privacy()
    return {"state": "active"}


@router.get("/status")
def status(_auth: None = Depends(validate_browser_request)) -> dict:
    return PrivacyController().get_status()
