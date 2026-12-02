"""Logging with mandatory secret redaction.

Any log line passes through `redact` before emission. This is a defence in depth
measure: `governance.secrets` is the only component that should hold a credential,
but accidents happen and a leaked key in a log file is a real incident.
"""
from __future__ import annotations

import logging
import os
import re

_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_\-]{16,})"),
    re.compile(r"(?i)(bearer\s+)([A-Za-z0-9._\-]{12,})"),
    re.compile(r"(?i)((?:api[_-]?key|token|secret|password|passwd|pwd)\"?\s*[:=]\s*\"?)([^\s\"',}]{6,})"),
    re.compile(r"(xox[baprs]-[A-Za-z0-9\-]{10,})"),
    re.compile(r"(ghp_[A-Za-z0-9]{20,})"),
]


def redact(text: str) -> str:
    out = str(text)
    for pat in _PATTERNS:
        if pat.groups >= 2:
            out = pat.sub(lambda m: m.group(1) + "[REDACTED]", out)
        else:
            out = pat.sub("[REDACTED]", out)
    return out


class _RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact(record.msg)
        if record.args:
            try:
                record.args = tuple(redact(a) if isinstance(a, str) else a for a in record.args)
            except TypeError:
                pass
        return True


_configured = False


def get_logger(name: str) -> logging.Logger:
    global _configured
    if not _configured:
        level = os.environ.get("CXAGENT_LOG_LEVEL", "INFO").upper()
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s  %(message)s"))
        handler.addFilter(_RedactingFilter())
        root = logging.getLogger("cxagent")
        root.handlers.clear()
        root.addHandler(handler)
        root.setLevel(level)
        root.propagate = False
        _configured = True
    return logging.getLogger(f"cxagent.{name}")
