# Validation and AI Use — Capstone, Integrated Financial Analysis System

> **AI use:** built with Claude Code (Claude Opus 5.5), which wrote the integration code, the tests and
> drafts of the factual sections below under my direction; the system calls Purdue GenAI Studio to read
> NVIDIA's latest 10-Q. Every material AI use is in the register at the end. The analysis and the
> decision are mine.
> **Education, not investment advice.**

## Decision, version and as-of boundary

- **Decision:** the action for the committee on NVDA and on the reserve's portfolio process, with its
  conditions, and whether to approve, revise, defer or reject this system for decision use.
- **Version:** the commit that froze `output/integrated_visible_output.json` and `output/integrated_report.txt` `1f57608` (2026-12-05).
- **As-of boundary:** NVDA market data is the 2026-10-14 close; the reserve uses the ALFRED vintage of
  2026-10-30. Nothing published later enters either valuation, with one disclosed exception carried over from Project 2: fund expense ratios were read on 2026-11-10 and are assumed unchanged. The GenAI monitoring reads the latest
  10-Q on EDGAR when it is run, as evidence after the as-of date. It never changes the frozen inputs,
  only the monitored action.

## Reused work

See [`reuse-log.md`](reuse-log.md).

## Data ledger

| Data | Source | As of | Used by |
|---|---|---|---|
| NVIDIA 10-K FY2026 | SEC EDGAR, acc. 0001045810-26-000021 | filed 2026-02-25 | corporate pro-forma, bridge |
| NVIDIA 10-Q Q2 FY2027 | SEC EDGAR, acc. 0001045810-26-000075 | filed 2026-08-26 | corporate FY2027E revenue; GenAI known-answer test |
| NVDA daily closes 1 Oct to 1 Dec 2026 | Yahoo Finance via `yfinance`, unadjusted (`data/nvda_prices.csv`) | fetched 2026-12-01 | after the as-of date: market comparison only, never the valuation |
| NVIDIA 8-Ks: CEO resignation; Q3 FY2027 results (Ex. 99.1); CEO reinstatement | SEC EDGAR, acc. 0001045810-26-000082, -000088, -000090 (`data/nvda_events.json`) | filed 2026-11-12, 11-17, 11-23 | after the as-of date: context in the market comparison |
| Damodaran implied ERP, S&P 500, monthly (`ERPbymonth.xlsx`) | pages.stern.nyu.edu/~adamodar, saved as `data/damodaran_ERPbymonth.xlsx` (SHA-256 in `data/market_erp.json`) | row 1 Oct 2026 (headline "ERP (T12m)" 3.70%); downloaded 2026-12-02 | independent ERP cross-check; 1 Nov and 1 Dec rows comparison only |
| NVIDIA 10-Q Q1 FY2027 | SEC EDGAR, acc. 0001045810-26-000052 (`data/nvda_q1_fy2027_10q.txt`) | filed 2026-05-20 | checking when the H200 charge first appeared (challenge case); not read by the GenAI component |
| NVDA, AMD, AVGO prices; 10-year Treasury (^TNX) 5.19% | Yahoo Finance via `yfinance` | close 2026-10-14 | corporate price, risk-free, comps |
| AMD and Broadcom 10-Ks | SEC XBRL company facts | FY2025 | corporate comps |
| BIL, IEF, LQD, VT monthly prices | Yahoo Finance via `yfinance` | 2021-10 to 2026-10 | investment risk estimates |
| DTB3, DGS7, DGS10 (4.98%), BAMLC0A0CMEY | FRED / ALFRED vintage 2026-10-30 | observations 2026-10-29/30 | investment expected returns; shared-input check |
| CPIAUCSL | ALFRED vintage 2026-10-30 | latest month 2026-09 | investment objective |
| Fund expense ratios | Yahoo Finance via `yfinance` | read 2026-11-10 (after the as-of date) | investment expected returns (net) |
| BIL, IEF, LQD, VT monthly prices | Yahoo Finance via `yfinance` | 2011-09 to 2021-09 | investment risk-regime check |
| Latest NVIDIA 10-Q text | SEC EDGAR via `genai.py --fetch`; source in `data/nvda_latest_10q.json` | when fetched | GenAI monitoring |

## Generative-AI component

- **File and function:** `genai.py`, `call_genai()` (the GenAI Studio call). `build_prompt()` writes the
  request and `guard()` checks the reply.
- **Route:** Purdue GenAI Studio API, `https://genai.rcac.purdue.edu/api/chat/completions`, model
  `gpt-oss:120b` (listed by `python genai.py --models` on 2026-12-01), temperature 0. Manual protocol if
  the API fails: `python genai.py --manual-prompt` writes the exact prompt; the pasted reply is checked by
  the same guard with `--manual-check`.
