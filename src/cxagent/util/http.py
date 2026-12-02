"""Minimal JSON over HTTP client built on the standard library.

Deliberately dependency free so the core runs anywhere. Handles retries with
exponential backoff and jitter, honours Retry-After, and never logs bodies that
could contain credentials.
"""
from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from typing import Any

from .log import get_logger

log = get_logger("http")

RETRYABLE_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


class HTTPError(Exception):
    def __init__(self, status: int, body: str, url: str):
        super().__init__(f"HTTP {status} from {url}: {body[:400]}")
        self.status = status
        self.body = body
        self.url = url


def request_json(
    url: str,
    method: str = "POST",
    payload: dict | None = None,
    headers: dict | None = None,
    timeout: int = 60,
    max_retries: int = 3,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    hdrs = {"Content-Type": "application/json", "Accept": "application/json"}
    hdrs.update(headers or {})

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"only http and https are permitted, got: {url[:40]}")
        req = urllib.request.Request(url, data=body, headers=hdrs, method=method)  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:  # noqa: PERF203
            raw = e.read().decode("utf-8", errors="replace")
            if e.code in RETRYABLE_STATUS and attempt < max_retries:
                delay = _delay(attempt, e.headers.get("Retry-After"))
                log.warning("retryable %s from %s, sleeping %.1fs", e.code, url, delay)
                time.sleep(delay)
                last_exc = HTTPError(e.code, raw, url)
                continue
            raise HTTPError(e.code, raw, url) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < max_retries:
                delay = _delay(attempt, None)
                log.warning("network error on %s (%s), sleeping %.1fs", url, e, delay)
                time.sleep(delay)
                last_exc = e
                continue
            raise
    raise last_exc if last_exc else RuntimeError("unreachable")


def _delay(attempt: int, retry_after: str | None) -> float:
    if retry_after:
        try:
            return min(float(retry_after), 60.0)
        except ValueError:
            pass
    return min(2 ** attempt + random.random(), 30.0)
