"""Hosted adapters restricted to approved provider, model and key bindings."""
import re
from contextlib import nullcontext

import httpx  # Shared HTTP client seam for transport fixtures.

from backend.harness.providers import transport
from backend.harness.providers.base import ModelProvider, ProviderStatus
from backend.harness.providers.transport import (
    InvalidAPIKeyError, MalformedResponseError, ModelTimeoutError, ProviderUnavailableError, RateLimitError,
)
from backend.security import keystore
from backend.security.endpoint_validator import UntrustedEndpointError, validate_provider_url
from backend.security.keystore import key_is_configured

PROVIDER_MODELS = {
    "openai": ("gpt-4o-mini", "gpt-4o", "gpt-4-turbo"),
    "groq": ("openai/gpt-oss-120b", "openai/gpt-oss-20b"),
}
_PROVIDER_ENDPOINTS = {
    "openai": "https://api.openai.com/v1",
    "groq": "https://api.groq.com/openai/v1",
}
_VALIDATED_ENDPOINTS = {name: validate_provider_url(url) for name, url in _PROVIDER_ENDPOINTS.items()}


def endpoint(provider, model):
    if type(provider) is not str or provider not in PROVIDER_MODELS or model not in PROVIDER_MODELS[provider]:
        raise ValueError("Unsupported provider or model")
    url = _VALIDATED_ENDPOINTS.get(provider)
    if url != _PROVIDER_ENDPOINTS[provider]:
        raise UntrustedEndpointError("Invalid provider endpoint")
    return validate_provider_url(url)


def validate_key(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9._-]{1,500}", value):
        raise InvalidAPIKeyError("Invalid API key format")


def get_key(provider, reference):
    """The system keystore has exactly one reserved reference per provider."""
    if reference != provider + "_key":
        raise InvalidAPIKeyError("Invalid provider key reference")
    try:
        return keystore.get_key(reference)
    except Exception:
        raise InvalidAPIKeyError("Provider key unavailable") from None


class APIProvider(ModelProvider):
    def __init__(self, provider="openai", model="gpt-4o-mini", key_ref="", *, guard=nullcontext):
        self._provider = provider
        self._model = model
        self._guard = guard
        self._key_ref = key_ref

    def _credentials(self):
        url = endpoint(self._provider, self._model)
        ref = self._key_ref
        if (type(ref) is not str or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", ref)
                or (ref.endswith("_key") and ref != self._provider + "_key")):
            raise InvalidAPIKeyError("Invalid key reference")
        with self._guard():
            key = get_key(self._provider, ref)
        validate_key(key)
        return url, key

    async def generate(self, messages, tools=None, max_tokens=1024):
        transport.validate_budget(max_tokens)
        payload = {"model": self._model, "messages": messages, "max_tokens": max_tokens}
        if tools:
            payload["tools"] = tools
        url, key = self._credentials()
        result = await transport.request(url, "/chat/completions", payload=payload, key=key, guard=self._guard)
        return transport.generation(result, hosted=True)

    async def health_check(self):
        status = ProviderStatus("api", "", False, error="Provider connection unavailable")
        try:
            url, key = self._credentials()
            status.model = self._model
            status.key_configured = True
            status.key_persistent = keystore.storage_is_persistent(self._provider)
            result = await transport.request(url, "/models", key=key, guard=self._guard)
            models = result.get("data")
            if type(models) is list and any(type(m) is dict and m.get("id") == self._model for m in models):
                status.connected = True
                status.error = None
        except Exception:
            pass
        return status

    def get_active_model(self):
        return self._model
