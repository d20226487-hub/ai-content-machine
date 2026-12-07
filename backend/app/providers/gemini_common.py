"""Bits shared by the two Gemini transports (AI Studio and Vertex/google).

* ``GEMINI_HTTP_TIMEOUT`` — how long we wait for a ``generateContent`` reply.
  Thinking models are slow: gemini-4-carbon took ~46 s for one sentence, so the
  old 60 s cap failed long answers. Connecting is still capped short so a dead
  endpoint fails fast.

* ``thinkingBudget`` support. Gemini 2.5/3.x take
  ``thinkingConfig.thinkingBudget``; gemini-4 rejects it with HTTP 400
  "Thinking budget is not supported for this model. Use thinking level
  instead". We leave the budget out for known prefixes, and for anything else
  that answers with that 400 we retry once without it and remember the model
  for the life of the process.
"""
from __future__ import annotations

import httpx

GEMINI_HTTP_TIMEOUT = httpx.Timeout(300.0, connect=15.0)

# Model families that use "thinking level" instead of a token budget.
_NO_THINKING_BUDGET_PREFIXES = ("gemini-4",)

# Models that told us at runtime they don't take a budget (process-level).
_NO_THINKING_BUDGET_LEARNED: set[str] = set()

_REJECTION_MARKER = "thinking budget is not supported"


def _norm(model: str) -> str:
    return model.strip().lower()


def accepts_thinking_budget(model: str) -> bool:
    m = _norm(model)
    if m in _NO_THINKING_BUDGET_LEARNED:
        return False
    return not any(m.startswith(p) for p in _NO_THINKING_BUDGET_PREFIXES)


def is_thinking_budget_rejection(status_code: int, text: str) -> bool:
    return status_code == 400 and _REJECTION_MARKER in (text or "").lower()


def remember_no_thinking_budget(model: str) -> None:
    _NO_THINKING_BUDGET_LEARNED.add(_norm(model))
