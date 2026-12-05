# Decision Memo — Integrated Financial Analysis System

> **AI use:** built with Claude Code (Claude Opus 5.5), which wrote the system's code and tests and drafted
> the factual sections of this memo under my direction; it reworded the recommendation from my own notes.
> The system calls Purdue GenAI Studio (gpt-oss:120b) to read NVIDIA's latest 10-Q. The analysis, the
> recommendation and the decision are mine. Every AI use is logged in
> [validation-and-ai-use.md](validation-and-ai-use.md).
> **Education, not investment advice.**

**To:** Investment committee · **From:** Drew Scheiderer · **As of:** NVDA price 2026-10-14; reserve decision
date 2026-10-30; market comparison to 2026-12-01

## Recommendation

**NVDA: WATCH/DEFER.** At $221.30, NVDA trades far above every case in the DCF range ($49 low, $79 base,
$115 high). Hold WATCH/DEFER at least until the price reaches the high case, about $115 a share. At that
level, re-evaluate NVDA and the broader market before any decision to initiate. NVDA closed at $156.67 on
1 Dec 2026, still above that level.

**Reserve: keep the pilot.** Continue the constrained portfolio (BIL 35 / VT 65) with 20% of the reserve
for 12 months, reviewed quarterly, as decided in Project 2. My stop rule is unchanged: stop the pilot and
return the sleeve to the current policy if CPI inflation exceeds 3.82% (currently 3.72%) or my equity risk
premium falls below 4.85%, since either leaves no mix that can satisfy the mandate.

Damodaran's market-wide 3.70% does not trigger the rule. The rule is based on my ERP, and I hold 5% because
I do not believe today's low implied premiums will last; his own estimate has already risen from 3.70%
(1 Oct) to 3.79% (1 Nov) and 3.97% (1 Dec). Evidence that the market's premium is rising would strengthen
the case for the pilot. One sign would be falling prices for stocks like NVDA: NVDA's implied ERP has risen
from 1.15% to 2.03% since 14 Oct, though it is still well below 4.80%.

**System for decision use: approve.** Every number the decision rests on has been checked: all cross-component
checks pass, 134 capstone tests and both projects' 27-test suites pass, I recomputed four key results by
hand, I checked the Damodaran source row myself, and I reviewed every answer the AI guards rejected. Its
limits are stated below and do not change either recommendation.

**Committee ask:** Approve WATCH/DEFER on NVDA with a review at $115, continue the 20% reserve pilot under its
existing stop rule, and approve the system for decision use; rerun the system when NVIDIA files its Q3 FY2027
10-Q, before any change to either position.

## How the components connect

The system answers two linked questions for one committee: whether to buy NVIDIA (Project 1, the corporate
component), and how to allocate a foundation reserve with an objective of CPI + 4% and a 10% volatility cap
(Project 2, the investment component).

- **One shared input.** A single equity risk premium (ERP, base 5%) drives both: NVDA's cost of equity and
  VT's expected return. It is set once and checked in both units; the run stops if the two sides disagree,
  if their 10-year Treasury yields differ by more than 25bp, or if their dates are more than a month apart.
- **The hurdle (reserve → NVDA).** The reserve can meet its mandate only if the ERP is at least **4.80%**.
  The corporate engine values NVDA at that ERP: NVDA meets the reserve's ERP only at or below
  **$81.76** a share.
- **The reverse link (NVDA → reserve).** The ERP implied by NVDA's price (**1.15%**, beta and forecast held)
  is passed back to the reserve's engine, which finds no mandate-passing mix at it.

## What the system found

- **NVDA does not meet the reserve's ERP.** Its price offers 1.15% against the 4.80% the reserve needs; it
  would have to fall 63.1%, to $81.76. Three independent tests agree.
- **The two components contradict each other.** Both rely on a 5% ERP, but NVDA's market price is consistent
  with about 1.15%. At that ERP the reserve has no passing mix.
- **An independent source points lower than 5%.** Damodaran's implied ERP for the S&P 500 on 1 Oct 2026 was
  3.70%; five of his six methods are below 4.80%. At 3.70%, NVDA is worth $100.74 and the reserve has no
  passing mix.
- **What it would take for NVDA to pay 4.80% at $221.30:** a beta of 0.53 instead of 2.216, or FY2031
  revenue of about $2.27 trillion instead of $622 billion (one of many paths).
- **The market since the analysis.** NVDA fell 29.2% to $156.67 by 1 Dec (low $125.53 on 20 Nov). Its implied
  ERP rose to 2.03% (2.78% at the low) but never reached 4.80% on any of 34 closes. The rule stayed WATCH/DEFER.
- **10-Q monitoring (AI reading, verified by code).** Q2 FY2027: revenue $96.2B (holds), gross margin 74.98%
  (weakened, just under the 75% forecast), excess purchase obligations 6.8% of inventory (holds), export
  controls weakened by new H200 licensing limits. The rule with these facts stays WATCH/DEFER.
- **Locked changed-input test (ERP 3%).** NVDA's base value rises to $118.48 and the rule stays WATCH/DEFER;
  the fall needed to meet the reserve's hurdle stays 63.1%, because the hurdle does not depend on the assumed
  ERP. The reserve has no passing mix at 3%.

## What the system cannot establish

- **The market-wide ERP.** The 1.15% comes from one stock's price, with its beta and forecast held fixed. It
  shows how NVDA is priced, not what the market's premium is.
- **Whether 5% is the right ERP.** Both decisions rest on this one judgment; the system shows the consequences
  of other values but cannot choose between them.
- **Anything after 14 Oct in the valuation.** The forecast, beta and rates are not updated for the Q3 FY2027
  results (17 Nov) or the CEO's resignation and reinstatement (11 and 22 Nov). The Q3 10-Q has not yet been
  read by the monitor.
- **Why the price moved.** The system records the filings but does not attribute any price move to them.
- **Facts the AI was not asked for.** The 10-Q reading covers only the listed facts and triggers, within the
  excerpts it is given.
- **Beta.** NVDA's cost of equity rests almost entirely on its beta (raw 2.216; Blume-adjusted 1.815).

## Reversal triggers

**NVDA (Project 1 rule, applied by the system):**
- **Initiate** if NVDA closes at or below the base-case value ($78.83).
- **Re-evaluate** (Drew) if NVDA reaches the high case, about $115.
- **Meets the reserve's ERP** at or below $81.76.
- **Do not initiate** if a 10-Q shows revenue below the same quarter a year earlier, gross margin below 67%,
  or NVDA's EV/EBITDA at or above the lowest admitted peer's.
- **Escalate and rerun** if excess purchase obligations exceed 12.8% of inventory, or the AI reading reports
  any trigger breached.

**Reserve (Project 2 rule):**
- **Stop the pilot** if the committee's ERP falls below 4.85% (exact break-even 4.80%) or CPI inflation
  rises above 3.82% (currently 3.72%): either leaves no mix that meets the mandate.

**Next review:** the Q3 FY2027 10-Q, when filed: rerun `genai.py --fetch` and `--run`, then the integrated run.