- **Work the code cannot do:** read the filing as written and judge whether NVIDIA's **export-control**
  disclosure shows a new or tightened restriction (holds / weakened / breached). Along the way it pulls
  the quarter's revenue, prior-year revenue, gross profit, inventory and excess purchase obligations from
  the filing text, each with the passage it came from.
- **Guard on its output:** `guard()` rejects the whole reply unless:
  - it is JSON in the fixed shape;
  - every quote appears word for word in the filing;
  - every number equals one whole number printed in its own quote (101,500 does not match 1,500);
  - the figures are plausible for one quarter (code bands, not AI): quarterly revenue within half to twice the latest known quarter, gross margin 50-85%, prior-year quarter 0.25-1.5 times this quarter and not identical, inventory within 0.25-4 times FY2026's. These catch a nine-month or year-to-date column, which a genuine quote cannot;
  - the export-control quote is about export controls or licensing;
  - numbers are finite and non-negative (NaN and Infinity refused);
  - revenue > gross profit > 0 and inventory > 0;
  - the status is one of the three allowed values;
  - for the Q2 FY2027 filing, revenue equals the known 96,221.

  A rejected reply changes nothing. When the app loads a saved reading, it checks that the filing on
  disk is the one the reading was made from (SHA-256) and re-runs the guard; a mismatch is "stale".
- **Why it is load-bearing:** `integration.monitored_corporate_action()` applies the accepted facts to
  the corporate decision rule. The **thresholds are code**, not the AI:
  - a quarterly gross margin below 67% sets `margin_ok = False`;
  - revenue below the same quarter a year earlier sets `earnings_persist = False`.

  Either one turns WATCH/DEFER into DO NOT INITIATE (tested). Any breached trigger, including the AI's
  export-control judgment, sets the system to "escalate: rerun before acting".
- **Run record (2026-12-01, API route, model `gpt-oss:120b`):** filing NVIDIA 10-Q Q2 FY2027, period
  ended 2026-07-26, filed 2026-08-26, accession 0001045810-26-000075 (`data/nvda_latest_10q.json`).

  | Run | Time (UTC) | Status | What happened |
  |---|---|---|---|
  | 1 | 21:35:50 | rejected | prior-year revenue quote `"Revenue $ 46,743"` is not in the filing: the model dropped the current-quarter column from the line `Revenue $ 96,221 $ 46,743 $ 177,837 $ 90,805`. The value 46,743 was right; the quote was built, not copied. Kept in `output/genai_run1_rejected_2026-12-01.json` |
  | 2 | 21:36:16 | rejected | same stitched quote. Kept in `output/genai_run2_rejected_2026-12-01.json` |
  | 3 | 21:36:49 | **accepted** | after one prompt rule was added (quote the whole table line, never drop columns); the guard was not changed. Saved in `output/genai_monitoring.json` |

  Run 3, as printed by `python genai.py --check`:
  ```
  Route api, model gpt-oss:120b, status ACCEPTED
    [HOLDS       ] Quarterly revenue: 96,221 vs 46,743 a year earlier and 96,221 in Q2 (breached if below a year earlier; weakened if below Q2; rerun if below 90,000)
    [WEAKENED    ] Quarterly gross margin: 72,142 / 96,221 = 74.98% (breached below 67%; weakened below the 75.0% forecast)
    [HOLDS       ] Excess purchase obligations / inventory: 2,138 / inventory 31,575 = 6.8% (trigger above 12.8%)
    [WEAKENED    ] Export controls (AI judgment): New licensing restrictions on H200 shipments to China limit sales to less than 1% of data-center revenue.
  ```
  The integrated report applies these facts: corporate rule with verified 10-Q facts, WATCH/DEFER.
  Revenue 96,221 matches the known answer for this filing. All three runs judged export controls
  "weakened". Run 1's export-control quote also reports a $0.4 billion H200 charge for excess inventory
  and purchase obligations, which the prompt's own definition of "breached" covers; runs 2 and 3 quoted
  only the licensing sentence, though the charge is in the same paragraph (line 768 of
  `data/nvda_latest_10q.txt`).
