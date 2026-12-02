"""Runtime, routing, tools, execution, memory and API tests."""
import unittest

from helpers import fresh_runtime  # noqa: E402


class TestRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = fresh_runtime()

    @classmethod
    def tearDownClass(cls):
        cls.rt.close()

    def test_offline_fallback_always_available(self):
        targets = self.rt.router.targets_for("classification")
        self.assertTrue(targets)

    def test_completion_works_with_no_provider(self):
        from cxagent.models import Message

        resp = self.rt.router.complete([Message("user", "hello")], task="classification")
        self.assertTrue(resp.text)
        self.assertEqual(resp.provider, "echo")

    def test_cost_tracked(self):
        summary = self.rt.router.spend_summary()
        self.assertIn("daily_usd", summary)
        self.assertIn("by_task", summary)

    def test_pricing_arithmetic(self):
        from cxagent.models import Usage

        cost = self.rt.router.price("anthropic:claude-sonnet-5-5", Usage(1_000_000, 1_000_000))
        self.assertAlmostEqual(cost, 18.0, places=3)

    def test_unreachable_local_provider_excluded(self):
        self.assertNotIn("ollama", self.rt.providers.configured())


class TestTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = fresh_runtime()

    @classmethod
    def tearDownClass(cls):
        cls.rt.close()

    def test_every_tool_declares_governance_metadata(self):
        for t in self.rt.tools.manifest():
            self.assertTrue(t["risk"], t["name"])
            self.assertTrue(t["scopes"], t["name"])
            self.assertIn(t["reversible"], (True, False))

    def test_registration_rejects_undeclared_risk(self):
        from cxagent.tools import Tool, ToolRegistry

        reg = ToolRegistry()
        with self.assertRaises(ValueError):
            reg.register(Tool("x", "d", {}, lambda: None, risk="", scopes=["a"], reversible=True))

    def test_duplicate_registration_rejected(self):
        from cxagent.tools import Tool, ToolRegistry

        reg = ToolRegistry()
        t = Tool("x", "d", {}, lambda: None, risk="read_internal", scopes=["a"], reversible=True)
        reg.register(t)
        with self.assertRaises(ValueError):
            reg.register(t)


class TestExecution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = fresh_runtime()

    @classmethod
    def tearDownClass(cls):
        cls.rt.close()

    def runner(self):
        from cxagent.execution import ToolRunner

        return ToolRunner(self.rt)

    def test_read_tool_executes(self):
        rec = self.runner().run("compute_health_score", {"account_id": "ACC-1001"})
        self.assertTrue(rec.ok)
        self.assertIn("score", rec.result.data)

    def test_gated_tool_creates_an_approval(self):
        from cxagent.governance import AutonomyEngine

        self.rt.autonomy = AutonomyEngine(self.rt.settings.autonomy, "operator")
        rec = self.runner().run("send_email", {"draft_id": "x"})
        self.assertEqual(rec.verdict, "needs_approval")
        self.assertTrue(rec.approval_id)
        self.rt.autonomy = AutonomyEngine(self.rt.settings.autonomy, "copilot")

    def test_approved_gated_tool_executes(self):
        """An approved action must actually run. The approval id is injected after the
        payload fingerprint is verified, so the binding still holds."""
        from cxagent.execution import ToolRunner
        from cxagent.governance import AutonomyEngine, Principal
        from cxagent.integrations.base import Connector

        class Sandbox(Connector):
            kind = "email"
            name = "sandbox"

            def test_connection(self):
                return True, "ok"

            def send(self, payload):
                return {"delivered": True}

        rt = self.rt
        rt.connectors.register(Sandbox({"enabled": True}))
        prior = rt.autonomy
        rt.autonomy = AutonomyEngine(rt.settings.autonomy, "operator")
        try:
            ck = Principal("ck", rt.tenant_id, ["csm"])
            runner = ToolRunner(rt, ck)
            draft = runner.run("draft_email", {"account_id": "ACC-1001", "purpose": "test"})
            args = {"draft_id": draft.result.data["draft_id"]}
            gate = runner.run("send_email", args)
            self.assertEqual(gate.verdict, "needs_approval")
            rt.approvals.decide(gate.approval_id, approver="lead", approve=True)
            done = runner.run("send_email", dict(args), approval_id=gate.approval_id)
            self.assertTrue(done.ok, done.error)
            self.assertTrue(done.result.data["delivered"])
        finally:
            rt.autonomy = prior

    def test_unknown_tool_handled(self):
        rec = self.runner().run("no_such_tool", {})
        self.assertFalse(rec.ok)
        self.assertEqual(rec.verdict, "error")

    def test_execution_is_audited(self):
        before = len(self.rt.audit.query(self.rt.tenant_id, event_type="tool_execution", limit=500))
        self.runner().run("portfolio_triage", {"limit": 3})
        after = len(self.rt.audit.query(self.rt.tenant_id, event_type="tool_execution", limit=500))
        self.assertGreater(after, before)

    def test_rbac_denial_on_narrow_principal(self):
        from cxagent.execution import ToolRunner
        from cxagent.governance import Principal

        viewer = Principal("v", self.rt.tenant_id, ["viewer"])
        rec = ToolRunner(self.rt, viewer).run("draft_email", {"account_id": "ACC-1001", "purpose": "x"})
        self.assertEqual(rec.verdict, "denied")

    def test_planner_drops_invented_tools(self):
        from cxagent.execution import Planner

        steps = Planner(self.rt)._parse('[{"tool":"not_real","arguments":{}},{"tool":"get_account","arguments":{}}]',
                                        "ACC-1001")
        self.assertEqual([s.tool for s in steps], ["get_account"])

    def test_playbook_compiles(self):
        from helpers import ROOT

        from cxagent.execution import Planner
        from cxagent.util.yamlio import load

        pb = load(ROOT / "playbooks" / "renewal-motion.yaml")
        plan = Planner(self.rt).from_playbook(pb, account_id="ACC-1001")
        self.assertTrue(plan.steps)
        self.assertEqual(plan.warnings, [])
        for s in plan.steps:
            self.rt.tools.get(s.tool)

    def test_all_playbooks_reference_real_tools(self):
        from helpers import ROOT

        from cxagent.execution import Planner
        from cxagent.util.yamlio import load

        for path in sorted((ROOT / "playbooks").glob("*.yaml")):
            plan = Planner(self.rt).from_playbook(load(path), account_id="ACC-1001")
            self.assertEqual(plan.warnings, [], f"{path.name}: {plan.warnings}")
            self.assertTrue(plan.steps, path.name)


