"""Tests for the GenAI component's guard, trigger rules and API handling. No network is used.

Run from the capstone folder:   python -m unittest test_genai -v

The filing text below is a short synthetic stand-in, written for these tests; it is not NVIDIA's filing.
"""

import copy
import hashlib
import json
import pathlib
import tempfile
import unittest

import genai

FILING = """Condensed Consolidated Statements of Income (In millions)
Revenue $ 101,500 $ 57,006
Cost of revenue 25,800 15,157
Gross profit 75,700 41,849
Inventories
Total inventories $ 24,100 $ 21,403
Outstanding inventory purchase and long-term supply obligations totaled $70.0 billion, including
excess inventory purchase obligations of $2,900 million.
In the third quarter, the USG did not impose new license requirements on our data center products,
and the export control rules in effect at the start of the quarter remained unchanged."""

GOOD = {
    "facts": {
        "revenue_quarter": {"value": 101500, "quote": "Revenue $ 101,500 $ 57,006"},
        "revenue_prior_year_quarter": {"value": 57006, "quote": "Revenue $ 101,500 $ 57,006"},
        "gross_profit_quarter": {"value": 75700, "quote": "Gross profit 75,700 41,849"},
        "inventory": {"value": 24100, "quote": "Total inventories $ 24,100 $ 21,403"},
        "excess_purchase_obligations": {"value": 2900,
                                        "quote": "excess inventory purchase obligations of $2,900 million"},
    },
    "export_controls": {"status": "holds",
                        "quote": "the USG did not impose new license requirements on our data center products",
                        "reason": "No new restriction in the quarter."},
}


def reply_for(parsed):
    return "Here is the JSON:\n```json\n" + json.dumps(parsed) + "\n```"


