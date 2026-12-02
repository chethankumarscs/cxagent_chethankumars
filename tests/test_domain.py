"""Domain engine tests. These numbers drive money decisions, so they are pinned."""
import unittest

from helpers import ROOT  # noqa: F401,E402

from cxagent.domain import (
    build_stakeholder_map,
    compute_health,
    compute_value_realisation,
    detect_risks,
    find_expansion_signals,
    forecast_renewal,
)


def base_account(**over):
    acct = {
        "account_id": "ACC-T", "arr": 100000, "licensed_seats": 100, "active_users_30d": 80,
        "active_users_prev_30d": 78, "weekly_active_users": 55,
        "feature_adoption": {"a": True, "b": True},
        "success_criteria": [{"name": "o1", "status": "met", "baseline": 10, "target": 20, "actual": 20,
                              "evidence_source": "customer report", "attribution": "isolated change"}],
        "stakeholders": [
            {"name": "A", "role": "CIO", "level": "executive", "sentiment": "champion", "last_contact": "2026-11-25"},
            {"name": "B", "role": "Manager", "level": "manager", "sentiment": "positive", "last_contact": "2026-11-20"}],
        "tickets": [], "csat": 4.5, "renewal_date": "2027-06-30", "payment_status": "current",
        "executive_sponsor_engaged": True, "renewal_conversation_started": True,
    }
    acct.update(over)
    return acct


class TestHealth(unittest.TestCase):
    def test_deterministic(self):
        a = base_account()
        scores = {compute_health(a).score for _ in range(10)}
        self.assertEqual(len(scores), 1)

    def test_healthy_account_scores_well(self):
        h = compute_health(base_account())
        self.assertGreaterEqual(h.score, 75)
        self.assertEqual(h.band, "healthy")

    def test_missing_data_lowers_confidence_not_score(self):
        bare = {"account_id": "X"}
        h = compute_health(bare)
        self.assertLess(h.confidence, 0.6)
        self.assertGreater(h.score, 20)
        self.assertIn("product_usage", h.missing_inputs)

    def test_usage_collapse_moves_the_band(self):
        h = compute_health(base_account(active_users_30d=20, active_users_prev_30d=80))
        self.assertIn(h.band, ("watch", "at_risk", "critical"))

    def test_weights_normalised(self):
        h = compute_health(base_account(), {"product_usage": 3, "outcome_attainment": 1,
                                            "relationship_strength": 1, "support_experience": 1,
                                            "commercial_signals": 1})
        self.assertAlmostEqual(sum(d.weight for d in h.dimensions), 1.0, places=6)

    def test_trend_computed_from_previous(self):
        h = compute_health(base_account(previous_score=60))
        self.assertIsNotNone(h.trend)
        self.assertAlmostEqual(h.trend, round(h.score - 60, 1), places=1)

    def test_explanation_lists_every_dimension(self):
        text = compute_health(base_account()).explain()
        for dim in ("product_usage", "outcome_attainment", "relationship_strength",
                    "support_experience", "commercial_signals"):
            self.assertIn(dim, text)


class TestRisk(unittest.TestCase):
    def test_healthy_account_has_few_signals(self):
        signals = detect_risks(base_account())
        self.assertLessEqual(len([s for s in signals if s.severity in ("critical", "high")]), 0)

    def test_notice_is_critical(self):
        signals = detect_risks(base_account(contract_status="notice_given"))
        self.assertEqual(signals[0].code, "CHURN_NOTICE")
        self.assertEqual(signals[0].severity, "critical")

    def test_every_signal_has_evidence_and_a_play(self):
        acct = base_account(active_users_30d=20, active_users_prev_30d=80, success_criteria=[],
                            payment_status="overdue", contract_status="active")
        for s in detect_risks(acct):
            self.assertTrue(s.evidence, s.code)
            self.assertTrue(s.recommended_play, s.code)

    def test_signals_ranked_by_severity(self):
        acct = base_account(success_criteria=[], active_users_30d=20, active_users_prev_30d=80,
                            tickets=[{"severity": "sev1", "status": "open", "created_at": "2026-11-20"}])
        ranks = [s.rank for s in detect_risks(acct)]
        self.assertEqual(ranks, sorted(ranks, reverse=True))

    def test_a_broken_rule_does_not_break_detection(self):
        acct = base_account(stakeholders=[{"name": "X", "last_contact": "not-a-date"}])
        self.assertIsInstance(detect_risks(acct), list)