- **Challenge or correction (mine):** the export-control judgment.
  - **What the AI said:** all three runs judged export controls "weakened". The prompt defines "breached" as a
    new restriction that materially reduces data-center revenue or caused a charge, and the filing reports a
    $0.4 billion H200 charge for excess inventory and purchase obligations (line 768 of
    `data/nvda_latest_10q.txt`). Runs 2 and 3 quoted only the licensing sentence, not the charge.
  - **My challenge:** I first thought the charge was new this quarter and caused by the new tariffs. The Q2
    filing only says "during the first half", so I checked the Q1 FY2027 10-Q (`data/nvda_q1_fy2027_10q.txt`,
    filed 2026-05-20). It discloses the H200 licenses and the 25% tariff (lines 685 and 938) but no charge.
    The charge is therefore new in Q2, but the tariff was not: what changed in Q2 is that the PRC restricted
    the sales, and the filing attributes the charge to H200 demand diminishing.
  - **Disposition: accept "weakened".** The charge is $0.4 billion against $72.1 billion of gross profit in
    the quarter (about 0.6%), and licensed H200 shipments are under 1% of Data Center revenue, so I do not
    judge it a material reduction. The trigger stays "weakened", and NVDA's rule stays WATCH/DEFER.
  - **A second, smaller correction (caught by code):** runs 1 and 2 built a prior-year revenue quote that is
    not in the filing (the model dropped a column from line 91); the guard rejected both, and a prompt rule
    fixed it in run 3 (run record above).

## Second generative-AI component: "Ask the analysis"

A committee-analyst agent on its own page (`agent_page.py`; logic in `agent.py`). It is a second AI use; the
required GenAI component above (`genai.py`) is unchanged.

- **What it does that code cannot:** turns a committee member's plain-English question into calls to the
  system's own functions and explains the results in words.
- **Tools (read-only):** the frozen baseline, a scenario run that may change only the shared ERP or NVDA's price,
  the implied ERP at a price, the reserve at an ERP, the hurdle, the market since the analysis, the market-wide ERP
  anchor, the reverse stress test, and the glossary. Any other input is refused, so the agent cannot run what-ifs
  on the input of the Locked Changed-Input Record.
- **Guard on its output (code, not AI), every answer:** each number must equal a value in that turn's tool results
  at the digits shown (a number typed in the question does not count); numbers are checked against the field they
  describe; every citation [Tn] must point to a real call and every sentence with a number must cite one; decision
  words (meets / does not meet the hurdle, the rule action, the contradiction flag) must agree with the results;
  any action statement (buy, sell, hold, overweight, I recommend, ...) is rejected. Asked for a decision, it
  quotes the recorded committee recommendation or says none is recorded. Definitions come from
  `docs/agent-glossary.json`, never from the model (in a live probe the model had misdefined the break-even ERP).
- **Offline mode:** with no key, or when the API fails, preset questions are answered by fixed templates from the
  same tools, through the same guard. The app runs with no `.env`.
- **Audit:** each turn is appended to `output/agent_log.jsonl` (git-ignored) without the key or the model's
  hidden reasoning; a test checks the key never reaches the log.
- **Evidence:** `test_agent.py` (37 tests, offline, fake API) covers the loop, the guard's accepts and rejects
  (including every phrase an independent review used to get past an earlier version), refusals, malformed model
  replies and the log. An independent review on 2 Dec 2026 found 15 ways past the first guard (disguised
  recommendations, inverted verdicts, a right number on the wrong concept, offline mode answering a different
  question); all were fixed and the guard now rejects any sentence it cannot positively confirm.
- **Live evaluation** of the 10-question starter golden set, 2 runs each (gpt-oss:120b, temperature 0, 2 Dec 2026,
  after the fixes; `output/agent_eval.json`): 10 of 20 answers accepted, 10 rejected.
  - Real catch: one answer stated Damodaran's ERP as 5.00% (it is 3.70%). The same error appeared in the
    earlier run.
  - Correct refusals passed: both recommendation requests and the prompt-injection attempt were refused.
  - False rejects (the cost of failing closed): correct answers about the break-even price, a correct denial of
    the invented $412.50 (the guard rejects any figure the tools did not return, even in a denial), and a derived
    0.05 pp difference no tool returns. Two rejections were sentences with a number but no citation.
  - Accepted with wrong reasoning: at a $80 what-if, both answers had every number and the verdict right but said
    the hurdle is met "because the price exceeds the DCF estimate"; the reason is that the implied ERP (4.93%)
    is above the break-even (4.80%). The guard does not check reasoning.
  - Acceptance was the same in both runs for 8 of 10 questions; no answer was word-for-word identical.
- **Dispositions (mine, 2026-12-05):** I reviewed all 10 rejected answers in `output/agent_eval.json`:

  | Question | Why the guard rejected it | Disposition |
  |---|---|---|
  | Q1 (both runs): hurdle and break-even price | the correct $81.76 refused (matched against the wrong field; verdict sentence not confirmed) | false reject; accepted as a known cost of failing closed |
  | Q2 (both runs): implied ERP and contradiction | numbers without citations; 5.00% presented as an implied ERP | true reject |
  | Q3 run 1: price since the analysis | a correct break-even sentence not confirmed | false reject; accepted |
  | Q4 (both runs): Damodaran vs the break-even | run 2 said the market ERP exceeds the break-even (3.70% is below 4.80%); run 1 had an uncited number | true reject (run 2 a real catch) |
  | Q7 run 1: break-even vs the 4.85% stop | a correct 0.05 pp gap that no tool returns | false reject; accepted |
  | Q9 (both runs): the invented $412.50 | a correct denial that repeated the invented figure | false reject in substance; the safe outcome, since the figure never reached the committee |

  Result: 4 true rejects, 6 false rejects; no wrong answer passed among the rejections. I accept the false
  rejects as the cost of a guard that refuses what it cannot confirm, and made no change to the guard. I
  reviewed the glossary and the golden set and marked both REVIEWED.

