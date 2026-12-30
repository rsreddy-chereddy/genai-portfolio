"""Optional Langfuse tracing. On only when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set.

One trace per /ask: input rails → planner → retriever → responder → groundedness judge, with
latency and token usage per LLM call (Langfuse LangChain callback, nested under an @observe span).
"""
from __future__ import annotations

import os
from contextlib import contextmanager


def enabled() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def callbacks() -> list:
    if not enabled():
        return []
    from langfuse.langchain import CallbackHandler
    return [CallbackHandler()]


@contextmanager
def ask_span(question: str, user: str):
    """Parent span for one question, so every LLM call lands in a single trace tree."""
    if not enabled():
        yield None
        return
    from langfuse import get_client
    lf = get_client()
    with lf.start_as_current_span(name="p01-ask", input={"question": question}) as span:
        span.update_trace(name="p01-ask", user_id=user, tags=["p01"])
        yield span


def flush() -> None:
    if enabled():
        from langfuse import get_client
        get_client().flush()
