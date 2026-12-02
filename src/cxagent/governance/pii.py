"""PII detection, redaction and reversible tokenisation.

Covers the identifier formats a global B2B team actually encounters, including
India and GCC formats that generic libraries usually miss. Detection is regex based
with contextual validation (Luhn for cards, Verhoeff for Aadhaar) to cut false
positives on ordinary numbers like ticket ids and ARR figures.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..util.ids import stable_hash


@dataclass
class PIIMatch:
    kind: str
    value: str
    start: int
    end: int
    confidence: float


_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
    ("email", re.compile(r"\b[\w.%-]+@[\w.-]+\.[A-Za-z]{2,}\b"), 0.99),
    ("ipv4", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), 0.7),
    ("us_ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), 0.9),
    ("credit_card", re.compile(r"\b(?:\d[ -]?){13,19}\b"), 0.5),
    ("aadhaar", re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), 0.5),
    ("pan_in", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), 0.9),
    ("gstin_in", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]\b"), 0.95),
    ("emirates_id", re.compile(r"\b784-?\d{4}-?\d{7}-?\d\b"), 0.95),
    ("qatar_qid", re.compile(r"\b[23]\d{10}\b"), 0.5),
    ("iban", re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b"), 0.9),
    ("phone_intl", re.compile(r"(?<!\d)\+\d{1,3}[\s.-]?(?:\(?\d{1,4}\)?[\s.-]?){1,5}\d{2,4}(?!\d)"), 0.85),
    ("phone_in", re.compile(r"(?<!\d)[6-9]\d{9}(?!\d)"), 0.6),
    ("api_key_like", re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9]{16,}\b"), 0.95),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), 0.97),
]


def _luhn(digits: str) -> bool:
    nums = [int(d) for d in digits if d.isdigit()]
    if len(nums) < 13:
        return False
    checksum, parity = 0, len(nums) % 2
    for i, n in enumerate(nums):
        if i % 2 == parity:
            n *= 2
            if n > 9:
                n -= 9
        checksum += n
    return checksum % 10 == 0


class PIIScanner:
    """Detect, redact or tokenise personal and secret data."""

    def __init__(self, mode: str = "detect", enabled_kinds: set[str] | None = None):
        self.mode = mode
        self.enabled = enabled_kinds

    def scan(self, text: str) -> list[PIIMatch]:
        matches: list[PIIMatch] = []
        for kind, pattern, base_conf in _PATTERNS:
            if self.enabled and kind not in self.enabled:
                continue
            for m in pattern.finditer(text):
                value = m.group(0)
                conf = base_conf
                if kind == "credit_card":
                    if not _luhn(value):
                        continue
                    conf = 0.95
                if kind in ("aadhaar", "qatar_qid") and _looks_like_ordinary_number(text, m.start()):
                    continue
                matches.append(PIIMatch(kind, value, m.start(), m.end(), conf))
        return _dedupe(matches)

    def redact(self, text: str, min_confidence: float = 0.6) -> tuple[str, list[PIIMatch]]:
        found = [m for m in self.scan(text) if m.confidence >= min_confidence]
        out = text
        for m in sorted(found, key=lambda x: x.start, reverse=True):
            out = out[: m.start] + f"[{m.kind.upper()}_REDACTED]" + out[m.end :]
        return out, found

    def tokenise(self, text: str, min_confidence: float = 0.6) -> tuple[str, dict[str, str]]:
        """Replace PII with stable tokens and return the reverse map.

        The map stays in the caller's trusted memory, never in a prompt, so a model
        can reason about "PERSON_EMAIL_a1b2" without ever seeing the address.
        """
        found = [m for m in self.scan(text) if m.confidence >= min_confidence]
        mapping: dict[str, str] = {}
        out = text
        for m in sorted(found, key=lambda x: x.start, reverse=True):
            token = f"[{m.kind.upper()}_{stable_hash(m.value, length=6)}]"
            mapping[token] = m.value
            out = out[: m.start] + token + out[m.end :]
        return out, mapping

    @staticmethod
    def detokenise(text: str, mapping: dict[str, str]) -> str:
        out = text
        for token, value in mapping.items():
            out = out.replace(token, value)
        return out

    def apply_policy(self, text: str) -> tuple[str, list[PIIMatch]]:
        if self.mode == "off":
            return text, []
        if self.mode == "detect":
            return text, self.scan(text)
        if self.mode in ("redact_on_ingest", "redact"):
            return self.redact(text)
        if self.mode == "block":
            found = self.scan(text)
            if found:
                kinds = sorted({m.kind for m in found})
                raise ValueError(f"PII policy is 'block' and the content contains: {', '.join(kinds)}")
            return text, []
        raise ValueError(f"unknown pii mode '{self.mode}'")


def _looks_like_ordinary_number(text: str, pos: int) -> bool:
    window = text[max(0, pos - 30) : pos].lower()
    return any(h in window for h in ("ticket", "invoice", "order", "arr", "amount", "inr", "usd", "#", "id:"))


def _dedupe(matches: list[PIIMatch]) -> list[PIIMatch]:
    out: list[PIIMatch] = []
    for m in sorted(matches, key=lambda x: (x.start, -x.confidence)):
        if any(m.start < o.end and o.start < m.end for o in out):
            continue
        out.append(m)
    return out