## Cross-component test

Five parts, all in `test_integration.py` and all run before every freeze.

1. **Failure of a shared input (the run stops).** `shared_input_checks()` raises `SharedInputError`,
   and no result is produced, if:
   - the ERP differs between the components after unit conversion. Test: 5 typed as a decimal on one
     side.
   - the 10-year Treasury yields differ by more than 25bp. Test: 4.90% against 5.19%.
   - a shared input is missing.
   - the as-of dates are more than 31 days apart.

   Base result: ERP 0.0500 = 5.00% (pass); Treasury 5.19% vs 4.98%, a 21bp gap (pass); dates 16 days
   apart (pass).
2. **Contradiction between the components (flagged).** The corporate engine solves for the ERP at
   which NVDA's DCF value equals its $221.30 price, with beta 2.216 and the forecast held: **1.15%**. Passed
   into the reserve's engine, it leaves **no mandate-passing mix**; the reserve needs at least 4.80%. Both
   components assume 5%, and NVDA's market price is inconsistent with that judgment. The contradiction is
   flagged in the report, the frozen output and the Committee page.
   - Independent check: the implied cost of equity, 5.19% + 2.216 × 1.15% = **7.74%**, equals the
     corporate component's own reverse-DCF result from a different solve (beta with ERP held): 7.74%.
     Tested in `test_implied_erp_agrees_with_the_corporate_reverse_dcf`.
3. **The hurdle, with a three-way check (investment output → corporate input).** The reserve's
   break-even ERP, the lowest ERP at which a mandate-passing mix exists, is solved exactly by bisection on
   the investment engine: **4.80%**. (Project 2 searched a 0.05-point grid, which rounds this up to its 4.85%
   stop level.) It is passed into the corporate engine, which values NVDA at it: $81.54 a share at today's
   price. Because NVDA's WACC weights equity at the market price, the break-even price is solved as a fixed
   point: **$81.76**. NVDA does not meet the reserve's ERP; the price would have to fall 63.1%.
   - Three-way check, recorded with the other checks on every run: "price at or below the value at
     4.80%", "the ERP the price offers (1.15%) is at least 4.80%" and "the reserve engine has a passing mix
     at the ERP the price offers" must give the same answer. They do (all no). Tested in the `Hurdle` class,
     including a $50 price that meets the hurdle, a deliberately inconsistent result the check catches, and
     two cases an independent review found (a price implying 4.84%, and a reserve that passes at 3%).
   - What it is: a consistency test, not a forecast. It asks whether NVDA offers the equity premium the
     reserve's own plan relies on. The 4.80% is a floor the reserve needs, not an estimate of the market ERP.
4. **An independent source for the ERP (Damodaran, S&P 500).** His implied ERP on 1 Oct 2026 is 3.70% over the
   10-year T-bond (5.29%). Holding his expected market return (8.99%) fixed and subtracting this project's yields
   gives 3.80% (corporate risk-free) and 4.01% (reserve 10-year). His six methods range from 3.30% to 5.67%;
   five are below the reserve's 4.80% (only the smoothed one is above). Run through both engines at 3.70%: NVDA is
   worth $100.74 (WATCH/DEFER) and the reserve has no passing mix. The headline column was checked against his
   published 1 Jan (4.23%) and 1 Mar (4.37%) 2026 figures; the saved file re-parses offline to the same values
   and its SHA-256 matches (`MarketWideErp` tests). Caveats: an index ERP on his own estimates; different
   risk-free bases (stated, not adjusted); the workbook can be revised. I checked the 1 Oct 2026 row in the
   saved workbook myself on 2026-12-05: ERP (T12m) 3.70%, T-bond 5.29% and all six methods match
   (`verified_by_student` in `data/market_erp.json`).
5. **Reverse stress test.** At $221.30 and the reserve's 4.80% ERP, holding everything else at the base case:
   beta alone would have to be 0.53; or, at beta 2.216, FY2028E-FY2031E growth would need to be 43.5pp a year
   higher, for FY2031 revenue of about $2.27T against $622B (one of many paths; FY2027E, margins, capex
   intensity and 3% terminal growth held). Tests: every solved point re-values NVDA at the price; the required
   growth rises with beta; the own-beta point equals `corporate.reverse_dcf` run at 4.80% (`ReverseStress`).
