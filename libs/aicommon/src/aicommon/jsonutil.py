"""Robustly pull a JSON object out of an LLM reply (handles ```json fences and surrounding prose)."""
from __future__ import annotations

import json
import re
from typing import Any


def text_of(message: Any) -> str:
    """Plain text of a chat-model reply.

    Most models return ``content`` as a string; Gemini 3 (and some others) return a list of
    parts such as ``[{"type": "text", "text": "..."}, ...]``. Join the text parts either way.
    """
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(p if isinstance(p, str) else p.get("text", "")
                       for p in content if isinstance(p, str) or p.get("type", "text") == "text")
    return str(content)


def parse_json(text: Any, default: dict[str, Any] | None = None) -> dict[str, Any]:
    text = text_of(text)
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = fenced.group(1) if fenced else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        candidate = text[start:end + 1] if start != -1 and end > start else None
    if candidate:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass
    return dict(default or {})
