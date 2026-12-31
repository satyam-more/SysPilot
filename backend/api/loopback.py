"""Only accept same-origin loopback traffic, including the Vite proxy."""
import os
from ipaddress import ip_address

from fastapi import HTTPException, Request, Response

from backend.api.auth import allowed, get_session_token


def _local_peer(peer: object) -> bool:
    """Validate the ASGI TCP peer before considering browser headers."""
    if not isinstance(peer, (tuple, list)) or len(peer) != 2:
        return False
    address, port = peer
    if type(port) is not int or not 1 <= port <= 65535:
        return False
    if not isinstance(address, str) or "%" in address:
        return False
    try:
        return ip_address(address).is_loopback
    except ValueError:
        return False


async def loopback_guard(request: Request, call_next):
    headers = request.headers
    host = "http://" + headers.get("host", "")
    if not _local_peer(request.scope.get("client")):
        return Response(status_code=403)
    if "forwarded" in headers or "x-forwarded-for" in headers:
        return Response(status_code=403)
    if (len(headers.getlist("host")) != 1 or not allowed(host)
            or headers.getlist("origin") not in ([], [host])
            or headers.getlist("sec-fetch-site") not in ([], ["none"], ["same-origin"])):
        return Response(status_code=403)
    response = await call_next(request)
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def dev_token(response: Response) -> dict:
    if os.getenv("SYSPILOT_DEV") != "1":
        raise HTTPException(404)
    response.headers["Cache-Control"] = "no-store"
    return {"token": get_session_token()}