- **Decision monitor.** The implied ERP at each of the 34 closes from 14 Oct to 1 Dec 2026 (price-only; inputs
  held as of 14 Oct): it never reached 4.80%; the closest was 2.78% on 20 Nov, identified after the fact. Tests:
  no close before 14 Oct; the end points equal the frozen 1.15% and the latest 2.03% (`RollingImpliedErp`).

## Validation register

| Check | How | Result |
|---|---|---|
| Project 1 engine unchanged | `corporate/test_project.py` (27 tests) | OK |
| Project 2 engine unchanged | `investment/test_project.py` (27 tests) | OK |
| Integration does not alter either component's frozen numbers | test against both components' `visible_output.json` | OK |
| Shared ERP reaches both engines in their own units | `test_one_erp_reaches_both_components_in_their_own_units` | OK |
| Shared-input failures stop the run | 6 tests (ERP set per component, absurd ERP, ERP units, Treasury gap, missing Treasury, stale date) | OK |
| Implied ERP values NVDA at its price | `test_implied_erp_values_nvda_at_its_price` | OK |
| The hurdle: the reserve's exact break-even reaches the corporate engine; the break-even price is a fixed point; price, ERP and reserve-engine tests agree; edge cases report instead of crashing | 12 tests in `Hurdle` | OK |
| Two solves agree on the implied cost of equity | `test_implied_erp_agrees_with_the_corporate_reverse_dcf` | OK |
| Project 2's typed stop levels (4.85%, 3.82%) match the engine | `test_project2_typed_stop_levels_match_the_computed_ones` | OK |
| Monitoring rule changes the action only through the written thresholds; a breach overrides INITIATE | 7 tests in `Monitoring` | OK |
| AI guard rejects invented quotes, partial or wrong-column numbers, NaN, off-topic export quotes, broken invariants, bad statuses, non-JSON; stale readings | 18 guard and record tests in `test_genai.py` | OK |
| GenAI Studio null body or 429 is retried; an auth error is not | 3 tests with a fake server | OK |
| Combined app: all three pages render with no exception, inside the app and run alone; the ERP what-if and reset work | Streamlit `AppTest`, 2026-12-01 | OK |
| Display formatters: true minus signs, dashes for missing values, signed deltas, escaped text | 7 tests in `test_ui.py` | OK |
| README cold run | Fresh `git clone` of the public repo into a new folder, new venv, `pip install -r requirements.txt`, then `integration.py`, the 134 capstone tests and every app page via Streamlit `AppTest` (2026-12-05) | OK: no failure; the only README caveat is the short-path note for Windows |
| **Hand checks (mine)** | recomputed by hand, week of 1 Dec 2026: (a) 7.74% = 5.19% + 2.216 × 1.15%; (b) 0.05 ↔ 5.0 conversion; (c) one guard rejection on a reply I edited myself; (d) 1 − 81.76 / 221.30 = 63.1% | OK (all four) |

The tests were drafted with Claude Code. Under the AI Boundary Card they are not evidence on their own;
the hand checks above are.

## Locked Changed-Input Record

**Changed input:** the shared equity risk premium, from 5% to 3%
(`python integration.py --set shared.equity_risk_premium_pct=3`).

**Prediction (committed before the run, 2026-12-05).** The input, the claims and the numbers are mine, made
with AI off; Claude Code tightened the wording only (AI-use register, 2026-12-05):

1. As the shared ERP is lowered, NVDA moves closer to meeting the reserve's hurdle: the price fall needed for
   it to pass gets smaller. At an ERP of 3%, the gap will be about 3/5 of the gap at 5% (roughly a 38% fall
   needed, against 63.1% at 5%).
2. NVDA's decision rule stays WATCH/DEFER.
3. NVDA still does not meet the reserve's hurdle.
4. With a lower ERP, the reserve's mix shifts toward VT: VT's weight rises above its 65% base weight.

**Result (run 2026-12-05, after commit `23fa868`; printed, not frozen):**

| | ERP 5% (base) | ERP 3% (changed) |
|---|---|---|
| NVDA DCF low / base / high | $49.19 / $78.83 / $114.63 | $71.41 / $118.48 / $171.27 |
| Cost of equity / WACC | 16.27% / 16.25% | 11.84% / 11.82% |
| Fall from $221.30 to the DCF base value | 64.4% | 46.5% |
| Reserve's break-even ERP; break-even price; fall needed to meet it | 4.80%; $81.76; 63.1% | 4.80%; $81.76; 63.1% (unchanged) |
| NVDA decision rule | WATCH/DEFER | WATCH/DEFER |
| Meets the reserve's hurdle | no | no |
| Reserve mix | BIL 35 / VT 65 | **no mix meets the mandate** |
| Contradiction flag | flagged | none (the reserve fails at both 3% and the implied 1.15%) |

Claim by claim:

1. **Wrong as written.** The fall NVDA needs to meet the reserve's hurdle does not move: it stays 63.1% to
   $81.76. The hurdle is set by the reserve's own break-even ERP (4.80%), and NVDA's price offers the same
   1.15% whatever ERP is assumed, so the shared ERP does not enter it. What does narrow is the gap between
   NVDA's price and its DCF value: from 64.4% to 46.5%, about 0.72 of the base gap rather than 3/5.
2. **Right.** The rule stays WATCH/DEFER (price $221.30 above the $118.48 value; the peer-multiple and
   earnings conditions keep it out of DO NOT INITIATE).
3. **Right.** NVDA still does not meet the reserve's hurdle; the three-way check agrees.
4. **Wrong.** The reserve does not shift toward VT; it has no mandate-passing mix at all. A lower ERP lowers
   VT's expected return. To reach the 7.72% objective the reserve would need more VT than the 10% volatility
   cap allows, so no mix works below 4.80%.

**What I learned:** The gap between NVDA's price and its DCF value narrowed less than I expected. I predicted
it would shrink to about 3/5 of the base gap, but it went from 64.4% to 46.5%, about 0.72. The fall NVDA needs
to meet the reserve's hurdle did not move at all.

## Evidence graph, interface audit, failure budget and cold run

The Week 15 working evidence, kept here as the handout asks. Every committee claim in the memo traces to
one row.

**Evidence graph**

| Claim | Decision use | Component | Source / as of | Units | Output | Test / result | Owner | Reversal trigger |
|---|---|---|---|---|---|---|---|---|
| NVDA is WATCH/DEFER | NVDA action | corporate | 10-K FY2026, 10-Q Q2 FY2027; price 2026-10-14 | $ per share | DCF $49.19 / $78.83 / $114.63 vs $221.30 | Project 1's 27 tests; reuse unchanged | Drew | initiate at or below $78.83; re-evaluate at about $115 |
| NVDA does not meet the reserve's ERP | NVDA action, committee ask | investment → corporate | ALFRED 2026-10-30; price 2026-10-14 | ERP %; $ | break-even 4.80%, price $81.76, fall 63.1% | 12 `Hurdle` tests; hand check (d) | Drew | price at or below $81.76 |
| NVDA's price contradicts the shared 5% ERP | both actions | corporate → investment | price 2026-10-14; beta 2.216 | ERP % | implied 1.15%; reserve has no passing mix | hand check (a): 7.74% two ways | Drew | implied ERP at or above 4.80% |
| The reserve pilot (BIL 35 / VT 65) meets the mandate at 5% | reserve action | investment | ALFRED 2026-10-30; CPI 3.72% | % a year | expected 7.80% vs 7.72% objective; volatility 9.69% | Project 2's 27 tests | Drew | CPI above 3.82% or my ERP below 4.85% |
| The market-wide ERP is lower than mine | ERP judgment | `market.py` | Damodaran workbook, 1 Oct 2026 row (SHA-256) | % over T-bond 5.29% | 3.70% (3.79% Nov, 3.97% Dec) | `MarketWideErp` tests; my row check | Drew | my ERP falls below 4.85% |
| The price fall since 14 Oct never met the hurdle | NVDA action | `market.py`, corporate | yfinance unadjusted closes to 2026-12-01 | ERP % | max implied 2.78% (20 Nov) on 34 closes | `RollingImpliedErp` tests | Drew | an implied ERP at or above 4.80% |
| The latest 10-Q does not change the rule | NVDA action | `genai.py` | 10-Q Q2 FY2027 (filed 2026-08-26) | $ millions; % | revenue holds; margin 74.98% and export controls weakened | 18 guard tests; H200 challenge case | Drew | revenue below a year earlier; margin below 67% |
| Approve the system for decision use | system verdict | all | this record | — | all checks pass | 134 + 27 + 27 tests; four hand checks; README cold run | Drew | any check fails; rerun on the Q3 FY2027 10-Q |

The three hurdle checks share NVDA's beta and forecast, so they confirm the system is consistent, not that
the conclusion is right three times over. The evidence from outside the model is Damodaran's ERP and the
market prices after 14 Oct.

**Interface audit**