class TestCommercial(unittest.TestCase):
    def test_strong_account_forecasts_well(self):
        f = forecast_renewal(base_account(), compute_health(base_account()))
        self.assertGreaterEqual(f.probability, 0.75)
        self.assertIn(f.category, ("commit", "likely"))

    def test_notice_collapses_the_forecast(self):
        f = forecast_renewal(base_account(contract_status="notice_given"))
        self.assertLess(f.probability, 0.35)
        self.assertEqual(f.category, "critical")

    def test_every_adjustment_is_explained(self):
        f = forecast_renewal(base_account(competitor_evaluation=True, budget_pressure=True))
        self.assertTrue(f.adjustments)
        for a in f.adjustments:
            self.assertTrue(a.reason)
        self.assertIn("active competitive evaluation", f.blockers)

    def test_probability_bounded(self):
        worst = forecast_renewal(base_account(
            contract_status="notice_given", competitor_evaluation=True, champion_departed=True,
            budget_pressure=True, downgrade_requested=True, payment_status="overdue",
            executive_sponsor_engaged=False, success_criteria=[]))
        self.assertGreaterEqual(worst.probability, 0.02)
        self.assertLessEqual(worst.probability, 0.98)

    def test_expansion_requires_a_healthy_base(self):
        unhealthy = find_expansion_signals(base_account(
            health_score=35, licensed_seats=100, active_users_30d=96,
            feature_adoption={"a": True, "b": False}))
        codes = {s.code for s in unhealthy}
        self.assertNotIn("MODULE_WHITESPACE", codes)

    def test_seat_saturation_detected(self):
        sigs = find_expansion_signals(base_account(licensed_seats=100, active_users_30d=95, health_score=85))
        self.assertIn("SEAT_SATURATION", {s.code for s in sigs})


class TestRelationshipAndValue(unittest.TestCase):
    def test_single_champion_flagged(self):
        m = build_stakeholder_map(base_account(stakeholders=[
            {"name": "A", "role": "CIO", "level": "executive", "sentiment": "champion", "last_contact": "2026-11-25"},
            {"name": "B", "role": "Mgr", "level": "manager", "sentiment": "neutral", "last_contact": "2026-11-20"}]))
        self.assertIn("single point of relationship failure", m.gaps)

    def test_influential_detractor_gets_a_direct_play(self):
        m = build_stakeholder_map(base_account(stakeholders=[
            {"name": "A", "role": "CIO", "level": "executive", "sentiment": "detractor", "last_contact": "2026-11-25"}]))
        self.assertTrue(any("directly" in p for p in m.plays))
        self.assertEqual(m.people[0].quadrant, "blocker")

    def test_missing_baseline_is_an_evidence_gap(self):
        v = compute_value_realisation(base_account(success_criteria=[
            {"name": "o", "target": 10, "actual": 9, "evidence_source": "report"}]))
        self.assertTrue(any("no baseline" in g for g in v.evidence_gaps))

    def test_no_criteria_means_value_cannot_be_measured(self):
        v = compute_value_realisation(base_account(success_criteria=[]))
        self.assertEqual(v.confidence, "low")
        self.assertTrue(any("no success criteria" in g for g in v.evidence_gaps))

    def test_roi_includes_implementation_cost(self):
        v = compute_value_realisation(base_account(
            arr=100000, implementation_cost=50000,
            success_criteria=[{"name": "o", "baseline": 0, "target": 100, "actual": 100,
                               "value_per_unit": 3000, "evidence_source": "x", "attribution": "y"}]))
        self.assertEqual(v.investment, 150000)
        self.assertEqual(v.total_value, 300000)
        self.assertEqual(v.roi_ratio, 2.0)


if __name__ == "__main__":
    unittest.main()
