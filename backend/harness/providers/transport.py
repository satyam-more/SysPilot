"""Single-attempt JSON exchanges shared by hosted and loopback adapters."""
import asyncio
import json
from contextlib import nullcontext

import httpx

MAX_BYTES = 256 * 1024
HEALTH_SECONDS = 10.0
GENERATION_SECONDS = 30.0


class ProviderUnavailableError(Exception):
    pass


class InvalidAPIKeyError(ProviderUnavailableError):
    pass


class RateLimitError(ProviderUnavailableError):
    retry_after = None  # No automatic retry or interpretation of provider headers.


class ModelTimeoutError(ProviderUnavailableError):
    pass


class MalformedResponseError(ProviderUnavailableError):
    pass


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def _invalid_number(_):
    raise ValueError


async def _body(response):
    status = response.status_code
    if status in (401, 403):
        raise InvalidAPIKeyError("Provider authentication failed")
    if status == 429:
        raise RateLimitError("Provider rate limit reached")
    if status != 200:
        raise ProviderUnavailableError("Provider request failed")
    if response.headers.get("content-encoding", "identity").lower() != "identity":
        raise MalformedResponseError("Compressed responses are unsupported")
    length = response.headers.get("content-length")
    if length is not None and (len(length) > 9 or not length.isdecimal() or int(length) > MAX_BYTES):
        raise MalformedResponseError("Invalid response length")
    data = bytearray()
    # Only identity encoding was admitted. Never buffer a compressed expansion.
    chunks = response.aiter_bytes() if response.is_stream_consumed else response.aiter_raw()
    async for block in chunks:
        if len(block) > MAX_BYTES - len(data):
            raise MalformedResponseError("Response too large")
        data.extend(block)
    if length is not None and len(data) != int(length):
        raise MalformedResponseError("Incomplete response")
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_number)
        if type(obj) is dict and "error" not in obj:
            json.dumps(obj, allow_nan=False)
            return obj
    except (ValueError, RecursionError):
        pass
    raise MalformedResponseError("Invalid provider response")


async def request(base_url, path, *, payload=None, key=None, guard=nullcontext):
    async def before_send(_request):
        # HTTPX invokes this after client setup, immediately before dispatch.
        # Do not hold a synchronous lock over network I/O.
        with guard():
            pass

    timeout = HEALTH_SECONDS if payload is None else GENERATION_SECONDS
    headers = {"Accept-Encoding": "identity"}
    if key is not None:
        headers["Authorization"] = "Bearer " + key
    try:
        async with asyncio.timeout(timeout):
            async with httpx.AsyncClient(base_url=base_url, trust_env=False, follow_redirects=False,
                                         event_hooks={"request": [before_send]},
                                         timeout=httpx.Timeout(timeout)) as client:
                method = "GET" if payload is None else "POST"
                async with client.stream(method, path, headers=headers, json=payload) as response:
                    result = await _body(response)
                    with guard():
                        return result
    except ProviderUnavailableError:
        raise
    except (TimeoutError, httpx.TimeoutException):
        raise ModelTimeoutError("Provider request timed out") from None
    except Exception:
        raise ProviderUnavailableError("Provider request failed") from None
    raise ProviderUnavailableError("Provider response missing")


def generation(obj, hosted):
    if hosted:
        choices = obj.get("choices")
        if type(choices) is not list or len(choices) != 1 or type(choices[0]) is not dict or "message" in obj:
            raise MalformedResponseError("Invalid provider choice")
        obj_msg = choices[0]
    else:
        if "choices" in obj or obj.get("done", True) is not True:
            raise MalformedResponseError("Invalid local reply")
        obj_msg = obj
    msg = obj_msg.get("message")
    if type(msg) is not dict or msg.get("role", "assistant") != "assistant":
        raise MalformedResponseError("Missing provider message")
    calls = msg.get("tool_calls")
    if not (type(calls) is list and calls) and not (type(msg.get("content")) is str and msg["content"].strip()):
        raise MalformedResponseError("Empty provider message")
    return obj


def validate_budget(max_tokens):
    if type(max_tokens) is not int or not 1 <= max_tokens <= 4096:
        raise ValueError("Invalid generation budget")
