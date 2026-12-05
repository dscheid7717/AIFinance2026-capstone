# Integrated Financial Analysis System — FIN 43900 Capstone

> **AI use:** built with Claude Code (Claude Opus 5.5), which wrote the integration code, the tests and
> drafts of the documentation under my direction. The system itself calls Purdue GenAI Studio to read
> NVIDIA's latest 10-Q (see `genai.py`). The analysis and the decision are mine.
> **Education, not investment advice.** This is coursework for FIN 43900, AI in Finance, Purdue, Fall 2026.

**Author:** Drew Scheiderer · **As of:** NVDA price 2026-10-14; reserve decision date 2026-10-30 ·
**Status:** final. System frozen; the committee recommendation is in
[`docs/decision-memo.md`](docs/decision-memo.md) and the Locked Changed-Input Record in
[`docs/validation-and-ai-use.md`](docs/validation-and-ai-use.md).
**Videos (Unlisted):** [1, how I built it with AI](https://youtu.be/tN1dkFqCSxE) ·
[2, technical overview](https://youtu.be/OoSnwsvELbE) · [3, committee presentation](https://youtu.be/8ZeHJOCm8Jc);
corrected transcripts in [`docs/`](docs/).

## Mission

Give one investment committee a single, checked answer to two
linked questions: whether NVIDIA's price pays the equity risk premium the foundation reserve needs, and how the
reserve should be allocated. Every number is shown with its source, its date and the check behind it.

## The decision

One investment committee, two linked questions:

1. **Corporate (Project 1):** initiate, watch/defer, or do not initiate a long position in **NVIDIA
   (NVDA)**, for a buy-side committee with no position.
2. **Investment (Project 2):** adopt, pilot or reject a constrained portfolio (BIL / IEF / LQD / VT) for a
   **foundation's reserve**, with an objective of CPI + 4% and a 10% volatility cap.

The capstone recommends the action, with its conditions, and whether the committee should **approve,
revise, defer or reject this system for decision use**. That recommendation is in
[`docs/decision-memo.md`](docs/decision-memo.md).

**Intended user:** the investment committee. It reads the Committee page or the frozen output; it does
not need to run code.

## How the two components connect

- **The hurdle (investment output → corporate input), the Committee page's headline.** The reserve's
  engine finds the lowest ERP at which it still has a mandate-passing mix, solved exactly: **4.80%**
  (Project 2's 0.05-point grid rounds this up to its 4.85% stop level). The corporate engine values NVDA at
  that ERP. NVDA "meets the reserve's ERP" only if its price is at or below that value. At $221.30 it does
  not: its price offers an ERP of 1.15%, and its break-even price is **$81.76**, a 63.1% fall. The run checks
  three ways of asking agree: price vs value, offered ERP vs 4.80%, and the reserve engine at the offered ERP.
- **Shared input.** One equity risk premium (ERP, base 5%) feeds both engines: NVDA's CAPM cost of equity
  and VT's expected return. It is set once in `integration.py` and converted once (0.05 vs 5.0).
- **The reverse link (corporate output → investment input).** The corporate engine solves for the ERP that makes
  NVDA's DCF value equal its market price, with beta and the forecast held. That **implied ERP** is passed
  into the reserve's engine.
- **Cross-component test.** The integrated run **stops** if the two sides disagree on the ERP after unit
  conversion, if their 10-year Treasury yields differ by more than 25bp, or if their as-of dates are more
  than a month apart. It **flags a contradiction** when the implied ERP leaves the reserve with no
  mandate-passing mix.
- **An independent ERP source.** Damodaran's implied ERP for the whole S&P 500 on 1 Oct 2026 (3.70%, read
  from his saved monthly workbook) is run through both engines. At that ERP the reserve has no passing mix:
  the reserve needs a premium the market as a whole was not priced to pay (5 of his 6 methods are below 4.80%).
- **Reverse stress test.** What would have to be true for NVDA, at $221.30, to pay the reserve's 4.80%: beta
  0.53 with the base forecast, or FY2031 revenue of about $2.27T (3.7× the base forecast) at its own beta.
- **Market since the analysis.** `market.py` saves NVDA's daily closes after the 14 Oct analysis date, and the
  integrated run re-tests the same engines at the latest close and at the lowest close since. The valuation
  is not re-dated: only the price changes. Three SEC 8-Ks in the window are recorded from the filings.
- **Ask the analysis (a guarded AI agent).** A fourth page where the committee asks questions in plain English.
  GenAI Studio (gpt-oss:120b) may answer only by calling the system's own functions; code then checks every
  number, citation and decision word against those results and refuses any recommendation (the decision is
  Drew's). Without a key it answers preset questions from the same functions (offline mode).
- **GenAI monitoring.** `genai.py` asks GenAI Studio to read NVIDIA's latest 10-Q. Every quote and number
  in the reply is checked against the filing before code applies the corporate triggers to it.

## The result (frozen, readable without running anything)

- [`output/integrated_report.txt`](output/integrated_report.txt): every integrated number.
- [`output/integrated_visible_output.json`](output/integrated_visible_output.json): the same, machine-readable.
- Component outputs: [`corporate/visible_output.json`](corporate/visible_output.json) and
  [`investment/output/visible_output.json`](investment/output/visible_output.json).

| Item | Value |
|---|---|
| Shared ERP | 5.00% |
| **Does NVDA meet the reserve's ERP?** | **No.** The reserve needs at least 4.80%; NVDA's break-even price at that ERP is $81.76 vs its $221.30 price (a 63.1% fall needed) |
| NVDA (price $221.30) | DCF low / base / high **$49.19 / $78.83 / $114.63**; the decision rule gives WATCH/DEFER |
| Reserve | BIL 35 / VT 65; expected 7.80% vs objective 7.72%; volatility 9.69% vs 10% cap |
| ERP implied by NVDA's price (beta 2.216 held) | **1.15%** (cost of equity 7.74%) |
| Reserve at the implied ERP | **no mix meets the mandate** (the reserve needs an ERP of at least 4.80%; Project 2's grid stop level is 4.85%) |
| Contradiction | **flagged**: both components rest on a 5% ERP that NVDA's market price does not support |
| Market-wide ERP (Damodaran, 1 Oct 2026) | **3.70%** (re-based to this project's yields: 3.80% / 4.01%); his methods range 3.30–5.67%. At 3.70% NVDA is worth $100.74 and the reserve has **no passing mix** |
| Reverse stress at $221.30 and 4.80% | beta **0.53** with the base forecast, or FY2031 revenue **$2.27T** vs $622B at beta 2.216 (one of many paths) |
| NVDA since the analysis | **−29.2%** to $156.67 on 1 Dec 2026 (low $125.53 on 20 Nov, −43.3%). At the latest close the price implies 2.03% (2.78% at the low): still below the reserve's 4.80%, so the verdict is unchanged. The rule stays WATCH/DEFER, and even the low stays above the DCF high case |

## Run it

Python 3.12 and Git. On Windows, use a short folder path such as `C:\cap`: with a long path, pip can
silently skip part of Streamlit (this happened in Project 2).

**Windows (PowerShell)**, no activation needed:

```
git clone https://github.com/dscheid7717/AIFinance2026-capstone.git C:\cap
cd C:\cap
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

**macOS / Linux:**

```
git clone https://github.com/dscheid7717/AIFinance2026-capstone.git cap && cd cap
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py
```

The app opens at http://localhost:8501 with three pages in the top bar: **Committee** (the integrated view:
the hurdle verdict, a decision ledger, the evidence and the reversal triggers), **NVDA valuation** and
**Reserve**. Start it from the capstone folder: the theme and fonts load from `.streamlit/config.toml` there. Stop it with Ctrl+C. No key or `.env` is needed
to run the app. The GenAI reading (first accepted run 2026-12-01, `gpt-oss:120b`, Q2 FY2027 10-Q) is saved in `output/genai_monitoring.json`; the two earlier rejected runs are kept beside it.

Other commands (on Windows, start each with `.venv\Scripts\python` instead of `python`):

| Command | What it does |
|---|---|
| `python integration.py` | prints the integrated result (about one second) |
| `python integration.py --set inv.vol_cap=9` | one changed input, printed but never frozen; prefixes `shared.`, `corp.`, `inv.` |
| `python integration.py --freeze` | runs all four test suites, then rewrites `output/` only if they pass |
| `python market.py --erp` | re-reads the saved Damodaran workbook into `data/market_erp.json` (no network) |
| `python market.py --fetch` | saves NVDA's daily closes since 1 Oct 2026 (Yahoo Finance) to `data/nvda_prices.csv` |
| `python -m unittest test_integration test_genai test_ui test_agent -v` | 134 tests: shared inputs, the hurdle, the reverse link, the contradiction, the independent ERP source, the reverse stress test, the monitor, the monitoring rule, both AI guards, the display formatters |
| `python agent.py --ask "..."` / `--eval` | asks the agent one question / runs the golden set live and writes `output/agent_eval.json` (needs `GENAI_STUDIO_API_KEY`) |
| `cd corporate; ..\.venv\Scripts\python -m unittest test_project -v` | Project 1's 27 tests (same for `investment`; on macOS/Linux use `../.venv/bin/python`) |
| `python genai.py --fetch` | downloads NVIDIA's latest 10-Q from SEC EDGAR (needs `SEC_USER_AGENT` in `.env`) |
| `python genai.py --run` | calls GenAI Studio on it and saves the guarded reading (needs `GENAI_STUDIO_API_KEY`) |
| `python genai.py --manual-prompt` / `--manual-check FILE` | the manual protocol if the API fails |

## Secrets

Copy `.env.example` to `.env` and fill in the values locally. `.env` is git-ignored and is never committed.

## Repository map

| Path | Contents |
|---|---|
| `app.py` | the combined Streamlit app; the Committee page, plus the two component pages |
| `integration.py` | the shared ERP, the hurdle, the reverse link, the shared-input checks, the contradiction, the monitoring rule, the frozen output |
| `genai.py` | the GenAI component: EDGAR download, prompt, GenAI Studio call, guard, trigger rules |
| `agent.py`, `agent_page.py`, `test_agent.py` | the "Ask the analysis" agent: tools over the system's functions, the tool-calling loop, the answer guard, offline mode, the page and its tests |
| `docs/agent-glossary.json`, `docs/agent-golden-set.json` | the definitions the agent page shows, and the evaluation questions (reviewed by Drew) |
| `market.py` | NVDA's closes since the analysis date, the 8-K filings in that window, and Damodaran's market-wide ERP (`data/nvda_prices.*`, `data/nvda_events.json`, `data/damodaran_ERPbymonth.xlsx`, `data/market_erp.json`) |
| `ui.py`, `test_ui.py` | the design system all three pages share (colours, type, panels, tables, charts, number formats); display only, no finance |
| `components.py` | loads the two components side by side (both name their engine `analysis.py`) |
| `test_integration.py`, `test_genai.py` | capstone tests |
| `corporate/` | Project 1: NVDA pro-forma, DCF, beta, comps, sensitivity, decision rule, app, 27 tests |
| `investment/` | Project 2: reserve mandate, constrained search, stress runs, CPI signal, app, 27 tests |
| `output/` | frozen integrated output and the GenAI reading |
| `data/` | `nvda_latest_10q.*`: created by `genai.py --fetch`, the 10-Q text the GenAI component reads, with its EDGAR source; `nvda_q1_fy2027_10q.*`: the Q1 FY2027 10-Q, kept only to check when the H200 charge was recognized (the GenAI component does not read it) |
| `docs/` | memo, validation and AI use, launch post, reuse log, video transcripts |
| `project-submission-manifest.csv` | the submission manifest |

What was reused from Projects 1 and 2, and every change made to it, is in
[`docs/reuse-log.md`](docs/reuse-log.md).

## Data sources and as-of boundary

- **NVDA:** 10-K FY2026 (filed 2026-02-25) and 10-Q Q2 FY2027 (filed 2026-08-26), SEC EDGAR; price and
  10-year Treasury (^TNX) close 2026-10-14, Yahoo Finance via `yfinance`. Peers AMD and Broadcom from
  their 10-Ks.
- **Reserve:** monthly prices 2021-10 to 2026-10 (Yahoo Finance); yields DTB3, DGS7, DGS10,
  BAMLC0A0CMEY and CPI (CPIAUCSL) from the ALFRED vintage of 2026-10-30.
- **Independent ERP source:** Damodaran's monthly implied ERP workbook (pages.stern.nyu.edu/~adamodar), downloaded
  2 Dec 2026, SHA-256 in `data/market_erp.json`; the 1 Oct 2026 row is used (before the as-of date); 1 Nov and
  1 Dec 2026 rows are shown as comparison only.
- **After the as-of date (comparison only, never in the valuation):** NVDA daily closes 1 Oct to 1 Dec 2026
  (Yahoo Finance, fetched 1 Dec 2026); NVIDIA 8-Ks filed 12, 17 and 23 Nov 2026 (SEC EDGAR).
- **Monitoring:** NVIDIA's latest 10-Q on EDGAR when `genai.py --fetch` runs. On 2026-12-01 that is
  still the Q2 FY2027 10-Q; the Q3 FY2027 10-Q has not been filed yet.

## Known limitations

- The implied ERP comes from **one stock's price** with its beta and forecast held fixed. It is evidence
  about how NVDA is priced, not an estimate of the market-wide ERP.
- The components price on different days (2026-10-14 and 2026-10-30). The 10-year Treasury differs by
  21bp between them; the shared-input check allows 25bp.
- Both decisions rest on the same 5% ERP judgment. The reserve has no passing mix below 4.80%.
- NVDA's WACC rests almost entirely on beta (raw 2.216 vs Blume 1.815). The forecast opens on the
  January 2026 balance sheet.
- The GenAI reading covers only the facts and triggers listed in `genai.py`.
- The agent's guard checks numbers, citations and decision words, not the reasoning that joins them: an answer
  can pass with correct numbers and a wrong explanation. Its live evaluation needs a key and can vary run to run.
- The market update changes only the price. The forecast, beta and rates stay as of 14 Oct, even though Q3
  FY2027 results (17 Nov) and a CEO resignation and reinstatement (11 and 22 Nov) came after. The filings
  record what happened; the system does not attribute any day's price move to them.

*Any remaining errors are my own.*