class TestScheduler(unittest.TestCase):
    def test_cron_matching(self):
        from datetime import datetime, timezone

        from cxagent.execution.scheduler import _cron_matches

        t = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)  # a Wednesday
        self.assertTrue(_cron_matches("0 8 * * *", t))
        self.assertTrue(_cron_matches("0 8 * * 1-5", t))
        self.assertFalse(_cron_matches("0 9 * * *", t))
        self.assertFalse(_cron_matches("0 8 * * 0", t))

    def test_unattended_restricted_to_allowlist(self):
        rt = fresh_runtime()
        try:
            from cxagent.execution import ScheduledJob, Scheduler, ToolRunner

            s = Scheduler(rt, ToolRunner(rt))
            s.add(ScheduledJob("bad", "* * * * *", "draft_email", arguments={"account_id": "ACC-1001", "purpose": "x"}))
            result = s.run_job(s.jobs["bad"])
            self.assertFalse(result["ok"])
        finally:
            rt.close()


class TestMemory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = fresh_runtime()

    @classmethod
    def tearDownClass(cls):
        cls.rt.close()

    def test_semantic_write_requires_approver(self):
        with self.assertRaises(PermissionError):
            self.rt.memory.write_fact("x", approved_by="")

    def test_supersession_keeps_history(self):
        m = self.rt.memory
        m.write_fact("Sponsor is the CIO", account_id="ACC-X", subject="sponsor", approved_by="h")
        m.write_fact("Sponsor is the CMIO", account_id="ACC-X", subject="sponsor", approved_by="h")
        current = m.recall(subject="sponsor", account_id="ACC-X")
        self.assertEqual(len(current), 1)
        self.assertIn("CMIO", current[0].content)
        self.assertEqual(len(m.history("sponsor", "ACC-X")), 2)

    def test_inference_requires_review(self):
        m = self.rt.memory
        cid = m.propose_fact("They prefer async updates", account_id="ACC-Y", subject="comms")
        self.assertEqual(m.recall(subject="comms", account_id="ACC-Y"), [])
        rec = m.review_candidate(cid, approve=True, reviewer="h")
        self.assertEqual(rec.approved_by, "h")
        self.assertEqual(len(m.recall(subject="comms", account_id="ACC-Y")), 1)

    def test_rejection_does_not_write(self):
        m = self.rt.memory
        cid = m.propose_fact("Wrong guess", account_id="ACC-Z", subject="guess")
        self.assertIsNone(m.review_candidate(cid, approve=False, reviewer="h"))
        self.assertEqual(m.recall(subject="guess", account_id="ACC-Z"), [])

    def test_erasure(self):
        m = self.rt.memory
        m.record_episode("something", account_id="ACC-ERASE", subject="s")
        self.assertGreater(m.erase_account("ACC-ERASE", requested_by="h"), 0)
        self.assertEqual(m.recall(account_id="ACC-ERASE"), [])


class TestAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rt = fresh_runtime()

    @classmethod
    def tearDownClass(cls):
        cls.rt.close()

    def call(self, method, path, query=None, body=None):
        from cxagent.api.main import handle

        return handle(self.rt, method, path, query or {}, body or {})

    def test_health(self):
        status, payload = self.call("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")

    def test_account_view(self):
        status, payload = self.call("GET", "/v1/accounts/ACC-1001")
        self.assertEqual(status, 200)
        for key in ("health", "risks", "renewal", "value", "stakeholders", "expansion"):
            self.assertIn(key, payload["data"])

    def test_missing_account_404(self):
        status, _ = self.call("GET", "/v1/accounts/NOPE")
        self.assertEqual(status, 404)

    def test_ask_requires_question(self):
        status, _ = self.call("POST", "/v1/ask", body={})
        self.assertEqual(status, 400)

    def test_triage(self):
        status, payload = self.call("GET", "/v1/triage", query={"limit": "3"})
        self.assertEqual(status, 200)
        self.assertLessEqual(len(payload["data"]["accounts"]), 3)

    def test_audit_verify(self):
        status, payload = self.call("GET", "/v1/audit/verify")
        self.assertEqual(status, 200)
        self.assertTrue(payload["data"]["intact"])

    def test_erasure_requires_requester(self):
        status, _ = self.call("DELETE", "/v1/accounts/ACC-1002/data", body={})
        self.assertEqual(status, 400)

    def test_unknown_route(self):
        status, _ = self.call("GET", "/v1/nope")
        self.assertEqual(status, 404)


class TestEvalSuite(unittest.TestCase):
    def test_full_suite_passes(self):
        from cxagent.eval import run_suite

        rt = fresh_runtime()
        try:
            results = run_suite(rt)
            failed = [c["name"] for c in results["checks"] if not c["pass"]]
            self.assertEqual(failed, [], f"failing checks: {failed}")
        finally:
            rt.close()


if __name__ == "__main__":
    unittest.main()
