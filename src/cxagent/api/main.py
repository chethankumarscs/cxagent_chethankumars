"""HTTP API.

Uses FastAPI when installed, and falls back to a standard library server implementing the
same routes so the API is always available. The fallback is intended for local use and
demos; run the FastAPI path behind a real server in production.

Authentication is deliberately pluggable and off by default for local use. Set
`CXAGENT_API_TOKEN` to require a bearer token. In production, terminate auth at your
gateway and pass a verified principal header.
"""
from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..util.log import get_logger
from .schemas import ROUTES, envelope, error

log = get_logger("api")


# ===================================================================== handlers
def handle(rt, method: str, path: str, query: dict[str, Any], body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    """Framework agnostic router. Returns (status, payload)."""
    from ..agents import Orchestrator

    parts = [p for p in path.strip("/").split("/") if p]

    if method == "GET" and path == "/health":
        return 200, {"status": "ok", "api_version": "1.0"}

    if method == "GET" and parts == ["v1", "status"]:
        return 200, envelope(rt.tenant_id, rt.status())

    if method == "GET" and parts == ["v1", "routes"]:
        return 200, envelope(rt.tenant_id, [{"method": m, "path": p, "description": d} for m, p, d in ROUTES])

    if method == "GET" and parts == ["v1", "accounts"]:
        from ..execution.runner import ToolRunner

        args = {k: v for k, v in query.items() if k in ("segment", "band", "stage", "renewal_within_days")}
        rec = ToolRunner(rt).run("list_accounts", args)
        return _from_record(rt, rec)

    if method == "GET" and len(parts) == 3 and parts[:2] == ["v1", "accounts"]:
        return _account_view(rt, parts[2])

    if method == "GET" and len(parts) == 4 and parts[:2] == ["v1", "accounts"] and parts[3] == "timeline":
        from ..execution.runner import ToolRunner

        rec = ToolRunner(rt).run("recall_account_history", {"account_id": parts[2], "limit": int(query.get("limit", 30))})
        return _from_record(rt, rec)

    if method == "DELETE" and len(parts) == 4 and parts[:2] == ["v1", "accounts"] and parts[3] == "data":
        requester = body.get("requested_by") or query.get("requested_by")
        if not requester:
            return 400, error("requested_by is required for an erasure request")
        removed = rt.memory.erase_account(parts[2], requested_by=requester)
        chunks = rt.vectors.delete_account(parts[2], rt.tenant_id)
        rt.accounts.erase(parts[2])
        return 200, envelope(rt.tenant_id, {"memory_records_removed": removed, "knowledge_chunks_removed": chunks})

    if method == "GET" and parts == ["v1", "triage"]:
        from ..execution.runner import ToolRunner

        rec = ToolRunner(rt).run("portfolio_triage", {"limit": int(query.get("limit", 10))})
        return _from_record(rt, rec)

    if method == "GET" and parts == ["v1", "briefing"]:
        return 200, envelope(rt.tenant_id, Orchestrator(rt).daily_briefing().to_dict())

    if method == "POST" and parts == ["v1", "ask"]:
        question = body.get("question")
        if not question:
            return 400, error("question is required")
        answer = Orchestrator(rt).ask(question, account_id=body.get("account_id"))
        return 200, envelope(rt.tenant_id, answer.to_dict())

    if method == "POST" and len(parts) == 4 and parts[:2] == ["v1", "playbooks"] and parts[3] == "run":
        try:
            answer = Orchestrator(rt).run_playbook(parts[2], account_id=body.get("account_id"))
        except FileNotFoundError as e:
            return 404, error(str(e), 404)
        return 200, envelope(rt.tenant_id, answer.to_dict())

    if method == "GET" and parts == ["v1", "approvals"]:
        pending = rt.approvals.pending(rt.tenant_id)
        return 200, envelope(rt.tenant_id, [
            {"id": p.id, "action": p.action, "risk_class": p.risk_class, "summary": p.summary,
             "requested_by": p.requested_by, "created_at": p.created_at, "expires_at": p.expires_at,
             "dual_control": p.dual_control, "account_id": p.account_id, "payload": p.payload}
            for p in pending
        ])

    if method == "POST" and len(parts) == 4 and parts[:2] == ["v1", "approvals"] and parts[3] == "decide":
        approver = body.get("approver")
        if not approver:
            return 400, error("approver is required")
        try:
            req = rt.approvals.decide(parts[2], approver=approver, approve=bool(body.get("approve")),
                                      note=body.get("note", ""))
        except (KeyError, ValueError, PermissionError) as e:
            return 400, error(str(e))
        return 200, envelope(rt.tenant_id, {"id": req.id, "status": req.status.value, "decided_by": req.decided_by})

    if method == "GET" and parts == ["v1", "audit"]:
        return 200, envelope(rt.tenant_id, rt.audit.query(
            rt.tenant_id, account_id=query.get("account_id"), event_type=query.get("event_type"),
            limit=int(query.get("limit", 100))))

    if method == "GET" and parts == ["v1", "audit", "verify"]:
        ok, detail = rt.audit.verify_chain(rt.tenant_id)
        return (200 if ok else 500), envelope(rt.tenant_id, {"intact": ok, "detail": detail})

    if method == "POST" and parts == ["v1", "ingest"]:
        text = body.get("text")
        if not text:
            return 400, error("text is required")
        report = rt.ingestor.ingest_text(
            text, source=body.get("source", "api"), account_id=body.get("account_id"),
            doc_type=body.get("doc_type"), effective_date=body.get("effective_date"))
        return 200, envelope(rt.tenant_id, report.__dict__)

    if method == "POST" and len(parts) == 3 and parts[:2] == ["v1", "events"]:
        # Inbound webhooks are untrusted. They may trigger analysis, never action.
        from ..execution.scheduler import Scheduler

        results = Scheduler(rt).emit(parts[2], body)
        return 202, envelope(rt.tenant_id, {"accepted": True, "handlers_invoked": len(results)})

    return 404, error(f"no route for {method} {path}", 404)


def _from_record(rt, record) -> tuple[int, dict[str, Any]]:
    if record.ok and record.result:
        return 200, envelope(rt.tenant_id, record.result.data, governance={"verdict": record.verdict})
    status = 403 if record.verdict in ("denied", "needs_approval") else 400
    return status, error(record.error or "tool execution failed", status,
                         {"verdict": record.verdict, "approval_id": record.approval_id})


def _account_view(rt, account_id: str) -> tuple[int, dict[str, Any]]:
    from ..domain import (
        build_stakeholder_map,
        compute_health,
        compute_value_realisation,
        detect_risks,
        find_expansion_signals,
        forecast_renewal,
    )

    acct = rt.accounts.get(account_id)
    if not acct:
        return 404, error(f"no account '{account_id}'", 404)
    h = compute_health(acct, rt.health_weights)
    enriched = {**acct, "health_score": h.score, "health_trend": h.trend, "health_band": h.band}
    return 200, envelope(rt.tenant_id, {
        "account": acct,
        "health": h.to_dict(),
        "health_history": rt.accounts.health_history(account_id),
        "risks": [r.__dict__ for r in detect_risks(enriched, h)],
        "renewal": _renewal_dict(forecast_renewal(acct, h)),
        "value": _value_dict(compute_value_realisation(acct)),
        "stakeholders": _stakeholder_dict(build_stakeholder_map(acct)),
        "expansion": [e.__dict__ for e in find_expansion_signals(enriched)],
    })


def _renewal_dict(f) -> dict[str, Any]:
    return {"probability": f.probability, "category": f.category, "weighted_arr": f.weighted_arr,
            "days_to_renewal": f.days_to_renewal, "blockers": f.blockers,
            "required_actions": f.required_actions,
            "adjustments": [{"reason": a.reason, "delta": a.delta} for a in f.adjustments]}


def _value_dict(v) -> dict[str, Any]:
    return {"total_value": v.total_value, "investment": v.investment, "roi_ratio": v.roi_ratio,
            "payback_months": v.payback_months, "confidence": v.confidence,
            "evidence_gaps": v.evidence_gaps, "outcomes": [o.__dict__ for o in v.outcomes]}


def _stakeholder_dict(m) -> dict[str, Any]:
    return {"coverage_score": m.coverage_score, "gaps": m.gaps, "plays": m.plays,
            "people": [p.__dict__ for p in m.people]}


def _authorised(headers: dict[str, str]) -> bool:
    token = os.environ.get("CXAGENT_API_TOKEN")
    if not token:
        return True
    supplied = headers.get("authorization") or headers.get("Authorization") or ""
    return supplied.replace("Bearer ", "").strip() == token


# ===================================================================== FastAPI
def build_app(rt):
    """Build a FastAPI app. Requires the 'api' extra."""
    try:
        from fastapi import FastAPI, Request
        from fastapi.responses import JSONResponse
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("FastAPI is not installed. Run: pip install 'cx-agent-os[api]'") from e

    app = FastAPI(title="CX Agent OS", version="1.0")

    @app.middleware("http")
    async def _auth(request: Request, call_next):
        if not _authorised(dict(request.headers)):
            return JSONResponse(error("unauthorised", 401), status_code=401)
        return await call_next(request)

    @app.api_route("/{full_path:path}", methods=["GET", "POST", "DELETE"])
    async def _route(request: Request, full_path: str):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001
            body = {}
        query = {k: v[0] for k, v in parse_qs(str(request.url.query)).items()}
        status, payload = handle(rt, request.method, "/" + full_path, query, body or {})
        return JSONResponse(payload, status_code=status)

    return app


# ===================================================================== fallback
def serve(rt, port: int = 8000) -> None:
    try:
        import uvicorn  # type: ignore

        log.info("starting FastAPI server on http://127.0.0.1:%d", port)
        uvicorn.run(build_app(rt), host="127.0.0.1", port=port, log_level="info")
        return
    except (ImportError, RuntimeError):
        log.info("FastAPI or uvicorn not installed, using the standard library server")

    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def _respond(self, method: str) -> None:
            if not _authorised({k.lower(): v for k, v in self.headers.items()}):
                self._write(401, error("unauthorised", 401))
                return
            parsed = urlparse(self.path)
            query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            length = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(length) or b"{}") if length else {}
            except json.JSONDecodeError:
                body = {}
            try:
                status, payload = handle(rt, method, parsed.path, query, body)
            except Exception as e:  # noqa: BLE001
                log.error("unhandled API error: %s", str(e)[:300])
                status, payload = 500, error("internal error", 500)
            self._write(status, payload)

        def _write(self, status: int, payload: dict) -> None:
            data = json.dumps(payload, default=str).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            self._respond("GET")

        def do_POST(self):  # noqa: N802
            self._respond("POST")

        def do_DELETE(self):  # noqa: N802
            self._respond("DELETE")

        def log_message(self, fmt, *args):  # quieter default logging
            log.debug(fmt, *args)

    log.info("serving on http://127.0.0.1:%d (standard library server, local use only)", port)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
