"""Cross-component tests for the capstone integration layer.

Run from the capstone folder:   python -m unittest test_integration -v

These tests were drafted with Claude Code. Per the AI Boundary Card they are not evidence on their own:
the hand checks recorded in docs/validation-and-ai-use.md are.
"""

import json
import pathlib
import unittest

import integration
import market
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
        self.assertEqual(sorted(labels), sorted(["shared ERP", "reserve stop level (0.05 grid)",
                                                 "reserve break-even (exact)", "implied by NVDA's price",
                                                 "market-wide (Damodaran, 2026-10-01)"]))
        points = [row["erp_pct"] for row in self.res["erp_map"]]
        self.assertEqual(points, sorted(points))

    def test_refused_corporate_model_reports_instead_of_crashing(self):
        res = integration.run(corp_overrides={"inject_fault": "opening_mapping_error"}, monitoring=None)
        self.assertFalse(res["all_checks_passed"])
        self.assertIn("REFUSED", integration.report(res))
        self.assertEqual(integration.visible_output(res)["corporate"]["dcf_low_base_high_per_share"], [None] * 3)
        self.assertEqual(res["link"]["bound"], "refused")


class Hurdle(unittest.TestCase):
    """Investment output (the reserve's break-even ERP) -> corporate input (NVDA valued at that ERP)."""

    @classmethod
    def setUpClass(cls):
        cls.res = integration.run(monitoring=None)
        cls.h = cls.res["hurdle"]

    def test_hurdle_is_the_reserves_exact_break_even_passed_into_the_corporate_engine(self):
        grid = self.res["investment"]["erp_floor"]
        self.assertEqual(self.h["grid_stop_pct"], grid)
        erp = self.h["hurdle_erp_pct"]
        self.assertTrue(grid - 0.05 < erp <= grid)                     # inside the grid step below 4.85%
        inv_in, data = self.res["inv_inputs"], engine.load_data(self.res["inv_inputs"])
        self.assertTrue(integration.investment_at(inv_in, data, erp)["feasible"])
        self.assertFalse(integration.investment_at(inv_in, data, erp - 1e-6)["feasible"])
        value = corporate.value_per_share(corporate.apply_overrides(
            self.res["corp_inputs"], {"equity_risk_premium": erp / 100}))
        self.assertAlmostEqual(self.h["value_at_hurdle"], value, places=9)
        row = next(r for r in self.res["erp_map"] if r["label"] == "reserve break-even (exact)")
        self.assertAlmostEqual(self.h["value_at_hurdle"], row["corporate_value_per_share"], places=9)

    def test_break_even_price_is_a_fixed_point(self):
        # The WACC weights equity at the market price, so the break-even price P solves P = value(P).
        hp = self.h["hurdle_price"]
        at_hp = corporate.value_per_share(corporate.apply_overrides(
            self.res["corp_inputs"], {"equity_risk_premium": self.h["hurdle_erp_pct"] / 100, "price": hp}))
        self.assertAlmostEqual(at_hp, hp, places=6)
        corp_in = self.res["corp_inputs"]
        self.assertTrue(integration.hurdle(dict(corp_in, price=hp - 0.01), self.h["hurdle_erp_pct"])["meets"])
        self.assertFalse(integration.hurdle(dict(corp_in, price=hp + 0.01), self.h["hurdle_erp_pct"])["meets"])

    def test_price_between_true_break_even_and_grid_point_is_consistent(self):
        # Review finding: at a price implying ~4.84% the grid hurdle said NO while the reserve kept a mix.
        res = integration.run(corp_overrides={"price": 81.28}, monitoring=None)
        h = res["hurdle"]
        self.assertTrue(h["meets"])
        self.assertTrue(res["link"]["investment_at_implied_erp"]["feasible"])
        self.assertTrue(res["all_checks_passed"])

    def test_grid_floor_at_the_bottom_of_the_grid_is_solved_below_it(self):
        # Review finding: with a 1% real target the grid's first point (3%) already passes.
        res = integration.run(inv_overrides={"real_return_target": 1.0}, monitoring=None)
        h = res["hurdle"]
        self.assertLess(h["hurdle_erp_pct"], 3.0)
        self.assertEqual(h["meets"], res["link"]["investment_at_implied_erp"]["feasible"])
        self.assertTrue(res["all_checks_passed"])

    def test_check_catches_a_hurdle_that_contradicts_the_reserve_engine(self):
        self.assertFalse(integration.hurdle_agrees(dict(self.h, reserve_feasible_at_offered=True)))

    def test_base_case_nvda_does_not_meet_the_reserves_erp(self):
        self.assertFalse(self.h["meets"])
        self.assertLess(self.h["offered_erp_pct"], self.h["hurdle_erp_pct"])
        self.assertAlmostEqual(self.h["price_change_needed_pct"],
                               (self.h["hurdle_price"] / self.h["price"] - 1) * 100, places=9)
        self.assertLess(self.h["price_change_needed_pct"], 0)

    def test_two_way_check_is_recorded_and_passes(self):
        check = next(c for c in self.res["checks"] if c["check"].startswith("Hurdle test agrees"))
        self.assertTrue(check["passed"])
        self.assertTrue(self.res["all_checks_passed"])

    def test_a_low_enough_price_meets_the_hurdle(self):
        res = integration.run(corp_overrides={"price": 50.0}, monitoring=None)
        h = res["hurdle"]
        self.assertTrue(h["meets"])
        self.assertGreaterEqual(h["offered_erp_pct"], h["hurdle_erp_pct"])
        self.assertGreater(h["price_change_needed_pct"], 0)
        self.assertTrue(integration.hurdle_agrees(h))
        self.assertIn("NVDA MEETS", integration.report(res))

    def test_price_exactly_at_the_hurdle_price_meets_it(self):
        corp_in = dict(self.res["corp_inputs"], price=self.h["hurdle_price"] - 1e-6)
        self.assertTrue(integration.hurdle(corp_in, self.h["hurdle_erp_pct"])["meets"])

    def test_disagreement_between_the_two_tests_is_caught(self):
        bad = dict(self.h, meets=True)                   # price test says yes, offered ERP says no
        self.assertFalse(integration.hurdle_agrees(bad))
        self.assertFalse(integration.hurdle_agrees(dict(self.h, meets=True, offered_erp_pct=None, offered_bound="below")))
        self.assertTrue(integration.hurdle_agrees(dict(self.h, meets=False, offered_erp_pct=None, offered_bound="below")))

    def test_no_stop_level_or_refused_model_reports_instead_of_crashing(self):
        self.assertIsNone(integration.hurdle(self.res["corp_inputs"], None))
        self.assertIn("no passing mix at any ERP", integration.hurdle_lines(None)[0])
        res = integration.run(corp_overrides={"inject_fault": "opening_mapping_error"}, monitoring=None)
        self.assertIsNone(res["hurdle"]["meets"])
        self.assertIn("refused to value NVDA", integration.report(res))
        self.assertIsNone(integration.visible_output(res)["hurdle"]["nvda_meets_the_reserve_erp"])

    def test_value_curve_falls_as_the_erp_rises_and_crosses_the_price_at_the_offered_erp(self):
        values = [p["value_per_share"] for p in self.res["value_curve"]]
        self.assertEqual(values, sorted(values, reverse=True))
        below = [p for p in self.res["value_curve"] if p["erp_pct"] <= self.h["offered_erp_pct"]]
        above = [p for p in self.res["value_curve"] if p["erp_pct"] > self.h["offered_erp_pct"]]
        self.assertTrue(all(p["value_per_share"] >= self.h["price"] for p in below))
        self.assertTrue(all(p["value_per_share"] < self.h["price"] for p in above))


