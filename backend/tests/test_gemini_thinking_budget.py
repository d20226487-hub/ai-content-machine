"""Gemini thinking budget + timeout.

gemini-4 rejects ``thinkingConfig.thinkingBudget`` with HTTP 400 ("use thinking
level instead"). Known families are skipped up front; an unknown model that
answers with that 400 is retried once without the budget and remembered.
Both Gemini transports (Vertex and AI Studio) share the behaviour.
"""
from __future__ import annotations

import asyncio
from unittest.mock import patch

import httpx
import pytest

from app.providers import gemini_common
from app.providers.ai_studio import AIStudioProvider
from app.providers.base import GenerationParams
from app.providers.gemini_common import GEMINI_HTTP_TIMEOUT, accepts_thinking_budget
from app.providers.vertex_ai import VertexAIProvider

_OK = {
    "candidates": [{"content": {"parts": [{"text": "hi"}]}, "finishReason": "STOP"}],
    "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 1},
}
_REJECT = (
    '{"error": {"code": 400, "message": "Thinking budget is not supported for '
    'this model. Use thinking level instead.", "status": "INVALID_ARGUMENT"}}'
)


class _FakeClient:
    """Stands in for httpx.AsyncClient; replies from a script, records bodies."""

    def __init__(self, replies, sink):
        self._replies = list(replies)
        self.sink = sink

    def __call__(self, *args, **kwargs):
        self.sink["timeout"] = kwargs.get("timeout")
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, params=None, headers=None, json=None):
        import copy
        self.sink.setdefault("bodies", []).append(copy.deepcopy(json))
        status, payload = self._replies.pop(0)
        req = httpx.Request("POST", url)
        if isinstance(payload, str):
            return httpx.Response(status, text=payload, request=req)
        return httpx.Response(status, json=payload, request=req)


@pytest.fixture(autouse=True)
def _clear_learned():
    gemini_common._NO_THINKING_BUDGET_LEARNED.clear()
    yield
    gemini_common._NO_THINKING_BUDGET_LEARNED.clear()


def _vertex():
    return VertexAIProvider(
        api_key="", default_model="gemini-3.6-flash",
        extra_config={"service_account_json": "{}", "project_id": "p", "location": "global"},
    )


def _studio():
    return AIStudioProvider(api_key="k", default_model="gemini-3.6-flash", extra_config={})


def _run(provider, module, model, replies, budget=512):
    sink: dict = {}
    fake = _FakeClient(replies, sink)
    with patch(f"app.providers.{module}.httpx.AsyncClient", fake), \
         patch("app.providers.vertex_ai._mint_vertex_access_token", return_value="tok"):
        res = asyncio.run(provider.generate(
            "x", model=model,
            params=GenerationParams(max_output_tokens=100, thinking_budget=budget),
        ))
    return res, sink


PROVIDERS = [(_vertex, "vertex_ai"), (_studio, "ai_studio")]


@pytest.mark.parametrize("model,ok", [
    ("gemini-3.6-flash", True),
    ("gemini-2.5-flash", True),
    ("gemini-4-carbon", False),
    (" Gemini-4-neon ", False),
])
def test_accepts_thinking_budget(model, ok):
    assert accepts_thinking_budget(model) is ok


@pytest.mark.parametrize("make,module", PROVIDERS)
def test_budget_sent_to_older_gemini(make, module):
    res, sink = _run(make(), module, "gemini-3.6-flash", [(200, _OK)])
    assert res.text == "hi"
    assert sink["bodies"][0]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 512}


@pytest.mark.parametrize("make,module", PROVIDERS)
def test_budget_omitted_for_gemini_4(make, module):
    res, sink = _run(make(), module, "gemini-4-carbon", [(200, _OK)])
    assert res.text == "hi"
    assert len(sink["bodies"]) == 1
    gc = sink["bodies"][0]["generationConfig"]
    assert "thinkingConfig" not in gc
    assert gc["maxOutputTokens"] == 100


@pytest.mark.parametrize("make,module", PROVIDERS)
def test_unknown_model_rejection_retries_once_and_is_remembered(make, module):
    res, sink = _run(make(), module, "gemini-9-new", [(400, _REJECT), (200, _OK)])
    assert res.text == "hi"
    assert len(sink["bodies"]) == 2
    assert "thinkingConfig" in sink["bodies"][0]["generationConfig"]
    assert "thinkingConfig" not in sink["bodies"][1]["generationConfig"]
    assert not accepts_thinking_budget("gemini-9-new")
    # Next call skips the budget straight away — one request, no 400.
    _, sink2 = _run(make(), module, "gemini-9-new", [(200, _OK)])
    assert len(sink2["bodies"]) == 1
    assert "thinkingConfig" not in sink2["bodies"][0]["generationConfig"]


@pytest.mark.parametrize("make,module", PROVIDERS)
def test_other_400_is_not_retried(make, module):
    from app.providers.base import ProviderError
    with pytest.raises(ProviderError) as ei:
        _run(make(), module, "gemini-3.6-flash", [(400, '{"error": {"message": "bad request"}}')])
    assert ei.value.status_code == 400
    assert accepts_thinking_budget("gemini-3.6-flash")


@pytest.mark.parametrize("make,module", PROVIDERS)
def test_long_timeout(make, module):
    _, sink = _run(make(), module, "gemini-3.6-flash", [(200, _OK)])
    assert sink["timeout"] is GEMINI_HTTP_TIMEOUT
    assert GEMINI_HTTP_TIMEOUT.read >= 300
    assert GEMINI_HTTP_TIMEOUT.connect <= 30
