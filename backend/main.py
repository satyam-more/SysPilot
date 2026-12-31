"""
SysPilot backend — FastAPI application entry point.

Run with:
    source .venv/bin/activate
    uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 --no-proxy-headers
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from backend.api.loopback import loopback_guard, dev_token
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.api.auth import get_session_token, init_auth
from backend.api.routes.ask import router as ask_router
from backend.api.routes.events import router as events_router
from backend.api.routes.model_settings import router as model_router
from backend.api.routes.privacy import router as privacy_router
from backend.api.routes.tracking import router as tracking_router
from backend.api.routes.browsers import router as browsers_router
from backend.api.routes.sysagent import router as sysagent_router
from backend.collectors.filesystem import filesystem_collector
from backend.collectors.browser_history import browser_collector

from backend.database.db import init_db
from backend.harness.providers import provider_registry
from backend.privacy.controller import PrivacyError, privacy_controller

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    # Initialise DB
    init_db()
    logger.info("Database ready.")

    # Load provider config from DB
    provider_registry._load_config()
    logger.info("Provider registry loaded.")

    # Initialise auth (writes shell token file)
    init_auth()
    logger.info("Session token generated (in-memory only).")
    logger.info("Shell token written to ~/.config/syspilot/shell_token")
    # Register the filesystem collector with the privacy controller so it
    # halts on privacy activation, then start it (watches configured dirs).
    privacy_controller.register_collector(
        "filesystem",
        stop_fn=filesystem_collector.suspend,
        status_fn=filesystem_collector.status,
        start_fn=filesystem_collector.resume,
    )
    privacy_controller.register_collector(
        "browser",
        stop_fn=browser_collector.suspend,
        status_fn=browser_collector.status,
        start_fn=browser_collector.resume,
    )
    filesystem_collector.start()
    browser_collector.start()
    logger.info("Collectors initialised.")

    try:
        yield
    finally:
        filesystem_collector.stop()
        browser_collector.stop()


app = FastAPI(
    title="SysPilot",
    description="Linux system health and troubleshooting API",
    version="0.1.0",
    lifespan=lifespan,
)

app.middleware("http")(loopback_guard)
app.get("/api/dev-token")(dev_token)

@app.exception_handler(PrivacyError)
async def privacy_failure(request, exc):
    return JSONResponse(status_code=503, content={
        "detail": "Recording blocked. Privacy transition failed. Check storage before restarting."
    })


# Register routers
app.include_router(events_router)
app.include_router(privacy_router)
app.include_router(model_router)
app.include_router(ask_router)
app.include_router(tracking_router)
app.include_router(browsers_router)
app.include_router(sysagent_router)

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "syspilot"}


# ---------------------------------------------------------------------------
# Serve the built frontend (desktop / production mode)
# ---------------------------------------------------------------------------
# When frontend/dist exists (after `npm run build`), the backend serves the
# React app same-origin and injects the real session token into index.html.
# This removes the CORS/dev-token race entirely — the token is present in the
# HTML before any JS runs.

_FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def _serve_index() -> HTMLResponse:
    """Read index.html and inject the session token into the meta tag."""
    index_path = _FRONTEND_DIST / "index.html"
    html = index_path.read_text(encoding="utf-8")
    token = get_session_token()
    # Replace the empty meta content with the real token.
    html = html.replace(
        '<meta name="tb-session" content="" id="tb-session-token" />',
        f'<meta name="tb-session" content="{token}" id="tb-session-token" />',
    )
    # Fallback for minified/reordered attributes.
    if f'content="{token}"' not in html:
        html = html.replace(
            'name="tb-session" content=""',
            f'name="tb-session" content="{token}"',
        )
    return HTMLResponse(content=html, headers={"Cache-Control": "no-store"})


if _FRONTEND_DIST.exists():
    # Mount static assets (JS/CSS bundles) at /assets.
    app.mount(
        "/assets",
        StaticFiles(directory=str(_FRONTEND_DIST / "assets")),
        name="assets",
    )

    @app.get("/", response_class=HTMLResponse)
    def serve_root() -> HTMLResponse:
        return _serve_index()

    # SPA fallback — any non-API path returns index.html so client routing works.
    @app.get("/{full_path:path}", response_class=HTMLResponse)
    def serve_spa(full_path: str) -> HTMLResponse:
        if full_path.split("/", 1)[0] in {"api", "mcp-server", "mcp"}:
            raise HTTPException(404)
        return _serve_index()

else:
    @app.get("/")
    def root() -> dict:
        return {
            "message": "SysPilot API is running. Frontend not built yet — "
            "run `npm run build` in frontend/. See /docs for endpoints."
        }