class Guard(unittest.TestCase):
    def test_good_reply_passes(self):
        passed, errors = genai.guard(copy.deepcopy(GOOD), FILING)
        self.assertTrue(passed, errors)

    def test_quote_matching_ignores_whitespace_and_line_breaks(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["quote"] = "Revenue\n$101,500"
        self.assertTrue(genai.guard(parsed, FILING)[0])

    def test_invented_quote_rejected(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["gross_profit_quarter"]["quote"] = "Gross profit was 75,700 for the quarter"
        passed, errors = genai.guard(parsed, FILING)
        self.assertFalse(passed)
        self.assertIn("not found word for word", errors[0])

    def test_number_not_in_its_own_quote_rejected(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["value"] = 110000      # real quote, wrong number
        passed, errors = genai.guard(parsed, FILING)
        self.assertFalse(passed)
        self.assertIn("not one of the numbers printed", errors[0])

    def test_required_fact_missing_rejected(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["inventory"] = {"value": None, "quote": ""}
        self.assertFalse(genai.guard(parsed, FILING)[0])

    def test_optional_fact_may_be_null(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["excess_purchase_obligations"] = {"value": None, "quote": ""}
        self.assertTrue(genai.guard(parsed, FILING)[0])

    def test_invariant_gross_profit_below_revenue(self):
        text = FILING + "\nGross profit 175,700"
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["gross_profit_quarter"] = {"value": 175700, "quote": "Gross profit 175,700"}
        passed, errors = genai.guard(parsed, text)
        self.assertFalse(passed)
        self.assertIn("invariant", errors[0])

    def test_unknown_status_or_invented_export_quote_rejected(self):
        parsed = copy.deepcopy(GOOD)
        parsed["export_controls"]["status"] = "fine"
        self.assertFalse(genai.guard(parsed, FILING)[0])
        parsed = copy.deepcopy(GOOD)
        parsed["export_controls"]["quote"] = "The USG lifted all restrictions on China."
        self.assertFalse(genai.guard(parsed, FILING)[0])

    def test_number_must_be_a_whole_printed_number(self):
        # 1,500 is a piece of 101,500 in the quote, not a number printed there.
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["value"] = 1500
        passed, errors = genai.guard(parsed, FILING)
        self.assertFalse(passed)
        self.assertIn("not one of the numbers printed", errors[0])

    def test_nan_infinity_and_negative_rejected(self):
        for bad in (float("nan"), float("inf"), -101500):
            parsed = copy.deepcopy(GOOD)
            parsed["facts"]["revenue_quarter"]["value"] = bad
            self.assertFalse(genai.guard(parsed, FILING)[0], bad)
        record = genai.make_record('{"facts": {"revenue_quarter": {"value": NaN}}}', "api", "m", FILING, {}, "p")
        self.assertEqual(record["status"], "rejected")

    def test_year_to_date_column_rejected(self):
        # A Q3 row prints four numbers; the model takes the prior year's NINE-MONTH total as the prior quarter.
        text = FILING + "\nRevenue $ 96,000 $ 46,743 $ 250,000 $ 148,515"
        parsed = copy.deepcopy(GOOD)
        quote = "Revenue $ 96,000 $ 46,743 $ 250,000 $ 148,515"
        parsed["facts"]["revenue_quarter"] = {"value": 96000, "quote": quote}
        parsed["facts"]["revenue_prior_year_quarter"] = {"value": 148515, "quote": quote}
        parsed["facts"]["gross_profit_quarter"] = {"value": 75700, "quote": "Gross profit 75,700 41,849"}
        passed, errors = genai.guard(parsed, text)
        self.assertFalse(passed)
        self.assertIn("year-to-date column", errors[0])

    def test_nine_month_revenue_as_quarter_rejected(self):
        text = FILING + "\nRevenue $ 96,000 $ 46,743 $ 250,000 $ 148,515"
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"] = {"value": 250000, "quote": "Revenue $ 96,000 $ 46,743 $ 250,000 $ 148,515"}
        self.assertFalse(genai.guard(parsed, text)[0])

    def test_export_quote_must_be_about_export_controls(self):
        parsed = copy.deepcopy(GOOD)
        parsed["export_controls"]["quote"] = "Gross profit 75,700 41,849"    # real text, wrong topic
        passed, errors = genai.guard(parsed, FILING)
        self.assertFalse(passed)
        self.assertIn("not about export controls", errors[0])

    def test_string_number_rejected(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["value"] = "101,500"
        self.assertFalse(genai.guard(parsed, FILING)[0])

    def test_known_answer_for_the_q2_filing(self):
        meta = {"period": genai.KNOWN_PERIOD}
        passed, errors = genai.guard(copy.deepcopy(GOOD), FILING, meta)    # 101,500 is not Q2's 96,221
        self.assertFalse(passed)
        self.assertIn("known answer", errors[0])


class Triggers(unittest.TestCase):
    def statuses(self, parsed):
        return {t["id"]: t["status"] for t in genai.evaluate_triggers(parsed)}

    def test_good_quarter(self):
        # 75,700 / 101,500 = 74.58%: above the 67% floor, below the 75% forecast -> weakened.
        # 2,900 / 24,100 = 12.03%: under the 12.8% trigger.
        self.assertEqual(self.statuses(GOOD), {"revenue": "holds", "gross_margin": "weakened",
                                               "purchase_obligations": "holds", "export_controls": "holds"})

    def test_thresholds(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["value"] = 56000          # below a year earlier
        parsed["facts"]["gross_profit_quarter"]["value"] = 37000     # 66.07% < 67%
        parsed["facts"]["excess_purchase_obligations"]["value"] = 3200   # 13.3% > 12.8%
        self.assertEqual(self.statuses(parsed), {"revenue": "breached", "gross_margin": "breached",
                                                 "purchase_obligations": "breached", "export_controls": "holds"})

    def test_revenue_below_q2_is_weakened(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["value"] = 93000
        self.assertEqual(self.statuses(parsed)["revenue"], "weakened")
        self.assertFalse(genai.evaluate_triggers(parsed)[0]["escalate"])

    def test_revenue_below_90000_escalates(self):
        # DRIVER_RECORD: Q3 below 90,000 changes the FY2027E growth driver, so the valuation must be rerun.
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["revenue_quarter"]["value"] = 85000
        revenue = genai.evaluate_triggers(parsed)[0]
        self.assertEqual(revenue["status"], "weakened")
        self.assertTrue(revenue["escalate"])

    def test_missing_purchase_obligations_reported_as_such(self):
        parsed = copy.deepcopy(GOOD)
        parsed["facts"]["excess_purchase_obligations"] = {"value": None, "quote": ""}
        self.assertEqual(self.statuses(parsed)["purchase_obligations"], "not reported")


class Records(unittest.TestCase):
    META = {"period": "2026-10-25", "filed": "2026-11-20"}

    def test_reply_in_a_code_fence_is_accepted(self):
        record = genai.make_record(reply_for(GOOD), "api", "test-model", FILING, self.META, "prompt")
        self.assertEqual(record["status"], "accepted")
        self.assertEqual(len(record["triggers"]), 4)

    def test_non_json_reply_rejected(self):
        record = genai.make_record("I could not find the numbers.", "api", "m", FILING, self.META, "p")
        self.assertEqual(record["status"], "rejected")
        self.assertIsNone(record["triggers"])

    def test_saved_record_is_re_guarded_on_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            originals = genai.FILING_TEXT, genai.FILING_META
            try:
                genai.FILING_TEXT, genai.FILING_META = tmp / "filing.txt", tmp / "filing.json"
                meta = dict(self.META, text_sha256=hashlib.sha256(FILING.encode("utf-8")).hexdigest())
                genai.FILING_TEXT.write_text(FILING, encoding="utf-8")
                genai.FILING_META.write_text(json.dumps(meta), encoding="utf-8")
                record = genai.make_record(reply_for(GOOD), "api", "m", FILING, meta, "p")
                path = tmp / "record.json"
                path.write_text(json.dumps(record), encoding="utf-8")
                self.assertEqual(genai.load_monitoring(path)["status"], "accepted")
                # Someone edits the saved number by hand: the reload must reject it.
                record["parsed"]["facts"]["gross_profit_quarter"]["value"] = 90000
                path.write_text(json.dumps(record), encoding="utf-8")
                self.assertEqual(genai.load_monitoring(path)["status"], "rejected")
                # A newer filing replaces the old one: the old reading is stale, not re-checked against it.
                record["parsed"]["facts"]["gross_profit_quarter"]["value"] = 75700
                path.write_text(json.dumps(record), encoding="utf-8")
                genai.FILING_TEXT.write_text(FILING + "\nA later filing.", encoding="utf-8")
                self.assertEqual(genai.load_monitoring(path)["status"], "stale")
                path.write_text("{not json", encoding="utf-8")
                self.assertEqual(genai.load_monitoring(path)["status"], "rejected")
                self.assertEqual(genai.load_monitoring(tmp / "missing.json")["status"], "not run")
            finally:
                genai.FILING_TEXT, genai.FILING_META = originals


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


class Api(unittest.TestCase):
    def poster(self, responses):
        calls = []

        def post(url, headers, json, timeout):
            calls.append(json)
            return responses.pop(0)
        return post, calls

    def test_null_body_is_retried(self):
        ok = {"choices": [{"message": {"content": "{}"}}]}
        post, calls = self.poster([FakeResponse(200, None), FakeResponse(429, {}), FakeResponse(200, ok)])
        self.assertEqual(genai.call_genai("p", "key", "model", post=post, sleep=lambda s: None), "{}")
        self.assertEqual(len(calls), 3)
        self.assertEqual(calls[0]["temperature"], 0)

    def test_gives_up_after_retries(self):
        post, _ = self.poster([FakeResponse(200, None)] * 3)
        with self.assertRaises(genai.GenAIError):
            genai.call_genai("p", "key", "model", post=post, sleep=lambda s: None)

    def test_auth_error_is_not_retried(self):
        post, calls = self.poster([FakeResponse(401, {"detail": "bad key"})])
        with self.assertRaises(genai.GenAIError):
            genai.call_genai("p", "key", "model", post=post, sleep=lambda s: None)
        self.assertEqual(len(calls), 1)


class FilingText(unittest.TestCase):
    def test_html_to_text_drops_hidden_xbrl_and_scripts(self):
        markup = ("<html><body><ix:header><ix:hidden>SECRET 999</ix:hidden></ix:header>"
                  "<script>var x=1;</script><table><tr><td>Revenue</td><td>$&#160;101,500</td></tr></table>"
                  "<p>Gross profit 75,700</p></body></html>")
        text = genai.html_to_text(markup)
        self.assertNotIn("SECRET", text)
        self.assertNotIn("var x", text)
        self.assertIn("Revenue $ 101,500", text)
        self.assertIn("Gross profit 75,700", text)

    def test_excerpts_keep_the_passages_the_model_needs(self):
        text = "filler " * 2000 + FILING + " filler" * 2000
        out = genai.excerpts(text)
        for needle in ("Gross profit 75,700", "Total inventories", "license requirements"):
            self.assertIn(needle, out)
        self.assertLess(len(out), len(text))


if __name__ == "__main__":
    unittest.main()
