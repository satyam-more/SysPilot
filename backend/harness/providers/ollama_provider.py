"""Offline model provider. Only the fixed local Ollama service is supported."""
from contextlib import nullcontext

import httpx

from backend.harness.providers import transport
from backend.harness.providers.base import ModelProvider, ProviderStatus

_OLLAMA_BASE_URL = "http://localhost:11434"
_DEFAULT_MODEL = "qwen2.5:3b"


class OllamaProvider(ModelProvider):
    def __init__(self, model=_DEFAULT_MODEL, *, guard=nullcontext):
        self._model = model
        self._guard = guard

    def _endpoint(self):
        if _OLLAMA_BASE_URL != "http://localhost:11434" or self._model != _DEFAULT_MODEL:
            raise ValueError("Invalid local model or endpoint")
        return _OLLAMA_BASE_URL

    async def generate(self, messages, tools=None, max_tokens=1024):
        transport.validate_budget(max_tokens)
        payload = {"model": self._model, "messages": messages, "stream": False,
                   "options": {"num_predict": max_tokens}}
        result = await transport.request(self._endpoint(), "/api/chat", payload=payload, guard=self._guard)
        return transport.generation(result, hosted=False)

    async def health_check(self):
        status = ProviderStatus("offline", "", False, error="Local model unavailable")
        try:
            url = self._endpoint()
            status.model = self._model
            models = (await transport.request(url, "/api/tags", guard=self._guard)).get("models")
            if type(models) is list and any(type(m) is dict and m.get("name") == self._model for m in models):
                status.connected = True
                status.error = None
        except Exception:
            pass
        return status

    def get_active_model(self):
        return self._model
