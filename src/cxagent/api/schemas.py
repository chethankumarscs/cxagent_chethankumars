"""API contracts, expressed as plain dictionaries so the core stays dependency free.

Every response carries `tenant`, `generated_at` and, where applicable, `evidence` and
`governance` blocks. Clients should never have to guess whether a number is sourced.
"""
from __future__ import annotations

from typing import Any

from ..util.clock import iso

API_VERSION = "1.0"


def envelope(tenant: str, data: Any, **extra: Any) -> dict[str, Any]:
    return {"api_version": API_VERSION, "tenant": tenant, "generated_at": iso(), "data": data, **extra}


def error(message: str, status: int = 400, detail: Any = None) -> dict[str, Any]:
    return {"api_version": API_VERSION, "error": {"message": message, "status": status, "detail": detail}}


ROUTES = [
    ("GET", "/health", "Liveness probe. No auth, no tenant data."),
    ("GET", "/v1/status", "Runtime status: accounts, knowledge, providers, connectors, spend."),
    ("GET", "/v1/accounts", "List accounts with optional segment, band, stage and renewal filters."),
    ("GET", "/v1/accounts/{id}", "Full intelligence view: health, risks, renewal, value, stakeholders."),
    ("GET", "/v1/accounts/{id}/timeline", "Interaction timeline and durable facts."),
    ("GET", "/v1/triage", "Portfolio ranked by what needs attention."),
    ("GET", "/v1/briefing", "Daily briefing."),
    ("POST", "/v1/ask", "Ask the agent. Body: {question, account_id?}."),
    ("POST", "/v1/playbooks/{id}/run", "Run a playbook. Body: {account_id?}."),
    ("GET", "/v1/approvals", "Pending approval queue."),
    ("POST", "/v1/approvals/{id}/decide", "Approve or reject. Body: {approve, approver, note?}."),
    ("GET", "/v1/audit", "Audit log entries."),
    ("GET", "/v1/audit/verify", "Verify the audit hash chain."),
    ("POST", "/v1/ingest", "Ingest text into knowledge. Body: {text, source, account_id?, doc_type?}."),
    ("POST", "/v1/events/{type}", "Inbound webhook. Payload is treated as untrusted."),
    ("DELETE", "/v1/accounts/{id}/data", "Right to erasure. Removes memory and knowledge for an account."),
]
