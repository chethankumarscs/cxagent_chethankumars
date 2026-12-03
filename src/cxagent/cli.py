"""Command line interface.

    cxagent init                     interactive setup, writes config/agent.yaml
    cxagent doctor                   check providers, connectors, config, governance
    cxagent sync                     pull accounts and documents from connectors
    cxagent ingest <path>            ingest a file or directory into knowledge
    cxagent ask "<question>"         ask the agent
    cxagent brief                    daily portfolio briefing
    cxagent account <id>             full intelligence view for one account
    cxagent playbook <id>            run a lifecycle playbook
    cxagent approvals [list|approve] manage the approval queue
    cxagent audit [verify]           inspect the audit log
    cxagent eval                     run the evaluation suite
    cxagent serve                    start the HTTP API
    cxagent mcp-serve                start the MCP server (stdio, JSON-RPC 2.0)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .util.log import get_logger

log = get_logger("cli")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cxagent", description="CX Agent OS")
    parser.add_argument("--config", help="path to config directory")
    parser.add_argument("--json", action="store_true", help="machine readable output")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="interactive setup")
    sub.add_parser("doctor", help="environment and configuration check")
    sub.add_parser("sync", help="sync accounts and documents from connectors")
    sub.add_parser("brief", help="daily portfolio briefing")
    sub.add_parser("status", help="runtime status")
    sub.add_parser("eval", help="run the evaluation suite")

    p = sub.add_parser("ingest")
    p.add_argument("path")
    p.add_argument("--account")

    p = sub.add_parser("ask")
    p.add_argument("question")
    p.add_argument("--account")

    p = sub.add_parser("account")
    p.add_argument("account_id")

    p = sub.add_parser("playbook")
    p.add_argument("playbook_id")
    p.add_argument("--account")

    p = sub.add_parser("approvals")
    p.add_argument("action", nargs="?", default="list", choices=["list", "approve", "reject"])
    p.add_argument("--id")
    p.add_argument("--approver", default="cli-user")
    p.add_argument("--note", default="")

    p = sub.add_parser("audit")
    p.add_argument("action", nargs="?", default="list", choices=["list", "verify"])

    p = sub.add_parser("serve")
    p.add_argument("--port", type=int, default=8000)

    sub.add_parser("mcp-serve", help="start the MCP server over stdio")

    args = parser.parse_args(argv)
    if args.command == "init":
        return _init()

    from .runtime import AgentRuntime

    rt = AgentRuntime()
    try:
        return _dispatch(args, rt)
    finally:
        rt.close()


def _dispatch(args, rt) -> int:
    from .agents import Orchestrator

    if args.command == "doctor":
        return _doctor(rt, args.json)

    if args.command == "status":
        print(json.dumps(rt.status(), indent=2, default=str))
        return 0

    if args.command == "sync":
        accounts = rt.sync_accounts()
        docs = rt.sync_documents()
        bands = rt.refresh_health()
        print(f"Synced {accounts} account(s) and {docs} document(s).")
        print(f"Health distribution: {bands}")
        return 0

    if args.command == "ingest":
        path = Path(args.path)
        if path.is_dir():
            reports = rt.ingestor.ingest_directory(path, account_id=args.account)
        else:
            reports = [rt.ingestor.ingest_file(path, account_id=args.account)]
        total = sum(r.chunks for r in reports)
        print(f"Ingested {len(reports)} document(s), {total} chunk(s).")
        for r in reports:
            flags = []
            if r.pii_found:
                flags.append(f"PII: {', '.join(r.pii_found)}")
            if r.injection_flags:
                flags.append(f"INJECTION RISK: {', '.join(r.injection_flags)}")
            if r.skipped:
                flags.append(f"skipped: {r.reason}")
            print(f"  {r.source:40} {r.doc_type:14} {r.chunks:4} chunks  {'| '.join(flags)}")
        return 0

    if args.command == "ask":
        answer = Orchestrator(rt).ask(args.question, account_id=args.account)
        return _print_answer(answer, args.json)

    if args.command == "brief":
        answer = Orchestrator(rt).daily_briefing()
        return _print_answer(answer, args.json)

    if args.command == "account":
        return _account_view(rt, args.account_id, args.json)

    if args.command == "playbook":
        answer = Orchestrator(rt).run_playbook(args.playbook_id, account_id=args.account)
        return _print_answer(answer, args.json)

    if args.command == "approvals":
        return _approvals(rt, args)

    if args.command == "audit":
        if args.action == "verify":
            ok, detail = rt.audit.verify_chain(rt.tenant_id)
            print(("OK  " if ok else "FAIL ") + detail)
            return 0 if ok else 1
        for entry in rt.audit.query(rt.tenant_id, limit=30):
            print(f"{entry['created_at'][:19]}  {entry['actor']:12} {entry['event_type']:18} "
                  f"{entry['action'] or '':26} {entry['outcome']}")
        return 0

    if args.command == "eval":
        from .eval.harness import run_suite

        results = run_suite(rt)
        print(json.dumps(results, indent=2, default=str))
        return 0 if results.get("passed") else 1

    if args.command == "serve":
        from .api.main import serve

        serve(rt, port=args.port)
        return 0

    if args.command == "mcp-serve":
        from .mcp.server import serve_stdio

        serve_stdio(rt)
        return 0

    return 1


def _print_answer(answer, as_json: bool) -> int:
    if as_json:
        print(json.dumps(answer.to_dict(), indent=2, default=str))
        return 0
    print(answer.text)
    if answer.conflicts:
        print("\nConflicting evidence:")
        for c in answer.conflicts:
            print(f"  {c}")
    if answer.invalid_refs:
        print(f"\nWarning: the answer cited non existent sources {answer.invalid_refs}")
    if answer.uncited_claims:
        print("\nClaims without a source:")
        for c in answer.uncited_claims[:3]:
            print(f"  {c[:160]}")
    if answer.pending_approvals:
        print(f"\n{len(answer.pending_approvals)} action(s) are waiting for approval. "
              f"Run: cxagent approvals list")
    if answer.cost_usd:
        print(f"\n[{answer.model_used}, {answer.cost_usd:.4f} USD]")
    return 0


def _account_view(rt, account_id: str, as_json: bool) -> int:
    from .domain import (
        build_stakeholder_map,
        compute_health,
        compute_value_realisation,
        detect_risks,
        find_expansion_signals,
        forecast_renewal,
    )

    acct = rt.accounts.get(account_id)
    if not acct:
        print(f"No account '{account_id}'. Run 'cxagent sync' first, or check the id.")
        return 1

    h = compute_health(acct, rt.health_weights)
    enriched = {**acct, "health_score": h.score, "health_trend": h.trend, "health_band": h.band}
    risks = detect_risks(enriched, h)
    f = forecast_renewal(acct, h)
    v = compute_value_realisation(acct)
    sm = build_stakeholder_map(acct)
    exp = find_expansion_signals(enriched)

    if as_json:
        print(json.dumps({
            "account": acct, "health": h.to_dict(), "risks": [r.__dict__ for r in risks],
            "renewal": {"probability": f.probability, "category": f.category, "blockers": f.blockers},
            "value": {"roi_ratio": v.roi_ratio, "gaps": v.evidence_gaps},
            "stakeholders": {"coverage": sm.coverage_score, "gaps": sm.gaps},
            "expansion": [e.__dict__ for e in exp],
        }, indent=2, default=str))
        return 0

    print(f"\n{acct.get('name', account_id)}  [{acct.get('segment', 'unsegmented')}]  "
          f"ARR {float(acct.get('arr') or 0):,.0f}  stage: {acct.get('lifecycle_stage', 'unknown')}")
    print("=" * 78)
    print(h.explain())
    print(f"\nRisks ({len(risks)}):")
    for r in risks[:6]:
        print(f"  [{r.severity:8}] {r.title}")
        print(f"             {r.recommended_play[:140]}")
    print(f"\n{f.explain()}")
    print(f"\nRelationships:\n{sm.render()}")
    print(f"\nValue:\n{v.summary()}")
    if exp:
        print("\nExpansion signals:")
        for e in exp:
            print(f"  {e.title} ({e.confidence}) -> {e.next_step[:110]}")
    return 0


def _approvals(rt, args) -> int:
    if args.action == "list":
        pending = rt.approvals.pending(rt.tenant_id)
        if not pending:
            print("No pending approvals.")
            return 0
        for p in pending:
            dual = " [requires two approvers]" if p.dual_control else ""
            print(f"{p.id}  {p.action:24} {p.risk_class:22} expires {p.expires_at[:19]}{dual}")
            print(f"    {p.summary[:150]}")
        return 0

    if not args.id:
        print("Provide --id. Run 'cxagent approvals list' to see pending items.")
        return 1
    try:
        req = rt.approvals.decide(args.id, approver=args.approver, approve=(args.action == "approve"), note=args.note)
    except (KeyError, ValueError, PermissionError) as e:
        print(f"Cannot decide: {e}")
        return 1
    print(f"{req.id} is now {req.status.value} (approvers: {', '.join(req.decided_by)})")
    return 0


def _doctor(rt, as_json: bool) -> int:
    report = {
        "config": {"tenant": rt.tenant_id, "agent": rt.settings.agent_name,
                   "level": rt.settings.autonomy_level, "valid": True},
        "providers": {name: {"ok": ok, "detail": detail} for name, (ok, detail) in rt.providers.health().items()},
        "connectors": {name: {"ok": ok, "detail": detail} for name, (ok, detail) in rt.connectors.test_all().items()},
        "knowledge": rt.vectors.stats(rt.tenant_id),
        "accounts": rt.accounts.count(),
        "tools": len(rt.tools.names()),
        "audit_chain": dict(zip(("ok", "detail"), rt.audit.verify_chain(rt.tenant_id), strict=True)),
        "pending_approvals": len(rt.approvals.pending(rt.tenant_id)),
    }
    if as_json:
        print(json.dumps(report, indent=2, default=str))
        return 0

    print(f"\nCX Agent OS doctor\n{'=' * 60}")
    print(f"Tenant        {report['config']['tenant']}  (agent '{report['config']['agent']}', "
          f"level '{report['config']['level']}')")
    print(f"Accounts      {report['accounts']}")
    print(f"Knowledge     {report['knowledge']['chunks']} chunks across "
          f"{report['knowledge']['documents']} documents")
    print(f"Tools         {report['tools']} registered")
    print(f"Audit chain   {'intact' if report['audit_chain']['ok'] else 'BROKEN'}: "
          f"{report['audit_chain']['detail']}")
    print("\nModel providers:")
    for name, r in report["providers"].items():
        print(f"  {'ok  ' if r['ok'] else 'down'}  {name:28} {r['detail'][:70]}")
    print("\nConnectors:")
    if not report["connectors"]:
        print("  none enabled. Edit config/integrations.yaml to add one.")
    for name, r in report["connectors"].items():
        print(f"  {'ok  ' if r['ok'] else 'down'}  {name:28} {r['detail'][:70]}")

    usable = [n for n, r in report["providers"].items() if r["ok"] and n != "echo"]
    if not usable:
        print("\nNo language model provider is reachable. The deterministic engines still work, "
              "\nbut narrative answers will be unavailable. Set an API key, or run Ollama locally.")
    return 0


def _init() -> int:
    """Interactive zero to one setup. Writes config/agent.yaml from an interview."""
    from .util.yamlio import load

    root = Path(__file__).resolve().parents[2]
    target = root / "config" / "agent.yaml"
    if target.exists():
        if input(f"{target} already exists. Overwrite? [y/N] ").strip().lower() != "y":
            return 0

    base = load(root / "config" / "agent.example.yaml")
    print("\nCX Agent OS setup. Press enter to accept the default in brackets.\n")

    q = _ask
    base["tenant"]["name"] = q("Your organisation name", base["tenant"]["name"])
    base["tenant"]["id"] = q("Tenant id (lowercase, no spaces)",
                             base["tenant"]["name"].lower().replace(" ", "-"))
    base["tenant"]["region"] = q("Primary region code (IN, AE, SA, QA, GB, US, EU)", base["tenant"]["region"])
    base["tenant"]["timezone"] = q("Timezone", base["tenant"]["timezone"])
    base["agent"]["name"] = q("What should the agent be called", base["agent"]["name"])
    base["user"]["name"] = q("Your name", "")
    base["user"]["role"] = q("Your role", base["user"]["role"])
    base["business"]["model"] = q("Business model (b2b_saas, enterprise_software, services, hybrid)",
                                  base["business"]["model"])
    products = q("Your products, comma separated", "Core Platform")
    base["business"]["products"] = [{"name": p.strip(), "type": "platform", "deployment": "cloud"}
                                    for p in products.split(",") if p.strip()]
    base["business"]["industries_served"] = [s.strip() for s in
                                             q("Industries you serve, comma separated", "technology").split(",")]
    base["agent"]["autonomy_level"] = q("Autonomy level (advisor, copilot, operator, autopilot)", "copilot")
    base["metrics"]["targets"]["nrr"] = float(q("NRR target percentage", "110") or 110)

    print("\nModel provider. Options:")
    print("  1  Anthropic API key        3  Google Gemini API key    5  Local via Ollama (no cost, no egress)")
    print("  2  OpenAI API key           4  Other OpenAI compatible  6  Decide later")
    choice = q("Choose", "6")
    hint = {
        "1": "Set ANTHROPIC_API_KEY in your .env file.",
        "2": "Set OPENAI_API_KEY in your .env file.",
        "3": "Set GEMINI_API_KEY in your .env file.",
        "4": "Set CUSTOM_LLM_BASE_URL, CUSTOM_LLM_API_KEY and CUSTOM_LLM_MODEL in your .env file.",
        "5": "Install Ollama, run 'ollama pull qwen2.5:14b', and the agent will find it on localhost.",
        "6": "The agent will run its deterministic engines only until a provider is configured.",
    }.get(choice, "")

    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        import yaml

        target.write_text(yaml.safe_dump(base, sort_keys=False, allow_unicode=True), encoding="utf-8")
    except ImportError:
        target.with_suffix(".json").write_text(json.dumps(base, indent=2), encoding="utf-8")
        target = target.with_suffix(".json")

    print(f"\nWrote {target}")
    print(hint)
    print("\nNext steps:")
    print("  1. cp .env.example .env   and add any keys")
    print("  2. cxagent sync           load the sample data or your own exports")
    print("  3. cxagent doctor         confirm everything is wired")
    print("  4. cxagent brief          your first portfolio briefing")
    return 0


def _ask(prompt: str, default: str) -> str:
    try:
        value = input(f"{prompt} [{default}]: ").strip()
    except (EOFError, KeyboardInterrupt):
        return default
    return value or default


if __name__ == "__main__":
    sys.exit(main())
