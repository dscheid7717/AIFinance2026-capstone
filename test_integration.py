"""Cross-component tests for the capstone integration layer.

Run from the capstone folder:   python -m unittest test_integration -v

These tests were drafted with Claude Code. Per the AI Boundary Card they are not evidence on their own:
the hand checks recorded in docs/validation-and-ai-use.md are.
"""

import json
import pathlib
import unittest

import integration
from components import corporate, engine, investment

ROOT = pathlib.Path(__file__).resolve().parent


class SharedInputs(unittest.TestCase):
    def setUp(self):
        self.corp_in, self.inv_in = integration.component_inputs()
        self.rates = engine.load_data(self.inv_in)["rates"]

    def test_one_erp_reaches_both_components_in_their_own_units(self):
        self.assertAlmostEqual(self.corp_in["equity_risk_premium"], 0.05, places=12)   # decimal
        self.assertAlmostEqual(self.inv_in["erp"], 5.0, places=12)                     # percent
        corp_in, inv_in = integration.component_inputs({"equity_risk_premium_pct": 4.5})
        self.assertAlmostEqual(corp_in["equity_risk_premium"], 0.045, places=12)
        self.assertAlmostEqual(inv_in["erp"], 4.5, places=12)

    def test_erp_cannot_be_set_per_component(self):
        with self.assertRaises(integration.SharedInputError):
            integration.component_inputs(corp_overrides={"equity_risk_premium": 0.04})
        with self.assertRaises(integration.SharedInputError):
            integration.component_inputs(inv_overrides={"erp": 4.0})

    def test_missing_or_absurd_shared_erp_refused(self):
        for bad in (None, "5", 0.0, -1.0, 40.0, True):
            with self.assertRaises(integration.SharedInputError, msg=repr(bad)):
                integration.component_inputs({"equity_risk_premium_pct": bad})

    def test_base_shared_inputs_pass(self):
        checks = integration.shared_input_checks(self.corp_in, self.inv_in, self.rates)
        self.assertEqual(len(checks), 3)
        self.assertTrue(all(c["passed"] for c in checks))

    def test_erp_mismatch_after_conversion_stops_the_run(self):
        # The unit error this layer exists to prevent: 5 typed as a decimal on one side.
        bad = dict(self.corp_in, equity_risk_premium=5.0)
        with self.assertRaises(integration.SharedInputError):
            integration.shared_input_checks(bad, self.inv_in, self.rates)

    def test_treasury_gap_beyond_25bp_stops_the_run(self):
        rates = dict(self.rates, DGS10=("2026-10-29", 4.90))     # corporate 5.19 -> gap 0.29
        with self.assertRaises(integration.SharedInputError):
            integration.shared_input_checks(self.corp_in, self.inv_in, rates)

    def test_missing_treasury_stops_the_run(self):
        rates = {k: v for k, v in self.rates.items() if k != "DGS10"}
        with self.assertRaises(integration.SharedInputError):
            integration.shared_input_checks(self.corp_in, self.inv_in, rates)

    def test_stale_as_of_date_stops_the_run(self):
        late = dict(self.inv_in, decision_date="2027-01-29")
        with self.assertRaises(integration.SharedInputError):
            integration.shared_input_checks(self.corp_in, late, self.rates)


