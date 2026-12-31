"""Fixed, authenticated browser checks. No agent, generic dispatcher or raw logs."""
import math
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from backend.api.auth import validate_browser_request
from backend.mcp_server import diagnostics
from backend.mcp_server.system_report import DRIVERS, _safe_name

router = APIRouter()
Kind = Literal["ram", "ram-names", "graphics", "warnings"]


class Evidence(BaseModel):
    kind: Kind
    rows: list[str]


def _rows(kind: Kind) -> list[str]:
    if kind == "warnings":
        result = diagnostics.get_kernel_errors()
        count = result.get("count")
        if "status" in result or type(count) is not int or not 0 <= count <= 15:
            return []
        return [f"Kernel warning or error lines in sample: {count}"]
    if kind == "graphics":
        items = diagnostics.get_gpu().get("gpus")
        if not isinstance(items, list):
            return []
        rows = []
        for i, gpu in enumerate(items[:8], 1):
            if not isinstance(gpu, dict):
                continue
            driver = gpu.get("driver")
            label = driver if type(driver) is str and driver in DRIVERS else "unknown"
            rows.append(f"Adapter {i} · kernel driver {label}")
        return rows
    items = diagnostics.list_running_processes(limit=5, sort_by="memory")["processes"]
    ranked = []
    for item in items[:5]:
        if not isinstance(item, dict):
            continue
        size = item.get("memory_mb")
        if type(size) in (int, float) and 0 < size < 2**53 and math.isfinite(size):
            name = _safe_name(item.get("name")) if kind == "ram-names" else "Process"
            ranked.append((size, name))
    return [f"{name} · {size:.1f} MiB" for size, name in sorted(ranked, reverse=True)]


@router.get("/checks/{kind}", dependencies=[Depends(validate_browser_request)])
def check(kind: Kind, request: Request, response: Response) -> Evidence:
    if request.url.query:
        raise HTTPException(400, "Unexpected options")
    response.headers["Cache-Control"] = "no-store"
    try:
        rows = _rows(kind)
    except Exception:
        rows = []
    return Evidence(kind=kind, rows=rows)