class MarketSinceAnalysis(unittest.TestCase):
    """Later NVDA closes re-tested with the same engines; the valuation itself is not re-dated."""

    @classmethod
    def setUpClass(cls):
        cls.res = integration.run(monitoring=None)
        cls.inv_in = cls.res["inv_inputs"]
        cls.data = engine.load_data(cls.inv_in)

    def update(self, prices):
        return integration.market_update(self.res["corp_inputs"], self.res["hurdle"], self.inv_in, self.data,
                                         prices=prices, events=[])

    def test_key_points_are_the_analysis_close_the_low_since_and_the_latest(self):
        prices = [("2026-10-13", 230.0), ("2026-10-14", 221.3), ("2026-11-20", 125.5), ("2026-12-01", 156.7)]
        k = market.key_points(prices, "2026-10-14")
        self.assertEqual((k["analysis"]["date"], k["low"]["date"], k["latest"]["date"]),
                         ("2026-10-14", "2026-11-20", "2026-12-01"))

    def test_a_fall_below_the_break_even_price_meets_the_hurdle(self):
        be = self.res["hurdle"]["hurdle_price"]
        m = self.update([("2026-10-14", 221.30), ("2026-11-20", be - 1.0), ("2026-12-01", be + 30.0)])
        low, latest = m["points"][1], m["points"][2]
        self.assertTrue(low["meets_reserve_erp"])
        self.assertGreaterEqual(low["implied_erp_pct"], self.res["hurdle"]["hurdle_erp_pct"])
        self.assertTrue(low["reserve_has_mix_at_implied"])          # the hurdle and the reserve engine agree
        self.assertFalse(latest["meets_reserve_erp"])
        self.assertAlmostEqual(low["change_vs_analysis_pct"], ((be - 1.0) / 221.30 - 1) * 100, places=9)

    def test_implied_erp_at_a_later_close_values_nvda_at_that_close(self):
        m = self.update([("2026-10-14", 221.30), ("2026-12-01", 156.67)])
        latest = m["points"][-1]
        value = corporate.value_per_share(corporate.apply_overrides(
            self.res["corp_inputs"], {"price": 156.67, "equity_risk_premium": latest["implied_erp_pct"] / 100}))
        self.assertAlmostEqual(value, 156.67, places=2)

    def test_analysis_point_reproduces_the_frozen_result(self):
        m = self.update([("2026-10-14", 221.30), ("2026-12-01", 156.67)])
        first = m["points"][0]
        self.assertAlmostEqual(first["implied_erp_pct"], self.res["link"]["implied_erp_pct"], places=9)
        self.assertEqual(first["rule_action"], self.res["corporate"]["decision"]["action"])

    def test_no_price_file_reports_instead_of_crashing(self):
        self.assertIsNone(self.update([]))
        self.assertIn("market.py --fetch", integration.market_lines(None)[0])