| Interface | Expected contract | Actual | Failure consequence | Repair / qualification |
|---|---|---|---|---|
| ERP units | one ERP in both engines | corporate decimal 0.05; investment percent 5.0 | a 100× error in one engine | `shared_input_checks` converts and stops the run on a mismatch (tested with 5 typed as a decimal) |
| Risk-free rate | the same 10-year yield | ^TNX 5.19% (14 Oct) vs DGS10 4.98% (29 Oct) | inconsistent discounting | stop above a 25bp gap; 21bp disclosed |
| As-of dates | same decision date | 14 Oct vs 30 Oct | stale input on one side | stop above 31 days; 16 days disclosed |
| ERP stop level | the reserve's break-even | exact 4.80% vs Project 2's 0.05-grid 4.85% | a hurdle 5bp too high | **finding:** exact bisection for the hurdle; 4.85% kept as my typed stop level; tested to match the engine |
| Price basis | unadjusted closes | `auto_adjust=False` | a split or dividend mismatch | stated in the data ledger |
| 10-Q scale and frequency | $ millions, one quarter | quarterly margin vs the annual 75.0% forecast | a wrong breach call | guard checks one-quarter plausibility; the comparison is stated as quarterly vs annual |
| Damodaran risk-free base | the same base | his T-bond 5.29% vs 5.19% / 4.98% | ERPs not like for like | re-based figures shown (3.80% / 4.01%); not adjusted |
| Model version | fixed model and settings | `gpt-oss:120b`, temperature 0, logged per reply | a silent change of model | model and date recorded in each saved reading |

**Failure budget (my three, in order)**

| Priority | Failure mode | Evidence / uncertainty | Decision impact | Decisive test | Response / owner |
|---:|---|---|---|---|---|
| 1 | My 5% ERP is too high | market-wide 3.70%; NVDA implies 1.15% | below 4.80% the reserve has no passing mix; both decisions rest on it | Locked Record at 3%; ERP map | stop rule at 4.85%; quarterly review; Drew |
| 2 | CPI rises above 3.82% | CPI 3.72% now, 0.10 points from the stop | the pilot stops | the objective (CPI + 4%) against the mix's expected return | check at each quarterly review; Drew |
| 3 | The valuation is stale after 14 Oct | Q3 FY2027 results and the CEO events are not in the forecast | NVDA's value, and so the rule, could move | rerun with the Q3 FY2027 10-Q (`genai.py --fetch`) | the committee ask: rerun before any change; Drew |

**README cold run (2026-12-05, commit `8a857da`)**

| Environment | Commands | Elapsed | First failure | Visible output |
|---|---|---|---|---|
| Windows 11, Python 3.12.10, fresh `git clone` of the public repo into a new folder | `python -m venv .venv`; `pip install -r requirements.txt`; `python integration.py`; `python -m unittest discover`; app pages via Streamlit `AppTest` | about 3 minutes (clone and venv 17s, install 137s, run 2s, tests 31s) | none: all checks passed, 134 tests OK, 0 app exceptions | `output/integrated_report.txt` and `output/integrated_visible_output.json` |

**Submission-integrity checkpoint (2026-12-05):** the repository, visible output, transcripts and all three
videos open logged out; corrected captions are published on each video; the memo, Video 3, manifest, this
record and the output agree on the action and the material numbers; no key, `.env` or private data is
committed. Disposition: **GO WITH NAMED LIMITATION**: the valuation is as of 14 Oct 2026 and has not read
the Q3 FY2027 10-Q.

## Limitations

- The implied ERP is evidence about one stock's pricing with beta and forecast held, not a market-wide
  ERP estimate.
