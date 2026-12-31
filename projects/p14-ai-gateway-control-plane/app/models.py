"""Plain data types shared by every stage of the gateway."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DATA_CLASSES = ("public", "internal", "confidential", "restricted")


def rank(data_class: str) -> int:
    return DATA_CLASSES.index(data_class)


@dataclass(frozen=True)
class Request:
    tenant: str
    user: str
    task: str
    prompt: str
    data_class: str = "internal"      # what the caller declares; inspection can only raise it
    max_output_tokens: int = 800
    temperature: float = 0.0
    no_store: bool = False


@dataclass(frozen=True)
class Attempt:
    model: str
    provider: str
    result: str                       # ok | timeout | error | throttled | rejected
    latency_ms: int
    cost_micro_usd: int


@dataclass
class Response:
    request_id: str
    status: str                       # ok | denied | error
    http_status: int
    reason: str
    text: str = ""
    model: str = ""
    region: str = ""
    tier: int = 0
    cache_hit: bool = False
    data_class: str = ""
    cost_micro_usd: int = 0
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    attempts: list[Attempt] = field(default_factory=list)
    excluded: dict[str, str] = field(default_factory=dict)   # model -> why it was not eligible
    findings: dict[str, int] = field(default_factory=dict)
    output_findings: dict[str, int] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)