class MarketWideErp(unittest.TestCase):
    """Damodaran's implied ERP for the S&P 500 as an independent source, read from the saved workbook."""

    @classmethod
    def setUpClass(cls):
        cls.res = integration.run(monitoring=None)
        cls.m = cls.res["market_erp"]
        cls.saved = market.load_market_erp()

    def test_saved_file_matches_the_workbook_and_its_hash(self):
        import hashlib
        self.assertEqual(hashlib.sha256(market.ERP_BOOK.read_bytes()).hexdigest(), self.saved["file_sha256"])
        rebuilt = market.build_market_erp()            # re-parsed offline, no network
        self.assertEqual(rebuilt["anchor"], self.saved["anchor"])
        self.assertEqual(rebuilt["later"], self.saved["later"])

    def test_headline_column_reproduces_his_published_figures(self):
        self.assertEqual(self.saved["headline_check"]["2026-01-01"], 4.23)
        self.assertEqual(self.saved["headline_check"]["2026-03-01"], 4.37)

    def test_anchor_is_inside_the_as_of_boundary(self):
        self.assertLessEqual(self.m["date"], corporate.MARKET["price_date"])
        self.assertTrue(all(r["date"] > corporate.MARKET["price_date"] for r in self.saved["later"]))

    def test_reserve_feasibility_at_the_anchor_follows_the_break_even(self):
        # independent of the anchor code: the reserve passes iff the ERP is at least its exact break-even
        self.assertEqual(self.m["reserve_feasible"], self.m["erp_pct"] >= self.res["hurdle"]["hurdle_erp_pct"])

    def test_rebased_figures_hold_his_expected_market_return(self):
        em = self.m["tbond_pct"] + self.m["erp_pct"]
        self.assertAlmostEqual(self.m["rebased_pct"]["corporate_rf"], em - 5.19, places=2)
        self.assertAlmostEqual(self.m["rebased_pct"]["reserve_dgs10"], em - self.res["rates"]["DGS10"][1], places=9)

    def test_nvda_value_at_the_anchor_matches_the_erp_map_row(self):
        row = next(r for r in self.res["erp_map"] if r["label"].startswith("market-wide"))
        self.assertAlmostEqual(row["corporate_value_per_share"], self.m["nvda_value_per_share"], places=9)


