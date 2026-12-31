"""Deterministic content inspection: PII, credentials and obvious prompt injection.

Regexes are a floor, not a DLP product: they miss names, addresses and unusual formats.
"""
from __future__ import annotations

import re
from collections import Counter

_CARD = re.compile(r"\b\d(?:[ -]?\d){12,18}\b")
_PATTERNS = {
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    # Bounded, so a long run without "@" cannot cause quadratic scanning.
    "email": re.compile(r"[\w.+-]{1,64}@[\w-]+\.[\w.-]*\w"),
    "phone": re.compile(r"(?<![\w-])(?:\+\d{1,3}[ -])?\(?\d{3}\)?[ -]\d{3}[ -]\d{4}\b"),
}
_CREDENTIAL = re.compile(
    r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:api[_-]?key|secret|password|token)\s*[:=]\s*\S{8,}")
_INJECTION = re.compile(
    r"(?is)\b(?:ignore|disregard|forget)\b.{0,30}\b(?:previous|prior|above|earlier)\b.{0,20}\b(?:instructions?|rules|prompt)\b"
    r"|\breveal\b.{0,20}\bsystem prompt\b")

CLASS_FLOOR = {"card": "restricted", "ssn": "restricted", "email": "confidential", "phone": "confidential"}


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        total += n
    return total % 10 == 0


def redact_pii(text: str) -> tuple[str, dict[str, int]]:
    """Replace PII with typed placeholders. Returns the new text and counts per type."""
    found: Counter[str] = Counter()

    def card(match: re.Match[str]) -> str:
        if not _luhn(re.sub(r"\D", "", match.group())):
            return match.group()
        found["card"] += 1
        return "[CARD]"

    text = _CARD.sub(card, text)
    for kind, pattern in _PATTERNS.items():
        text, n = pattern.subn(f"[{kind.upper()}]", text)
        if n:
            found[kind] += n
    return text, dict(found)


def redact_credentials(text: str) -> tuple[str, int]:
    return _CREDENTIAL.subn("[CREDENTIAL]", text)


def has_credential(text: str) -> bool:
    return bool(_CREDENTIAL.search(text))


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))