class Link(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = integration.run(monitoring=None)

    def test_implied_erp_values_nvda_at_its_price(self):
        erp = self.res["link"]["implied_erp_pct"] / 100
        value = corporate.value_per_share(corporate.apply_overrides(self.res["corp_inputs"],
                                                                     {"equity_risk_premium": erp}))
        self.assertAlmostEqual(value, self.res["corp_inputs"]["price"], places=2)

    def test_implied_erp_agrees_with_the_corporate_reverse_dcf(self):
        # Two different solves (ERP with beta held, beta with ERP held) must give one cost of equity.
        reverse = self.res["corporate"]["reverse_dcf"]["implied_cost_of_equity"]
        self.assertAlmostEqual(self.res["link"]["implied_cost_of_equity"], reverse, places=4)

    def test_implied_erp_is_passed_into_the_investment_engine(self):
        at = self.res["link"]["investment_at_implied_erp"]
        self.assertAlmostEqual(at["erp_pct"], self.res["link"]["implied_erp_pct"], places=9)
        self.assertFalse(at["feasible"])

    def test_contradiction_is_flagged_with_its_number(self):
        flag = self.res["contradiction"]
        self.assertTrue(flag["flagged"])
        self.assertIn(f"{self.res['link']['implied_erp_pct']:.2f}%", flag["text"])

    def test_contradiction_rule(self):
        c = integration.contradiction
        self.assertFalse(c(5.0, True, {"feasible": True}, 5.0)["flagged"])
        self.assertFalse(c(1.0, False, {"feasible": False}, 5.0)["flagged"])
        self.assertTrue(c(1.0, True, {"feasible": False}, 5.0)["flagged"])
        self.assertTrue(c(6.0, False, {"feasible": True}, 4.0)["flagged"])          # the reverse disagreement
        self.assertTrue(c(None, True, {"feasible": False}, 5.0, bound="below")["flagged"])
        self.assertFalse(c(None, True, None, 5.0, bound="refused")["flagged"])

    def test_contradiction_text_names_the_shared_erp_in_use(self):
        res = integration.run({"equity_risk_premium_pct": 6.0}, monitoring=None)
        self.assertIn("6.00%", res["contradiction"]["text"])
        self.assertNotIn("5.00%", res["contradiction"]["text"])

    def test_break_even_row_shows_no_rule_action(self):
        row = next(r for r in self.res["erp_map"] if r["label"] == "implied by NVDA's price")
        self.assertEqual(row["corporate_action"], "BREAK-EVEN (value = price)")
        self.assertAlmostEqual(row["erp_pct"], self.res["link"]["implied_erp_pct"], places=12)   # not rounded

    def test_integration_leaves_each_component_result_unchanged(self):
        p1 = json.loads((ROOT / "corporate" / "visible_output.json").read_text(encoding="utf-8"))
        cases = self.res["corporate"]["cases"]
        self.assertEqual([round(cases[k]["value_per_share"], 2) for k in ("low", "base", "high")],
                         p1["valuation"]["dcf_low_base_high_per_share"])
        self.assertEqual(self.res["corporate"]["decision"]["action"], p1["recommendation"]["action"])
        p2 = json.loads((ROOT / "investment" / "output" / "visible_output.json").read_text(encoding="utf-8"))
        mix = self.res["investment"]["base"]["portfolios"]["Constrained portfolio"]["weights"]
        self.assertEqual(dict(zip(self.res["investment"]["base"]["tickers"], [round(w, 2) for w in mix])),
                         p2["portfolios"]["Constrained portfolio"]["weights_pct"])

    def test_project2_typed_stop_levels_match_the_computed_ones(self):
        # COMMITTEE_ACTION is Drew's recorded text; its numbers must still match the engine.
        built = self.res["investment"]
        self.assertIn(f"{built['inflation_ceiling']:.2f}%", investment.COMMITTEE_ACTION)
        self.assertIn(f"{built['erp_floor']:.2f}%", investment.COMMITTEE_ACTION)

    def test_erp_map_contains_shared_floor_and_implied(self):
        labels = [row["label"] for row in self.res["erp_map"]]
        self.assertEqual(sorted(labels), sorted(["shared ERP", "reserve stop level", "implied by NVDA's price"]))
        points = [row["erp_pct"] for row in self.res["erp_map"]]
        self.assertEqual(points, sorted(points))

    def test_refused_corporate_model_reports_instead_of_crashing(self):
        res = integration.run(corp_overrides={"inject_fault": "opening_mapping_error"}, monitoring=None)
        self.assertFalse(res["all_checks_passed"])
        self.assertIn("REFUSED", integration.report(res))
        self.assertEqual(integration.visible_output(res)["corporate"]["dcf_low_base_high_per_share"], [None] * 3)
        self.assertEqual(res["link"]["bound"], "refused")


class Monitoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.corp_in, _ = integration.component_inputs()
        cls.comps = corporate.comparables()
        cls.base_action = integration.corporate_action_at(cls.corp_in, cls.comps)["action"]

    def _mon(self, **statuses):
        ids = ("revenue", "gross_margin", "purchase_obligations", "export_controls")
        return {"status": "accepted",
                "triggers": [{"id": i, "name": i, "status": statuses.get(i, "holds"), "detail": ""} for i in ids]}

    def test_all_holds_leaves_the_action_unchanged(self):
        result = integration.monitored_corporate_action(self.corp_in, self.comps, self._mon())
        self.assertEqual(result["action"], self.base_action)
        self.assertFalse(result["escalate"])

    def test_margin_breach_turns_watch_into_do_not_initiate(self):
        self.assertEqual(self.base_action, "WATCH/DEFER")
        result = integration.monitored_corporate_action(self.corp_in, self.comps, self._mon(gross_margin="breached"))
        self.assertEqual(result["action"], "DO NOT INITIATE")
        self.assertTrue(result["escalate"])

    def test_revenue_breach_turns_watch_into_do_not_initiate(self):
        result = integration.monitored_corporate_action(self.corp_in, self.comps, self._mon(revenue="breached"))
        self.assertEqual(result["action"], "DO NOT INITIATE")

    def test_breach_overrides_initiate(self):
        # Even when the price is below the DCF value (here forced by a 0.3 beta), a breached 10-Q trigger
        # means DO NOT INITIATE: the corporate reversal trigger is unconditional.
        cheap = integration.corporate.apply_overrides(self.corp_in, {"beta": 0.3})
        self.assertEqual(integration.corporate_action_at(cheap, self.comps)["action"], "INITIATE")
        result = integration.monitored_corporate_action(cheap, self.comps, self._mon(gross_margin="breached"))
        self.assertEqual(result["action"], "DO NOT INITIATE")

    def test_escalate_flag_from_trigger_is_used(self):
        mon = self._mon()
        mon["triggers"][0]["escalate"] = True        # e.g. revenue below 90,000 but still 'weakened'
        mon["triggers"][0]["status"] = "weakened"
        result = integration.monitored_corporate_action(self.corp_in, self.comps, mon)
        self.assertEqual(result["action"], self.base_action)
        self.assertTrue(result["escalate"])

    def test_narrative_breach_escalates_without_changing_the_rule(self):
        result = integration.monitored_corporate_action(self.corp_in, self.comps, self._mon(export_controls="breached"))
        self.assertEqual(result["action"], self.base_action)
        self.assertTrue(result["escalate"])

    def test_rejected_or_missing_reading_changes_nothing(self):
        self.assertIsNone(integration.monitored_corporate_action(self.corp_in, self.comps, None))
        self.assertIsNone(integration.monitored_corporate_action(self.corp_in, self.comps, {"status": "rejected"}))


class CommandLine(unittest.TestCase):
    def test_prefixes_parse_to_each_component(self):
        shared, corp, inv = integration.parse_sets(["shared.equity_risk_premium_pct=4.5", "corp.beta=1.9",
                                                    "inv.window_months=36", "corp.sbc_as_cash_cost=True"])
        self.assertEqual(shared, {"equity_risk_premium_pct": 4.5})
        self.assertEqual(corp, {"beta": 1.9, "sbc_as_cash_cost": True})
        self.assertEqual(inv, {"window_months": 36})
        self.assertIsInstance(inv["window_months"], int)

    def test_bad_sets_refused(self):
        for bad in (["vol_cap=9"], ["x.vol_cap=9"], ["corp.revenue_growth=0.1"], ["shared.beta=2"],
                    ["inv.nope=1"]):
            with self.assertRaises(SystemExit, msg=bad):
                integration.parse_sets(bad)

    def test_command_line_refuses_unknown_or_malformed_arguments(self):
        for argv in (["--bogus"], ["--set"], ["--set", "corp.sbc_as_cash_cost=maybe"], ["--set", "inv.vol_cap=x"]):
            with self.assertRaises(SystemExit, msg=argv):
                integration.main(argv)

    def test_window_months_override_runs(self):
        # Project 2's --set path used to crash here (36 parsed as a float, used as a slice index).
        res = integration.run(inv_overrides=investment.parse_overrides(["window_months=36"]), monitoring=None)
        self.assertEqual(res["investment"]["base"]["months"], 36)


if __name__ == "__main__":
    unittest.main()