class ReverseStress(unittest.TestCase):
    """What would have to be true, at the 14 Oct price, for NVDA to pay the reserve's break-even ERP."""

    @classmethod
    def setUpClass(cls):
        cls.res = integration.run(monitoring=None, extras=True)
        cls.r = cls.res["reverse_stress"]
        cls.erp = cls.res["hurdle"]["hurdle_erp_pct"] / 100

    def value(self, beta=None, shift=0.0):
        c = corporate.apply_overrides(self.res["corp_inputs"], {"equity_risk_premium": self.erp})
        if beta is not None:
            c = corporate.apply_overrides(c, {"beta": beta})
        path = list(c["revenue_growth"])
        return corporate.value_per_share(corporate.apply_overrides(c, {"revenue_growth": path[:1] + [g + shift for g in path[1:]]}))

    def test_uses_the_frozen_price_not_a_later_one(self):
        self.assertEqual(self.r["price"], corporate.MARKET["price"])

    def test_every_solved_point_is_worth_the_price(self):
        for f in self.r["frontier"]:
            if f["solved"]:
                self.assertAlmostEqual(self.value(f["beta"], f["growth_shift_pp"] / 100), self.r["price"], delta=0.05)

    def test_required_growth_rises_with_beta(self):
        shifts = [f["growth_shift_pp"] for f in self.r["frontier"] if f["solved"]]
        self.assertEqual(shifts, sorted(shifts))

    def test_base_beta_point_agrees_with_the_corporate_reverse_dcf(self):
        c = corporate.apply_overrides(self.res["corp_inputs"], {"equity_risk_premium": self.erp})
        self.assertAlmostEqual(self.r["at_base_beta"]["growth_shift_pp"] / 100, corporate.reverse_dcf(c)["growth_shift"], places=5)

    def test_beta_alone_values_the_base_forecast_at_the_price(self):
        self.assertAlmostEqual(self.value(self.r["beta_alone"]), self.r["price"], delta=0.05)


class RollingImpliedErp(unittest.TestCase):
    """The implied ERP at every close since the analysis date; price-only."""

    @classmethod
    def setUpClass(cls):
        cls.res = integration.run(monitoring=None, extras=True)
        cls.ro = cls.res["rolling"]

    def test_no_close_before_the_analysis_date(self):
        self.assertTrue(all(r["date"] >= corporate.MARKET["price_date"] for r in self.ro["rows"]))

    def test_end_points_match_the_frozen_and_latest_results(self):
        self.assertAlmostEqual(self.ro["rows"][0]["implied_erp_pct"], self.res["link"]["implied_erp_pct"], places=9)
        latest = self.res["market"]["points"][-1]
        self.assertAlmostEqual(self.ro["rows"][-1]["implied_erp_pct"], latest["implied_erp_pct"], places=9)

    def test_meets_flags_agree_with_the_hurdle(self):
        h = self.res["hurdle"]
        for r in self.ro["rows"][::7]:
            c = corporate.apply_overrides(self.res["corp_inputs"], {"price": r["close"]})
            self.assertEqual(r["meets"], integration.hurdle(c, h["hurdle_erp_pct"], r["implied_erp_pct"])["meets"])

    def test_closest_approach_is_the_highest_implied_erp(self):
        self.assertEqual(self.ro["closest"]["implied_erp_pct"], max(r["implied_erp_pct"] for r in self.ro["rows"]))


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