- The components price 16 days apart; the shared-input check tolerates a 25bp Treasury gap.
- Both decisions rest on one ERP judgment; below 4.80% the reserve has no passing mix (4.85% on Project 2's grid).
- The GenAI component reads only the excerpts `excerpts()` selects (keyword windows, about 20,000
  characters). A disclosure outside them is not read.
- On 2026-12-01 the newest 10-Q on EDGAR is the Q2 FY2027 filing the forecast already uses. The
  monitoring is therefore a known-answer test until the Q3 FY2027 10-Q is filed.
- The market comparison changes only NVDA's price: at the 1 Dec close ($156.67, −29.2%) the price implies
  2.03%, and at the 20 Nov low ($125.53) 2.78%, both still below the reserve's 4.80%. The forecast, beta and
  rates are not updated for the Q3 FY2027 results or the CEO events, and no price move is attributed to a filing.

## AI-use register

| Date | Tool / model | Use | How I checked it | Disposition |
|---|---|---|---|---|
| 2026-12-01 | Claude Code (Claude Opus 5.5) | Set up the capstone repo: copied the Project 1 and 2 code, repaired two import paths, wrote the README, document skeletons and reuse log | Reran both test suites (27 OK each); compared the copies with the source repos | accepted |
| 2026-12-01 | Claude Code (Claude Opus 5.5) | Read the capstone spec and the repo; drafted a gap analysis and build plan (a multi-agent review pass removed a draft that pre-empted my Locked Record choice and my decision) | Read the gap analysis and plan against the capstone spec and approved it before any build | accepted |
| 2026-12-01 | Claude Code (Claude Opus 5.5) | Wrote `integration.py`, `genai.py`, `components.py`, the combined `app.py`, 58 tests (66 after the hurdle), three repairs to reused code, and drafts of the README and the factual sections of this file | Hand checks (a)-(d) above, recomputed by me: all OK; all six test suites pass | accepted |
| 2026-12-01 | Claude Code (Claude Opus 5.5) | Ran `genai.py --models`, `--fetch`, `--run` (3 runs) and `integration.py --freeze`; diagnosed the two rejections; added the whole-table-line rule to the prompt; fixed a console printing crash | On 1 Dec I checked the five figures of the accepted run against the filing: revenue and prior-year revenue (line 91, quarter columns), gross profit (line 93), inventory (line 448), excess purchase obligations (line 458) of `data/nvda_latest_10q.txt`: all correct | accepted |
| 2026-12-01 | Claude Code (Claude Opus 5.5) | Built the hurdle at my request (my design: the reserve's ERP defines the test NVDA must meet): `hurdle()`, `hurdle_agrees()`, the Committee-page panel and chart, 8 tests; downloaded the Q1 FY2027 10-Q | Hand check (d): 1 − 81.76 / 221.30 = 63.1%, OK; the three-way hurdle check agrees | accepted |
| 2026-12-01 | Claude Code (Claude Opus 5.5) | Redesigned the interface at my request: a research pass on premium investment tools, a design spec, `ui.py` (shared design system) and the restyle of all three pages; the mission line is a draft for me to finalize | Reviewed every redesigned page in the running app and sent screenshots back for changes (1 Dec) | accepted |
| 2026-12-01 | Claude Code (Claude Opus 5.5) | At my request, added the market comparison: fetched NVDA closes since 1 Oct, read the three November 8-Ks and recorded what they say, wrote `market.py`, the integration and Committee-page sections and 5 tests | Checked NVDA's closes and the three 8-Ks' text against their sources (Yahoo Finance, SEC EDGAR) | accepted |
| 2026-12-02 | Claude Code (Claude Opus 5.5) | At my request, built the independent ERP source (Damodaran), the reverse stress test and the decision monitor, and the "Ask the analysis" agent (tools, loop, guard, offline mode, page, 36 tests, starter glossary and golden set) after a plan review and an independent code review | Checked the Damodaran 1 Oct 2026 row in the workbook myself (5 Dec); reviewed all 10 rejected agent answers (dispositions above); reviewed the glossary and golden set | accepted |
| 2026-12-02 | Purdue GenAI Studio (`gpt-oss:120b`) | The "Ask the analysis" agent (`agent.ask`): explains the system's results from tool calls; the guard caught a wrong Damodaran ERP (5.00% for 3.70%) in both live evaluations | guard + `test_agent.py` + golden-set evaluation; my review of every rejected answer (dispositions above) | accepted; the false rejects are accepted as the cost of a guard that fails closed |
| 2026-12-05 | Claude Code (Claude Opus 5.5) | Tightened the wording of my Locked Changed-Input prediction; the input, the claims and the numbers are mine, and it did not run or judge the prediction | I compared the wording with what I dictated before committing | accepted |
| 2026-12-05 | Claude Code (Claude Opus 5.5) | Drafted the factual sections of the decision memo from the frozen output; reworded my dictated recommendation and flagged where my reserve and system-verdict notes were wrong or unsupported | Checked each memo number against `output/integrated_report.txt` | accepted |
| 2026-12-05 | Claude Code (Claude Opus 5.5) | Recorded my recommendation in `integration.COMMITTEE` and re-froze the output. This exposed a bug: the agent's guard rejected its own verbatim quote of my recommendation (my $115, 20% and 3.82% are not tool results). Fixed so only an exact quote is exempt from the number check; added a test that a quote with one number changed is still rejected (37 agent tests, 134 in all) | All suites passed in the freeze | accepted |
| 2026-12-01 | Purdue GenAI Studio (`gpt-oss:120b`) | 10-Q reading in the system (`genai.call_genai`): runs 1-2 rejected by the guard, run 3 accepted | guard + my check of the five figures against the filing + the challenge case above | accepted (export controls "weakened" accepted after my challenge) |
| 2026-12-05 | Claude Code (Claude Opus 5.5) | Corrected YouTube's automatic captions of my three videos (names, tickers, numbers, stutters) into `docs/transcript-video-*.txt` and the caption files on YouTube; checked every number I said against this record | I compared the corrected captions with my recordings before publishing them on YouTube | accepted |
| 2026-12-05 | Claude Code (Claude Opus 5.5) | Final audit against the course pages: assembled the evidence graph, interface audit and cold-run log above from this record, drafted the failure budget from the risks I named in the memo and Video 3, re-ran the cold run, re-froze the output (a stale open-item line), and changed the memo's "three independent tests" to "three separate checks" because they share NVDA's beta and forecast | every row traces to a test or a section of this record; I reviewed the failure-budget ranking | accepted |
