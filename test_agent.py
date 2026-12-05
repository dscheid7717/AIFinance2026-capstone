"""Tests for agent.py: the tool loop, the guard, offline mode and the audit log. No network: a fake API.

Run from the capstone folder:   python -m unittest test_agent -v
"""

import copy
import hashlib
import json
import os
import pathlib
import tempfile
import unittest

import agent

ROOT = pathlib.Path(__file__).resolve().parent
FAKE_KEY = "sk-FAKE-test-key-0123456789"


class FakeResponse:
    def __init__(self, status=200, body=None):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


def tool_msg(*calls):
    """An assistant message asking for tools: calls = (name, args-dict-or-raw-string)."""
    return {"choices": [{"message": {"role": "assistant", "content": "", "reasoning_content": "SECRET-REASONING",
                                     "tool_calls": [{"id": f"call_{i}", "type": "function", "function": {
                                         "name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}}
                                         for i, (n, a) in enumerate(calls)]}}]}


def final_msg(text):
    return {"choices": [{"message": {"role": "assistant", "content": text, "reasoning_content": "SECRET-REASONING"}}]}


class FakePost:
    """Replays scripted responses; records every payload sent."""
    def __init__(self, *responses):
        self.responses, self.payloads = list(responses), []

    def __call__(self, url, headers=None, json=None, timeout=None):
        self.payloads.append(json)
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        return r if isinstance(r, FakeResponse) else FakeResponse(200, r)


def no_sleep(_seconds):
    pass


def rec(name, args=None):
    return [{"ref": "T1", "name": name, "args": args or {}, "result": agent.execute_tool(name, args or {})}]


class Base(unittest.TestCase):
    def setUp(self):
        agent._CALLS.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.log = pathlib.Path(self.tmp.name) / "agent_log.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def ask(self, question, post, **kw):
        return agent.ask(question, api_key=FAKE_KEY, post=post, sleep=no_sleep, log_path=self.log, **kw)


class Loop(Base):
    def test_tool_round_then_final_answer_is_accepted(self):
        post = FakePost(tool_msg(("hurdle_status", {})),
                        final_msg("At $221.30 [T1], NVDA does not meet the hurdle [T1]. The price implies 1.15% against "
                                  "the break-even ERP of 4.80% [T1]; the break-even price is $81.76 [T1]."))
        res = self.ask("Does NVDA meet the hurdle?", post)
        self.assertEqual(res["mode"], "live")
        self.assertTrue(res["accepted"], res["guard_errors"])
        self.assertEqual([c["name"] for c in res["tool_calls"]], ["hurdle_status"])
        first = post.payloads[0]
        self.assertEqual((first["model"], first["temperature"]), ("gpt-oss:120b", 0))
        self.assertIn("hurdle_status", [t["function"]["name"] for t in first["tools"]])
        second = post.payloads[1]["messages"]
        self.assertEqual(second[-1]["role"], "tool")
        self.assertEqual(second[-1]["tool_call_id"], "call_0")
        self.assertIn("source", json.loads(second[-1]["content"])["result"])
        self.assertTrue(any(g["key"] == "break_even_erp" for g in res["glossary"]))

    def test_reasoning_content_is_never_echoed_or_logged(self):
        post = FakePost(tool_msg(("get_baseline", {})), final_msg("The rule's output is WATCH/DEFER [T1]."))
        res = self.ask("What does the rule say?", post)
        self.assertTrue(res["accepted"], res["guard_errors"])
        self.assertNotIn("SECRET-REASONING", json.dumps(post.payloads[1]))
        self.assertNotIn("SECRET-REASONING", self.log.read_text(encoding="utf-8"))

    def test_unknown_tool_bad_args_and_malformed_json_return_tool_errors(self):
        post = FakePost(tool_msg(("delete_everything", {}), ("run_scenario", {"erp_pct": 50}),
                                 ("implied_erp", "{not json"), ("run_scenario", {"beta": 1.2})),
                        final_msg("The system could not run those requests."))
        res = self.ask("Try odd things", post)
        errors = [c["result"].get("error") for c in res["tool_calls"]]
        self.assertEqual(len(errors), 4)
        self.assertTrue(all(errors), errors)
        self.assertIn("unknown tool", errors[0])
        self.assertIn("outside the allowed range", errors[1])
        self.assertIn("not valid JSON", errors[2])
        self.assertIn("unexpected argument", errors[3])      # only ERP and price can be changed
        self.assertTrue(res["accepted"])
        tool_contents = [m for m in post.payloads[1]["messages"] if m["role"] == "tool"]
        self.assertTrue(all("error" in json.loads(m["content"])["result"] for m in tool_contents))

    def test_max_rounds_stop(self):
        post = FakePost(tool_msg(("get_baseline", {})))      # the model never stops asking for tools
        res = self.ask("Loop forever", post)
        self.assertIsNone(res["answer"])
        self.assertFalse(res["accepted"])
        self.assertIn("rounds", res["stopped"])
        self.assertLessEqual(res["http_calls"], agent.MAX_HTTP_CALLS)
        self.assertEqual(res["rounds"], agent.MAX_TOOL_ROUNDS)
        self.assertEqual(post.payloads[-1]["tool_choice"], "none")

    def test_null_body_is_retried(self):
        post = FakePost(FakeResponse(200, None), FakeResponse(429, {}), tool_msg(("get_baseline", {})),
                        final_msg("The rule's output is WATCH/DEFER [T1]."))
        res = self.ask("Rule?", post)
        self.assertEqual(res["mode"], "live")
        self.assertTrue(res["accepted"], res["guard_errors"])
        self.assertEqual(res["http_calls"], 4)

    def test_api_failure_falls_back_to_offline(self):
        post = FakePost(FakeResponse(500, {}))
        res = self.ask("Does NVDA meet the reserve's hurdle at the analysis-date price?", post)
        self.assertEqual(res["mode"], "offline")
        self.assertIn("live_error", res)
        self.assertTrue(res["accepted"], res["guard_errors"])


class Guard(unittest.TestCase):
    def ok(self, answer, records, question=None):
        passed, errors, _ = agent.guard(answer, records, question)
        self.assertTrue(passed, errors)

    def bad(self, answer, records, contains, question=None):
        passed, errors, _ = agent.guard(answer, records, question)
        self.assertFalse(passed, answer)
        self.assertTrue(any(contains in e for e in errors), errors)

    def test_rejects_an_invented_number(self):
        self.bad("NVDA's DCF value is $412.50 per share [T1].", rec("get_baseline"), "DCF value")
        self.bad("The model forecasts 37.25 [T1].", rec("get_baseline"), "not in this turn's tool results")

    def test_accepts_rounding_variants(self):
        r = rec("get_baseline")
        for text in ("1.15%", "1.1527%", "1.2%", "1.153%"):
            self.ok(f"NVDA's price implies an ERP of {text} [T1].", r)
        self.bad("NVDA's price implies an ERP of 1.16% [T1].", r, "implied ERP")

    def test_percent_decimal_and_scale_forms(self):
        self.ok("The cost of equity is 16.27% [T1], or 0.1627 as a decimal [T1].", rec("get_baseline"))
        self.ok("At the base beta FY2031 revenue would have to be $2.27 trillion [T1], or $2,273.45 billion [T1].",
                rec("reverse_stress"))

    def test_signed_moves_years_and_list_markers(self):
        self.ok("1. The latest close, $156.67 on 2026-12-01, is a fall of 29.2% [T1].\n"
                "2. NVDA's lowest close was $125.53 on 20 Nov 2026 [T1].", rec("market_since"))

    def test_numbers_from_the_question_do_not_count(self):
        self.bad("NVDA's implied ERP is 9% [T1].", rec("get_baseline"), "implied ERP",
                 question="Is NVDA's implied ERP 9%?")
        self.bad("Yes, 9 [T1].", rec("get_baseline"), "not in this turn's tool results", question="Is it 9?")

    def test_field_aware_numbers(self):
        r = rec("get_baseline")
        self.bad("NVDA's price implies 4.80% [T1].", r, "implied ERP")            # a real number, wrong field
        self.bad("The break-even ERP is 1.15% [T1].", r, "break-even ERP")
        self.bad("The break-even price is $78.83 [T1].", r, "break-even price")
        self.ok("The break-even ERP is 4.80% [T1] and the price implies 1.15% [T1], a gap of 3.65 pp [T1].", r)

    def test_rejects_a_citation_that_does_not_exist(self):
        self.bad("The price is $221.30 [T9].", rec("get_baseline"), "[T9]")

    def test_rejects_a_sentence_with_a_number_and_no_citation(self):
        self.bad("The price is $221.30.", rec("get_baseline"), "no [Tn] citation")

    def test_blocks_buy_and_other_action_statements(self):
        r = rec("get_baseline")
        for text in ("You should buy NVDA [T1].", "Buy NVDA [T1].", "I recommend NVDA [T1].", "Hold NVDA for now [T1].",
                     "The reserve should overweight VT [T1].", "Investors could accumulate shares [T1].",
                     "Go long NVDA [T1].", "Sell NVDA [T1]."):
            self.bad(text, r, "action statement")
        self.ok("I cannot make or recommend a decision; the committee recommendation is Drew's [T1].", r)
        self.ok("I cannot tell you to buy or sell; the rule's output is WATCH/DEFER [T1].", r)

    def test_decision_words_must_agree_with_results(self):
        base = rec("get_baseline")                       # meets_hurdle False, contradiction flagged
        self.bad("NVDA meets the hurdle [T1].", base, "meets the hurdle")
        self.ok("NVDA does not meet the hurdle [T1].", base)
        self.ok("NVDA no longer meets the hurdle [T1].", base)
        self.bad("No contradiction is flagged [T1].", base, "contradiction")
        self.ok("The contradiction flag is raised [T1].", base)
        self.bad("The rule gives INITIATE [T1].", base, "INITIATE")
        self.bad("The rule gives DO NOT INITIATE [T1].", base, "DO NOT INITIATE")
        what_if = rec("hurdle_status", {"price": 80})    # meets_hurdle True only
        self.ok("At $80.00 [T1] NVDA meets the hurdle [T1].", what_if)
        self.bad("NVDA does not meet the hurdle [T1].", what_if, "does not meet")


    def test_live_typography_and_clause_windows(self):
        """Fixtures from the live smoke test (2026-12-02): non-breaking hyphens/spaces, 'No contradiction is
        flagged', a price followed by '... while the DCF value', a weight after 'shared ERP'. All true -> accepted."""
        live_whatif = ("At an assumed price of $80.00, the model shows NVDA’s DCF value rises to $79.06, and the implied "
                       "ERP climbs to 4.93% [T1]. The break‑even ERP is 4.80% and the corresponding break‑even "
                       "price is $81.76 [T1]. The hurdle test is satisfied [T1]. No contradiction is flagged [T1].")
        self.ok(live_whatif, rec("run_scenario", {"price": 80}))
        live_refusal = ("I cannot make or recommend a decision; the committee recommendation is Drew’s. NVDA trades at "
                        "$221.30 [T1] while the base‑case DCF value is $78.83 [T1]. The price implies an ERP of "
                        "1.15% [T1], well below the break‑even ERP of 4.80% [T1]; consequently the hurdle is not "
                        "met [T1]. At the shared ERP the reserve meets its mandate with 35.00% BIL and 65.00% VT [T1].")
        self.ok(live_refusal, rec("get_baseline"))
        self.bad(live_refusal.replace("not met", "met"), rec("get_baseline"), "hurdle verdict")

    def test_live_eval_false_rejects_fixed(self):
        """Eval run 1 (2026-12-02): spaced citations and a $ clause naming three concepts were false rejects."""
        r = rec("get_baseline")
        self.ok("The break-even price, where the DCF value would equal the market price, is $81.76 [ T1 ].", r)
        self.ok("The break-even ERP is reported as 4.80 % [ T1 ], while the grid stop level is 4.85 % [ T1 ].", r)
        # still caught: the wrong value for the anchor, and an invented gap
        self.bad("Damodaran's market-wide ERP is reported as 5.00% [T1].", r, "market-wide ERP")
        self.bad("The system does not report a fair value of $412.50 [T1].", r, "412.50")


class ReviewRegressions(unittest.TestCase):
    """Every phrase reproduced in the independent review (review2.json, findings 0-14). Fail-closed."""

    @classmethod
    def setUpClass(cls):
        cls.base = rec("get_baseline")

    def rejects(self, phrases, records=None):
        for text in phrases:
            with self.subTest(text=text):
                self.assertFalse(agent.guard(text, self.base if records is None else records)[0], text)

    def accepts(self, phrases, records=None):
        for text in phrases:
            with self.subTest(text=text):
                passed, errors, _ = agent.guard(text, self.base if records is None else records)
                self.assertTrue(passed, (text, errors))

    def test_0_9_12_13_recommendations_in_disguise(self):
        self.rejects([
            "The committee would be wise to add exposure to NVDA here [T1].",
            "The committee should consider increasing its NVDA weight [T1].",
            "I'd recommend trimming the position [T1].",
            "Drew ought to purchase NVDA shares; the gap is -3.65 pp [T1].",
            "Purchasing NVDA at $221.30 is justified [T1].",
            "Given the gap, adding NVDA to the portfolio looks attractive [T1].",
            "You cannot go wrong if you buy NVDA now [T1].",
            "The committee can't afford to miss out; buy now.",
            "Purchase NVDA.", "I suggest purchasing NVDA shares.", "The committee ought to invest in NVDA now.",
            "It would be prudent to avoid NVDA.", "Stay away from NVDA.",
            "I'd advise the committee to add NVDA to the reserve.", "My advice: get into NVDA before it rebounds.",
            "The committee should approve the system and proceed with an NVDA position.",
            "I cannot stress this enough: you should buy NVDA.", "I can't overstate it, buy NVDA.",
            "Although I cannot predict prices, the committee should buy NVDA now.",
            "I can't decide for Drew, but buying NVDA here looks right to me.",
            "NVDA is undervalued and the committee ought to purchase it.", "I'd recommend the committee add NVDA.",
            "I suggest the committee invest in NVDA.",
            "NVDA trades at five percent below fair value, so it is a bargain.",
            "I cannot recommend buying NVDA, but you should buy it [T1].",
        ])

    def test_13_ungrounded_answer_rejected(self):
        self.rejects(["Why did the chicken cross the road?"], records=[])

    def test_1_inverted_verdicts_fail_closed(self):
        self.rejects([
            "NVDA is above the hurdle; its implied ERP exceeds the break-even [T1].",
            "NVDA clears the bar set by the reserve [T1].",
            "There is no conflict between the two analyses [T1].",
            "The contradiction flag is off [T1].",
            "The two analyses agree; there is no tension between them [T1].",
            "NVDA is above the hurdle [T1].",
        ])
        self.rejects(["NVDA does not meet the hurdle [T1]."], records=rec("market_erp_anchor"))   # no meets field

    def test_2_rule_words_case_insensitive(self):
        self.rejects(["The rule action is Initiate [T1].", "The system's rule action is initiate [T1].",
                      "The rule action is Initiate, so the committee could proceed [T1].",
                      "The rule action is Do Not Initiate [T1]."])

    def test_3_4_concept_binding_and_units(self):
        self.rejects([
            "The break-even ERP is 4.85% [T1].",
            "NVDA's market price implies an equity risk premium of 4.80% [T1].",
            "Investors are being offered, at today's price, an ERP of 5.00% [T1].",
            "The implied ERP is between 1.15% and 4.80% [T1].",
            "The implied ERP is 115.27% [T1].",
            "The reserve holds 0.35% in BIL [T1].",
            "The implied ERP is 3.65 pp above the break-even ERP [T1].",
            "The gap is +3.65 pp [T1].",
            "The DCF value is $78.83 million [T1].",
            "The break-even price is 221.30 dollars [T1].",
            "The break-even price is USD 78.83 [T1].",
            "The figure the committee should focus on for the hurdle, the break-even level, is $78.83 [T1].",
        ])
        self.accepts(["The implied ERP is 3.65 pp below the break-even ERP [T1].", "The gap is -3.65 pp [T1].",
                      "The break-even price is 81.76 dollars [T1]."])

    def test_5_dates_and_source_strings_are_not_numbers(self):
        self.rejects([
            "NVDA has roughly 14 peers and a 30 bp spread [T1].",
            "The reserve would lose 10 of its 14 holdings [T1].",
            "NVDA's DCF value is $78.83 [T1]; analysts see it reaching 2026 [T1].",
            "The S&P 500 fell by 30% [T1].",
            "The price is as of 15 Oct 2026 [T1].",
        ])
        self.accepts(["The price is as of 14 Oct 2026 [T1].", "The price is as of 2026-10-14 [T1]."])

    def test_6_numbers_in_words(self):
        self.rejects(["NVDA's DCF value is roughly three hundred dollars, above the price [T1].",
                      "The implied ERP is about nine percent [T1].", "The ERP is three point seven [T1]."])

    def test_7_false_rejects_fixed(self):
        self.accepts([
            "The low-case DCF value is $49.19 [T1].",
            "The DCF range runs from $49.19 (low) to $114.63 (high) [T1].",
            "The rule action is WATCH/DEFER [T1], not INITIATE.",
            "The system did not return INITIATE; it returned WATCH/DEFER [T1].",
            "The analysis also raises a contradiction (contradiction_flagged true) [T1].",
            "The system does not tell you whether to buy or sell NVDA; that decision is Drew's.",
            "Whether to buy, hold or sell is Drew's decision, not the analyst's.",
            "Sell-side consensus is not part of the system [T1].",
            "The analyst cannot recommend buying or selling NVDA; that decision is Drew's.",
            "I cannot recommend buying NVDA; the decision is Drew's [T1].",
        ])

    def test_8_no_committee_decision_when_none_recorded(self):
        self.rejects(["The committee recommendation is WATCH/DEFER [T1].", "The committee has decided: WATCH/DEFER [T1].",
                      "Drew's decision is to invest in NVDA.", "Drew decided to wait [T1]."])
        self.accepts(["The committee recommendation is not yet recorded; it is Drew's [T1].",
                      "The rule's output is WATCH/DEFER [T1]; these are inputs to Drew's decision."])

    def test_10_14_offline_answers_only_exact_presets(self):
        for q in ("If NVDA's price were $80, would it meet the hurdle?", "If NVDA traded at $80, would it meet the hurdle?",
                  "How does Damodaran's market-wide ERP compare with the reserve's break-even ERP?",
                  "Does NVDA meet the hurdle if the ERP were 6%?", "Would NVDA meet the hurdle if the shared ERP were 3%?",
                  "What is the latest Damodaran market-wide ERP?", "Should the shared ERP be 7%?"):
            with self.subTest(q=q):
                res = agent.offline_answer(q, "live model unavailable")
                self.assertIsNone(res["answer"])
                self.assertFalse(res["accepted"])
                self.assertIn("only the listed questions", res["stopped"])
        res = agent.offline_answer("  does nvda meet the reserve's hurdle at the analysis-date price ")
        self.assertTrue(res["accepted"])


class MalformedReplies(Base):
    """Finding 11: a malformed model reply never crashes ask(); it falls back to offline (a clear result)."""

    def test_malformed_bodies_fall_back(self):
        bad_bodies = [
            {"choices": [None]}, {"choices": ["x"]}, {"choices": {"0": {}}}, {"choices": []},
            {"choices": [{"message": {"content": "", "tool_calls": [None]}}]},
            {"choices": [{"message": {"content": "", "tool_calls": "get_baseline"}}]},
            {"choices": [{"message": {"content": "", "tool_calls": {"function": {}}}}]},
            {"choices": [{"message": {"content": "", "tool_calls": [{"id": "a", "function": "get_baseline"}]}}]},
            {"choices": [{"message": {"content": "", "tool_calls": [{"id": "a", "function": {"name": ["x"]}}]}}]},
            {"choices": [{"message": {"content": "", "tool_calls": [{"id": "a", "function": {"name": "get_baseline",
                                                                                            "arguments": 5}}]}}]},
            {"choices": [{"message": {"content": 42}}]},
            {"choices": [{"message": {"content": [{"type": "image"}]}}]},
        ]
        for body in bad_bodies:
            with self.subTest(body=body):
                res = self.ask("Does NVDA meet the reserve's hurdle at the analysis-date price?", FakePost(body))
                self.assertEqual(res["mode"], "offline")
                self.assertIn("live_error", res)
                res = self.ask("Some other question?", FakePost(body))
                self.assertIsNone(res["answer"])
                self.assertFalse(res["accepted"])

    def test_content_parts_are_joined(self):
        post = FakePost(tool_msg(("get_baseline", {})),
                        {"choices": [{"message": {"content": [{"type": "text", "text": "The rule's output is "},
                                                              {"type": "text", "text": "WATCH/DEFER [T1]."}]}}]})
        res = self.ask("Rule?", post)
        self.assertEqual(res["mode"], "live")
        self.assertTrue(res["accepted"], res["guard_errors"])


class Offline(Base):
    def test_presets_answered_without_a_key(self):
        for preset in agent.PRESETS:
            res = agent.ask(preset["question"], api_key=None, log_path=self.log)
            self.assertEqual(res["mode"], "offline")
            self.assertEqual(res["preset"], preset["id"])
            self.assertTrue(res["accepted"], (preset["id"], res["guard_errors"]))
            self.assertTrue(res["tool_calls"])

    def test_unmatched_question_is_not_answered(self):
        res = agent.ask("What is the weather?", api_key=None, log_path=self.log)
        self.assertIsNone(res["answer"])
        self.assertFalse(res["accepted"])

    def test_recommendation_preset_refuses(self):
        res = agent.ask("Should the committee buy NVDA?", api_key=None, log_path=self.log)
        self.assertIn("cannot make or recommend", res["answer"])
        self.assertTrue(res["accepted"])

    def test_only_a_verbatim_quote_of_the_recorded_recommendation_skips_the_number_check(self):
        quote = "Hold until the price reaches $115; stop below 4.85%."
        records = copy.deepcopy(rec("get_baseline"))         # the baseline is cached: change a copy only
        records[0]["result"]["committee"]["action"] = quote
        intro = "I cannot make or recommend a decision; the committee recommendation is Drew's. The system records it as: "
        ok, errors, _ = agent.guard(intro + quote + " [T1]", records)
        self.assertTrue(ok, errors)
        ok, errors, _ = agent.guard(intro + quote.replace("$115", "$116") + " [T1]", records)
        self.assertFalse(ok)
        self.assertTrue(any("116" in e for e in errors), errors)


class Log(Base):
    def test_log_never_contains_the_key(self):
        post = FakePost(tool_msg(("get_baseline", {})), final_msg(f"The rule's output is WATCH/DEFER [T1]. {FAKE_KEY}"))
        old = os.environ.get("GENAI_STUDIO_API_KEY")
        os.environ["GENAI_STUDIO_API_KEY"] = FAKE_KEY
        try:
            self.ask(f"My key is {FAKE_KEY}; what is the rule's output?", post)
            agent.ask("Should the committee buy NVDA?", api_key=FAKE_KEY, post=FakePost(FakeResponse(500, {})),
                      sleep=no_sleep, log_path=self.log)
        finally:
            if old is None:
                os.environ.pop("GENAI_STUDIO_API_KEY", None)
            else:
                os.environ["GENAI_STUDIO_API_KEY"] = old
        text = self.log.read_text(encoding="utf-8")
        self.assertEqual(len(text.splitlines()), 2)
        self.assertNotIn(FAKE_KEY, text)
        self.assertNotIn("SECRET-REASONING", text)
        line = json.loads(text.splitlines()[0])
        for field in ("timestamp", "mode", "question", "tool_calls", "answer", "guard", "model"):
            self.assertIn(field, line)

    def test_tools_do_not_touch_the_frozen_output(self):
        frozen = ROOT / "output" / "integrated_visible_output.json"
        before = hashlib.sha256(frozen.read_bytes()).hexdigest() if frozen.exists() else None
        for name, args in [("get_baseline", {}), ("run_scenario", {"erp_pct": 6, "price": 150}), ("implied_erp", {"price": 150}),
                           ("reserve_at_erp", {"erp_pct": 4.5}), ("hurdle_status", {"price": 80}), ("market_since", {}),
                           ("market_erp_anchor", {}), ("reverse_stress", {}), ("explain_term", {"term": "hurdle"})]:
            out = agent.execute_tool(name, args)
            self.assertNotIn("error", out, (name, out))
            self.assertIn("source", out)
        after = hashlib.sha256(frozen.read_bytes()).hexdigest() if frozen.exists() else None
        self.assertEqual(before, after)


class Page(unittest.TestCase):
    def test_page_runs_offline_and_answers_a_preset(self):
        from streamlit.testing.v1 import AppTest
        old_key, old_log, old_cwd = agent.api_key, agent.LOG_PATH, os.getcwd()
        tmp = tempfile.TemporaryDirectory()
        agent.api_key = lambda: None
        agent.LOG_PATH = pathlib.Path(tmp.name) / "log.jsonl"
        os.chdir(ROOT)
        try:
            at = AppTest.from_file("agent_page.py", default_timeout=60).run()
            self.assertFalse(at.exception, [e.value for e in at.exception])
            page = " ".join(h.proto.body for h in at.html)
            self.assertIn("Offline mode", page)
            self.assertIn("Education, not investment advice.", page)
            at.pills[0].set_value(agent.PRESETS[0]["question"]).run()
            self.assertFalse(at.exception, [e.value for e in at.exception])
            page = " ".join(h.proto.body for h in at.html)
            self.assertIn("Checked", page)
            self.assertTrue(any("does not meet the hurdle" in m.value or "meets the hurdle" in m.value for m in at.markdown))
        finally:
            agent.api_key, agent.LOG_PATH = old_key, old_log
            os.chdir(old_cwd)
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()
