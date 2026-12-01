"""Capstone integration layer: one shared input, two links (the hurdle and the reverse link), cross-component checks, one monitoring rule.

FIN 43900 Capstone -- Integrated Financial Analysis System. Author: Drew Scheiderer.
Education, not investment advice.

What joins the two reused components (neither component's code is changed by this file):

  0. THE HURDLE (investment output -> corporate input). The investment engine's break-even ERP, the
     lowest ERP at which the reserve still has a mandate-passing mix (solved exactly: 4.80%; Project 2's
     0.05-point grid rounds it up to a 4.85% stop level), is passed to the corporate engine. NVDA "meets
     the reserve's ERP" when its price is at or below its DCF value at that ERP, which is the same as its
     price offering at least that ERP (see `hurdle`).
  1. SHARED INPUT. One equity risk premium (ERP) feeds both: the corporate component's CAPM cost of
     equity (as a decimal, 0.05) and the investment component's VT expected return (in percent,
     5.0). It is set once here and converted once, in `component_inputs`.
  2. THE REVERSE LINK (corporate output -> investment input). The corporate engine backs out the ERP that
     NVDA's market price implies (beta and the operating forecast held fixed). That ERP is passed
     into the investment engine to see whether the reserve still has a mandate-passing mix.
  3. CROSS-COMPONENT CHECKS. `shared_input_checks` stops the run if the shared inputs disagree
     (ERP after unit conversion, the 10-year Treasury each side uses, the as-of dates).
     `contradiction` flags when the corporate component's market evidence contradicts the
     investment component's assumption.
  4. MONITORING (GenAI). If genai.py has produced a guarded reading of NVIDIA's latest 10-Q, its
     verified facts are applied to the corporate decision rule (see `monitored_corporate_action`).

Run:             python integration.py                      (prints the integrated report)
Changed input:   python integration.py --set inv.vol_cap=9  (prefixes: shared., corp., inv.)
Freeze output:   python integration.py --freeze             (runs every test first)
"""

import argparse
import datetime
import json
import pathlib
import subprocess
import sys

from components import corporate, engine, investment
import genai
import market

ROOT = pathlib.Path(__file__).resolve().parent
OUTPUT = ROOT / "output"
FROZEN = OUTPUT / "integrated_visible_output.json"
REPORT = OUTPUT / "integrated_report.txt"

STATEMENTS = [
    "AI use: built with Claude Code (Claude Opus 5.5) for code, tests and document drafts; the system "
    "itself calls Purdue GenAI Studio to read NVIDIA's latest 10-Q. The analysis and the decision are "
    "Drew Scheiderer's.",
    "Education, not investment advice.",
]

# The one shared judgment. 5% is the course convention both projects already used.
SHARED = {"equity_risk_premium_pct": 5.0}

# Shared-input tolerances. The two components price on different days (corporate 2026-10-14,
# investment 2026-10-30), so their 10-year Treasury yields cannot match exactly.
RF_TOLERANCE_PCT = 0.25        # the two 10-year yields may differ by at most 25bp
MAX_DATE_GAP_DAYS = 31         # the two as-of dates may be at most a month apart
ERP_SEARCH = (0.0001, 0.15)    # bracket for the implied-ERP solve, decimals

# The committee recommendation is Drew's (docs/decision-memo.md). Left empty until Drew records it.
COMMITTEE = {
    "action": None,            # the action, with its conditions
    "system_verdict": None,    # approve / revise / defer / reject the system for decision use
    "committee_ask": None,
}


class SharedInputError(ValueError):
    """A shared input is missing, inconsistent or stale: the integrated run refuses."""


def pct_to_decimal(value):
    return value / 100.0


def decimal_to_pct(value):
    return value * 100.0


# --------------------------------------------------------------------------- inputs

def component_inputs(shared=None, corp_overrides=None, inv_overrides=None):
    """Build each component's inputs with the ONE shared ERP written into both, in each one's units."""
    shared = {**SHARED, **(shared or {})}
    erp = shared.get("equity_risk_premium_pct")
    if not isinstance(erp, (int, float)) or isinstance(erp, bool) or not 0 < erp < 15:
        raise SharedInputError(f"Shared equity risk premium must be a percent between 0 and 15, got {erp!r}.")
    corp_overrides = dict(corp_overrides or {})
    inv_overrides = dict(inv_overrides or {})
    if "equity_risk_premium" in corp_overrides or "erp" in inv_overrides:
        raise SharedInputError("The ERP is shared: set it with shared.equity_risk_premium_pct, not per component.")
    corp_in = corporate.apply_overrides(
        corporate.base_inputs(), {**corp_overrides, "equity_risk_premium": pct_to_decimal(erp)})
    for key in inv_overrides:
        if key not in investment.BASE_INPUTS:
            raise KeyError(f"unknown investment input '{key}'")
    inv_in = {**investment.BASE_INPUTS, **inv_overrides, "erp": float(erp)}
    return corp_in, inv_in


def _check(name, passed, detail):
    return {"check": name, "passed": bool(passed), "detail": detail}


def shared_input_checks(corp_in, inv_in, rates, corp_date=None):
    """The cross-component input test. Raises SharedInputError on a failure; returns the passed checks."""
    corp_date = corp_date or corporate.MARKET["price_date"]
    checks = []

    corp_erp = corp_in.get("equity_risk_premium")
    inv_erp = inv_in.get("erp")
    if corp_erp is None or inv_erp is None:
        raise SharedInputError("The shared ERP is missing from one component.")
    if abs(decimal_to_pct(corp_erp) - inv_erp) > 1e-9:
        raise SharedInputError(f"ERP differs after unit conversion: corporate {decimal_to_pct(corp_erp):.4f}% "
                               f"vs investment {inv_erp:.4f}%.")
    checks.append(_check("Same ERP in both components after unit conversion", True,
                         f"corporate {corp_erp:.4f} (decimal) = investment {inv_erp:.2f}%"))

    if "DGS10" not in rates or corp_in.get("risk_free") is None:
        raise SharedInputError("The 10-year Treasury yield is missing from one component.")
    corp_rf = decimal_to_pct(corp_in["risk_free"])
    inv_rf = rates["DGS10"][1]
    gap = corp_rf - inv_rf
    if abs(gap) > RF_TOLERANCE_PCT + 1e-9:
        raise SharedInputError(f"10-year Treasury differs by {gap:+.2f} points (corporate {corp_rf:.2f}% vs "
                               f"investment {inv_rf:.2f}%); the limit is {RF_TOLERANCE_PCT:.2f}.")
    checks.append(_check("10-year Treasury agrees within 25bp", True,
                         f"corporate {corp_rf:.2f}% ({corp_date}) vs investment {inv_rf:.2f}% "
                         f"({rates['DGS10'][0]}); gap {gap:+.2f} points"))

    days = abs((datetime.date.fromisoformat(inv_in["decision_date"])
                - datetime.date.fromisoformat(corp_date)).days)
    if days > MAX_DATE_GAP_DAYS:
        raise SharedInputError(f"As-of dates are {days} days apart (corporate {corp_date}, investment "
                               f"{inv_in['decision_date']}); the limit is {MAX_DATE_GAP_DAYS}.")
    checks.append(_check("As-of dates within a month", True,
                         f"corporate {corp_date}, investment {inv_in['decision_date']} ({days} days)"))
    return checks


# --------------------------------------------------------------------------- the link

def implied_equity_risk_premium(corp_in):
    """The ERP (decimal) at which the corporate DCF value equals the market price, beta held fixed.

    Returns (erp, bound). bound is None when solved; "below" when even a near-zero ERP values NVDA under
    its price (the price cannot be justified at any positive ERP); "above" when even a 15% ERP values it
    over its price; "refused" when the model fails a check.

    Hand check: implied cost of equity = risk-free + beta x implied ERP, and it must equal the
    implied cost of equity from the corporate component's own reverse DCF (which solves for beta).
    """
    def value_at(erp):
        return corporate.value_per_share(corporate.apply_overrides(corp_in, {"equity_risk_premium": erp}))
    low, high = ERP_SEARCH
    v_low, v_high = value_at(low), value_at(high)
    if v_low is None or v_high is None:
        return None, "refused"
    if v_low < corp_in["price"]:
        return None, "below"
    if v_high > corp_in["price"]:
        return None, "above"
    return corporate._bisect(value_at, low, high, corp_in["price"]), None


def corporate_action_at(corp_in, comps, margin_ok=None, earnings_persist=None):
    """The corporate decision rule applied to the base case of these inputs."""
    run = corporate.run_model(corp_in)
    if not run["valid"]:
        return {"valid": False, "value_per_share": None, "action": "REFUSED -- a check failed", "reason": None}
    value = run["valuation"]["value_per_share"]
    persist = corporate.ebitda_persists(run) if earnings_persist is None else earnings_persist
    margin = corporate.margin_holds(corp_in) if margin_ok is None else margin_ok
    action, reason = corporate.decide(corp_in["price"], value, comps["nvda_below_every_peer"], persist, margin)
    return {"valid": True, "value_per_share": value, "action": action, "reason": reason,
            "earnings_persist": persist, "margin_ok": margin}


def investment_at(inv_in, data, erp_pct):
    """The reserve's constrained mix at a given ERP (percent), everything else unchanged."""
    result = engine.run({**inv_in, "erp": erp_pct}, data)
    mix = result["portfolios"].get("Constrained portfolio")
    return {"erp_pct": erp_pct, "feasible": result["feasible"],
            "weights_pct": dict(zip(result["tickers"], mix["weights"])) if mix else None,
            "expected_return_pct": mix["expected_return"] if mix else None,
            "volatility_pct": mix["volatility"] if mix else None}


def contradiction(implied_erp_pct, inv_base_feasible, inv_at_implied, shared_erp_pct, erp_floor_pct=None,
                  bound=None):
    """Compare the corporate side's market evidence with the investment side's assumption.

    Flagged when the two components point different ways: the ERP implied by NVDA's price removes the
    reserve's mix while the shared ERP keeps it (or the reverse). The text states what the flag can and
    cannot show: the implied ERP holds beta and the forecast fixed, so the price is also consistent with
    the shared ERP if beta or the forecast is wrong.
    """
    floor = "" if erp_floor_pct is None else f" (it needs at least {erp_floor_pct:.2f}%)"
    caveat = ("This holds NVDA's beta and forecast fixed: the same price is consistent with a "
              f"{shared_erp_pct:.2f}% ERP if beta is much lower or growth much higher than the base case "
              "(see the corporate reverse DCF).")
    if bound == "below":
        return {"flagged": inv_base_feasible,
                "text": "Even a near-zero ERP values NVDA below its price, so no positive ERP reconciles the price "
                        f"with the corporate forecast. {caveat}"}
    if implied_erp_pct is None or inv_at_implied is None:
        return {"flagged": False, "text": "The implied ERP could not be solved; the link was not computed."}
    if inv_base_feasible and not inv_at_implied["feasible"]:
        return {"flagged": True,
                "text": f"NVDA's price implies an ERP of {implied_erp_pct:.2f}%. At that ERP the reserve has no mix "
                        f"that meets its mandate{floor}, while at the shared {shared_erp_pct:.2f}% it does. The two "
                        f"decisions rest on a {shared_erp_pct:.2f}% ERP that NVDA's market price does not support. "
                        + caveat}
    if not inv_base_feasible and inv_at_implied["feasible"]:
        return {"flagged": True,
                "text": f"At the shared {shared_erp_pct:.2f}% ERP the reserve has no passing mix, but at the "
                        f"{implied_erp_pct:.2f}% ERP implied by NVDA's price it does. " + caveat}
    if not inv_base_feasible:
        return {"flagged": False, "text": f"The reserve has no mandate-passing mix at the shared "
                                          f"{shared_erp_pct:.2f}% ERP or at the implied {implied_erp_pct:.2f}%."}
    return {"flagged": False, "text": f"NVDA's implied ERP of {implied_erp_pct:.2f}% still leaves the reserve a "
                                      "mandate-passing mix; no contradiction."}


def reserve_breakeven_erp(inv_in, data, grid_stop_pct):
    """The reserve's break-even ERP (percent), solved exactly: the lowest ERP with a mandate-passing mix.

    Project 2 finds its stop level on a 0.05-point grid from 3% to 7%, so the true break-even lies in the
    0.05 below that grid point; bisection on the investment engine's own feasibility finds it. Returns
    (erp, bound): bound is None when solved, "none" when no grid ERP has a passing mix, "at_or_below" when
    even a near-zero ERP has one (the reserve then needs no equity premium at all).
    """
    if grid_stop_pct is None:
        return None, "none"
    feasible = lambda erp: investment_at(inv_in, data, erp)["feasible"]
    low = decimal_to_pct(ERP_SEARCH[0])
    lo = grid_stop_pct - 0.05 if grid_stop_pct > 3.0 + 1e-9 else low
    if lo <= low and feasible(low):
        return low, "at_or_below"
    hi = grid_stop_pct
    for _ in range(30):                       # 0.05 / 2^30: far below any displayed precision
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if feasible(mid) else (mid, hi)
    return hi, None


def hurdle(corp_in, hurdle_erp_pct, implied_erp_pct=None, bound=None):
    """Investment output -> corporate input: does NVDA offer the ERP the reserve needs?

    The corporate engine values NVDA at the reserve's break-even ERP. NVDA meets the hurdle when its price
    is at or below that value. Because value falls as the ERP rises, this is the same as the ERP implied by
    the price being at least the hurdle; `run` checks the two agree, and that the reserve really has a
    passing mix at the ERP the price offers.

    The break-even price is solved as a fixed point: NVDA's WACC weights equity at its market price, so its
    DCF value moves slightly with the price. hurdle_price is the price P with P = value(P) at the hurdle ERP.
    """
    if hurdle_erp_pct is None:
        return None
    price = corp_in["price"]
    at = lambda p: corporate.value_per_share(corporate.apply_overrides(
        corp_in, {"equity_risk_premium": pct_to_decimal(hurdle_erp_pct), "price": p}))
    value = at(price)
    result = {"hurdle_erp_pct": hurdle_erp_pct, "price": price, "value_at_hurdle": value, "hurdle_price": None,
              "offered_erp_pct": implied_erp_pct, "offered_bound": bound,
              "meets": None, "price_change_needed_pct": None}
    if value is None:
        return result
    p = value
    for _ in range(100):
        nxt = at(p)
        if nxt is None:
            return result
        if abs(nxt - p) < 1e-9:
            break
        p = nxt
    result.update(hurdle_price=p, meets=price <= value, price_change_needed_pct=(p / price - 1.0) * 100.0)
    return result


def hurdle_agrees(h):
    """Cross-check, three ways: price vs the value at the hurdle ERP; the ERP the price offers vs the hurdle
    ERP; and the investment engine's own answer at the ERP the price offers. All must agree."""
    if h is None or h["meets"] is None:
        return None
    if h["offered_erp_pct"] is not None:
        erp_test = h["meets"] == (h["offered_erp_pct"] >= h["hurdle_erp_pct"] - 1e-9)
    elif h["offered_bound"] == "below":   # no positive ERP reaches the price: it cannot meet a positive hurdle
        erp_test = h["meets"] is False
    elif h["offered_bound"] == "above":   # the price offers more than the search range: it meets the hurdle
        erp_test = h["meets"] is True
    else:
        return None
    reserve = h.get("reserve_feasible_at_offered")
    return erp_test and (reserve is None or reserve == h["meets"])


def value_curve(corp_in, erps_pct):
    """NVDA's DCF value per share at each ERP (percent), everything else held: the hurdle chart's line."""
    return [{"erp_pct": e, "value_per_share": corporate.value_per_share(
        corporate.apply_overrides(corp_in, {"equity_risk_premium": pct_to_decimal(e)}))} for e in erps_pct]


CURVE_ERPS_PCT = [round(0.5 + 0.25 * i, 2) for i in range(31)]     # 0.50% to 8.00%


def market_update(corp_in, hur, inv_in, data, prices=None, events=None):
    """Re-test the same engines at later NVDA closes: the analysis date, the lowest close since, the latest.

    The valuation is NOT re-dated: the forecast, beta, risk-free rate and balance sheet stay as of the
    analysis. Only the price changes, so this shows what the market move alone does to each decision.
    """
    prices = market.load_prices() if prices is None else prices
    if not prices or hur is None or hur["hurdle_erp_pct"] is None:
        return None
    points = market.key_points(prices, corporate.MARKET["price_date"])
    if points is None:
        return None
    base_close = points["analysis"]["close"]
    rows = []
    for name in ("analysis", "low", "latest"):
        date, close = points[name]["date"], points[name]["close"]
        c_in = corporate.apply_overrides(corp_in, {"price": close})
        erp, bound = implied_equity_risk_premium(c_in)
        erp_pct = None if erp is None else decimal_to_pct(erp)
        h = hurdle(c_in, hur["hurdle_erp_pct"], erp_pct, bound)
        analysis = corporate.run_analysis(c_in)
        cases = analysis["cases"]
        inv_at = investment_at(inv_in, data, erp_pct) if erp_pct is not None else None
        rows.append({"point": name, "date": date, "close": close,
                     "change_vs_analysis_pct": (close / base_close - 1.0) * 100.0,
                     "implied_erp_pct": erp_pct, "bound": bound, "meets_reserve_erp": h["meets"] if h else None,
                     "gap_pp": None if erp_pct is None else erp_pct - hur["hurdle_erp_pct"],
                     "rule_action": (analysis["decision"] or {}).get("action", "REFUSED -- a check failed"),
                     "dcf_low_base_high": [cases[k]["value_per_share"] for k in ("low", "base", "high")],
                     "reserve_has_mix_at_implied": None if inv_at is None else inv_at["feasible"]})
    return {"prices": prices, "meta": market.load_meta(), "events": market.load_events() if events is None else events,
            "points": rows, "break_even_price": hur["hurdle_price"], "hurdle_erp_pct": hur["hurdle_erp_pct"]}


def market_lines(m):
    """The market update in plain words (report)."""
    if m is None:
        return ["  No price history saved. Run: python market.py --fetch"]
    lines = []
    for r in m["points"]:
        erp = f"{r['implied_erp_pct']:.2f}%" if r["implied_erp_pct"] is not None else (r["bound"] or "not solved")
        lines.append(f"  {r['point']:<8} {r['date']}  close {_money(r['close'])} ({r['change_vs_analysis_pct']:+.1f}% vs "
                     f"analysis)  implied ERP {erp}  meets reserve ERP: {'yes' if r['meets_reserve_erp'] else 'no'}  "
                     f"rule: {r['rule_action']}")
    lines.append(f"  Break-even price at the reserve's {m['hurdle_erp_pct']:.2f}% ERP: {_money(m['break_even_price'])}.")
    for e in m["events"]:
        lines.append(f"  {e['date']}  {e['label']} ({e['form']}, {e['accession']})")
    src = m["meta"]
    lines.append(f"  Prices: {src.get('source', 'saved file')}, fetched {src.get('fetched_utc', 'unknown')}. "
                 "The valuation is not re-dated: forecast, beta and rates stay as of the analysis.")
    return lines


# --------------------------------------------------------------------------- monitoring (GenAI)

def monitored_corporate_action(corp_in, comps, monitoring):
    """Apply verified 10-Q facts to the corporate decision rule. Written rule:

    - Reported quarterly gross margin below the 67% floor  -> margin_ok = False.
    - Reported quarterly revenue below the same quarter a year earlier -> earnings_persist = False.
    - Any trigger 'breached' (including the narrative export-control trigger) -> escalate: rerun the
      valuation before the committee acts.
    Only facts that passed the guard in genai.py are used; a rejected or missing reading changes nothing.
    """
    if not monitoring or monitoring.get("status") != "accepted":
        return None
    triggers = {t["id"]: t for t in monitoring["triggers"]}
    base_run = corporate.run_model(corp_in)
    if not base_run["valid"]:
        return {"valid": False, "value_per_share": None, "action": "REFUSED -- a check failed",
                "reason": None, "escalate": True}
    margin_breach = triggers["gross_margin"]["status"] == "breached"
    revenue_breach = triggers["revenue"]["status"] == "breached"
    margin_ok = corporate.margin_holds(corp_in) and not margin_breach
    persist = corporate.ebitda_persists(base_run) and not revenue_breach
    result = corporate_action_at(corp_in, comps, margin_ok=margin_ok, earnings_persist=persist)
    if margin_breach or revenue_breach:
        # The corporate reversal trigger is unconditional: a 10-Q showing a year-over-year revenue decline
        # or gross margin below 67% means DO NOT INITIATE, even if the price is below the stale DCF value.
        result["action"] = "DO NOT INITIATE"
        result["reason"] = ("reversal trigger: the latest 10-Q shows "
                            + " and ".join(n for n, hit in (("gross margin below 67%", margin_breach),
                                                            ("a year-over-year revenue decline", revenue_breach)) if hit))
    result["escalate"] = any(t.get("escalate", t["status"] == "breached") for t in monitoring["triggers"])
    return result


# --------------------------------------------------------------------------- one integrated run

def run(shared=None, corp_overrides=None, inv_overrides=None, monitoring="file"):
    """Every integrated result the report, the frozen output and the app use, from one call."""
    shared = {**SHARED, **(shared or {})}
    corp_in, inv_in = component_inputs(shared, corp_overrides, inv_overrides)
    data = engine.load_data(inv_in)
    checks = shared_input_checks(corp_in, inv_in, data["rates"])

    corp = corporate.run_analysis(corp_in)
    built = investment.build(inv_in)
    comps = corp["comparables"]
    inv_base = built["base"]

    implied, bound = implied_equity_risk_premium(corp_in)
    implied_pct = None if implied is None else decimal_to_pct(implied)
    if bound == "below":     # the price is above the value at any positive ERP: test the reserve at ~0
        inv_implied = investment_at(inv_in, data, decimal_to_pct(ERP_SEARCH[0]))
    else:
        inv_implied = investment_at(inv_in, data, implied_pct) if implied_pct is not None else None
    flag = contradiction(implied_pct, inv_base["feasible"], inv_implied, shared["equity_risk_premium_pct"],
                         built["erp_floor"], bound)

    breakeven, breakeven_bound = reserve_breakeven_erp(inv_in, data, built["erp_floor"])
    hur = hurdle(corp_in, breakeven, implied_pct, bound)
    if hur is not None:
        hur.update(grid_stop_pct=built["erp_floor"], breakeven_bound=breakeven_bound,
                   reserve_feasible_at_offered=None if inv_implied is None or bound == "above" else inv_implied["feasible"])
    agrees = hurdle_agrees(hur)
    if agrees is not None:
        checks = checks + [_check("Hurdle test agrees three ways (price vs value at the hurdle; offered ERP vs hurdle "
                                  "ERP; reserve engine at the offered ERP)", agrees,
                                  f"meets = {hur['meets']}; offered ERP "
                                  + (f"{implied_pct:.2f}%" if implied_pct is not None else f"out of range ({bound})")
                                  + f" vs break-even {hur['hurdle_erp_pct']:.2f}%; reserve has a mix at the offered ERP: "
                                  + str(hur["reserve_feasible_at_offered"]))]

    # The joint map: both decisions at the shared ERP, the investment stop level and the market-implied ERP.
    # At the implied ERP the DCF value equals the price by construction, so no rule action is shown there:
    # which side of the price a rounded ERP lands on would decide it, not the evidence.
    points = {shared["equity_risk_premium_pct"]: "shared ERP"}
    if built["erp_floor"] is not None:
        points.setdefault(built["erp_floor"], "reserve stop level (0.05 grid)")
    if breakeven is not None and breakeven_bound is None:
        points.setdefault(breakeven, "reserve break-even (exact)")
    if implied_pct is not None:
        points.setdefault(implied_pct, "implied by NVDA's price")
    erp_map = []
    for erp_pct in sorted(points):
        inv_point = investment_at(inv_in, data, erp_pct)
        row = {"erp_pct": erp_pct, "label": points[erp_pct],
               "investment_feasible": inv_point["feasible"], "investment_weights_pct": inv_point["weights_pct"]}
        if points[erp_pct] == "implied by NVDA's price":
            row.update(corporate_action="BREAK-EVEN (value = price)", corporate_value_per_share=corp_in["price"])
        else:
            corp_at = corporate_action_at(
                corporate.apply_overrides(corp_in, {"equity_risk_premium": pct_to_decimal(erp_pct)}), comps)
            row.update(corporate_action=corp_at["action"], corporate_value_per_share=corp_at["value_per_share"])
        erp_map.append(row)

    mon = genai.load_monitoring() if monitoring == "file" else monitoring
    monitored = monitored_corporate_action(corp_in, comps, mon)

    all_checks = checks + [dict(c, check="Corporate: " + c["check"]) for c in corp["checks"]]
    return {
        "shared": shared, "corp_inputs": corp_in, "inv_inputs": inv_in, "rates": data["rates"],
        "corporate": corp, "investment": built,
        "link": {"implied_erp_pct": implied_pct, "bound": bound,
                 "implied_cost_of_equity": None if implied is None else corp_in["risk_free"] + corp_in["beta"] * implied,
                 "beta_held": corp_in["beta"], "investment_at_implied_erp": inv_implied,
                 "investment_erp_floor_pct": built["erp_floor"]},
        "hurdle": hur, "value_curve": value_curve(corp_in, CURVE_ERPS_PCT),
        "market": market_update(corp_in, hur, inv_in, data),
        "contradiction": flag, "erp_map": erp_map,
        "monitoring": mon, "monitored_corporate": monitored,
        "checks": all_checks, "all_checks_passed": all(c["passed"] for c in all_checks),
        "committee": COMMITTEE,
    }


# --------------------------------------------------------------------------- output

def _mix(weights):
    return "no mix meets the mandate" if not weights else " / ".join(f"{t} {w:.0f}" for t, w in weights.items())


def _round(value, digits):
    return None if value is None else round(value, digits)


def _money(value):
    return "n/a" if value is None else f"${value:,.2f}"


def _corporate_decision(corp):
    """The base-case rule result, or a loud refusal when a corporate check failed."""
    return corp["decision"] or {"action": "REFUSED -- a check failed", "reason": "the corporate model failed a check"}


def visible_output(res):
    """The frozen integrated result a grader reads without running code."""
    corp, built = res["corporate"], res["investment"]
    cases = corp["cases"]
    inv_mix = built["base"]["portfolios"].get("Constrained portfolio")
    mon = res["monitoring"]
    return {
        "statements": STATEMENTS,
        "system": "Integrated Financial Analysis System -- NVDA valuation (corporate) + foundation reserve (investment)",
        "as_of": {"corporate_price_date": corporate.MARKET["price_date"],
                  "investment_decision_date": res["inv_inputs"]["decision_date"]},
        "shared_inputs": {"equity_risk_premium_pct": res["shared"]["equity_risk_premium_pct"],
                          "corporate_risk_free_pct": round(decimal_to_pct(res["corp_inputs"]["risk_free"]), 4),
                          "investment_10y_treasury_pct": res["rates"]["DGS10"][1]},
        "cross_component_checks": [c for c in res["checks"] if not c["check"].startswith("Corporate: ")],
        "corporate": {
            "decision": corporate.DECISION,
            "price": res["corp_inputs"]["price"],
            "cost_of_equity": round(corp["base"]["cost_of_equity"], 4),
            "wacc": round(corp["base"]["wacc"], 4),
            "dcf_low_base_high_per_share": [_round(cases[k]["value_per_share"], 2) for k in ("low", "base", "high")],
            "case_actions": {k: cases[k]["action"] for k in ("low", "base", "high")},
            "rule_action_base_case": _corporate_decision(corp)["action"],
            "rule_reason": _corporate_decision(corp)["reason"],
        },
        "investment": {
            "objective_pct": round(built["base"]["mandate"]["objective"], 4),
            "cpi_inflation_pct": round(built["base"]["inflation"], 4),
            "constrained_mix_pct": dict(zip(built["base"]["tickers"], inv_mix["weights"])) if inv_mix else None,
            "expected_return_pct": round(inv_mix["expected_return"], 4) if inv_mix else None,
            "volatility_pct": round(inv_mix["volatility"], 4) if inv_mix else None,
            "erp_floor_pct": built["erp_floor"],
            "inflation_ceiling_pct": None if built["inflation_ceiling"] is None else round(built["inflation_ceiling"], 4),
            "project2_committee_action": investment.COMMITTEE_ACTION,
        },
        "hurdle": None if res["hurdle"] is None else {
            "what_passes": "investment ERP stop level -> corporate engine ERP input",
            "hurdle_erp_pct": _round(res["hurdle"]["hurdle_erp_pct"], 4),
            "reserve_grid_stop_pct": res["hurdle"].get("grid_stop_pct"),
            "nvda_value_at_hurdle_per_share": _round(res["hurdle"]["value_at_hurdle"], 2),
            "break_even_price": _round(res["hurdle"]["hurdle_price"], 2),
            "price": res["hurdle"]["price"],
            "nvda_meets_the_reserve_erp": res["hurdle"]["meets"],
            "price_change_needed_pct": _round(res["hurdle"]["price_change_needed_pct"], 2),
            "erp_offered_by_price_pct": _round(res["hurdle"]["offered_erp_pct"], 4),
        },
        "market_since_analysis": None if res.get("market") is None else {
            "note": "Valuation not re-dated: forecast, beta and rates stay as of the analysis; only the price changes.",
            "prices_source": res["market"]["meta"],
            "points": [{**r, "implied_erp_pct": _round(r["implied_erp_pct"], 4), "gap_pp": _round(r["gap_pp"], 4),
                        "change_vs_analysis_pct": _round(r["change_vs_analysis_pct"], 2),
                        "dcf_low_base_high": [_round(v, 2) for v in r["dcf_low_base_high"]]} for r in res["market"]["points"]],
            "events": res["market"]["events"],
        },
        "link": {
            "what_passes": "corporate implied ERP (from NVDA's price) -> investment engine ERP input",
            "implied_erp_pct": _round(res["link"]["implied_erp_pct"], 4),
            "solve": res["link"]["bound"] or "solved",
            "implied_cost_of_equity": _round(res["link"]["implied_cost_of_equity"], 4),
            "beta_held": res["link"]["beta_held"],
            "investment_at_implied_erp": res["link"]["investment_at_implied_erp"],
        },
        "contradiction": res["contradiction"],
        "erp_map": [{**row, "erp_pct": round(row["erp_pct"], 4),
                     "corporate_value_per_share": _round(row["corporate_value_per_share"], 2)} for row in res["erp_map"]],
        "monitoring": {"status": (mon or {}).get("status", "not run"),
                       "route": (mon or {}).get("route"), "model": (mon or {}).get("model"),
                       "filing": (mon or {}).get("filing"), "triggers": (mon or {}).get("triggers"),
                       "monitored_corporate_action": res["monitored_corporate"]},
        "committee_recommendation": res["committee"],
        "all_checks_passed": res["all_checks_passed"],
        "limitations": [
            "The implied ERP comes from one stock's price with its beta and forecast held fixed; it is evidence "
            "about NVDA's pricing, not an estimate of the market-wide ERP.",
            "The components price on different days (2026-10-14 and 2026-10-30); the shared-input check allows "
            "a 25bp gap in the 10-year Treasury.",
            "The GenAI reading covers only the facts and triggers listed in genai.py; a trigger it does not "
            "read is not monitored.",
        ] + corp_limitations(),
    }


def corp_limitations():
    return ["Corporate: forecast opens on the FY2026 balance sheet; WACC rests almost entirely on beta.",
            "Investment: expected returns are yield-based estimates; the ERP is a judgment."]


def report(res):
    """Plain-text integrated report -- display only; every number comes from run()."""
    corp, built, link = res["corporate"], res["investment"], res["link"]
    inv_mix = built["base"]["portfolios"].get("Constrained portfolio")
    lines = ["=" * 78, "CAPSTONE -- Integrated Financial Analysis System", "=" * 78, *STATEMENTS,
             f"As of: NVDA price {corporate.MARKET['price_date']}; reserve decision date {res['inv_inputs']['decision_date']}.",
             "", "CROSS-COMPONENT CHECKS (a shared-input failure stops the run)"]
    lines += [f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['check']}: {c['detail']}"
              for c in res["checks"] if not c["check"].startswith("Corporate: ")]
    cases = corp["cases"]
    lines += ["", f"CORPORATE (NVDA), ERP {res['shared']['equity_risk_premium_pct']:.2f}%",
              f"  Price ${res['corp_inputs']['price']:,.2f}; cost of equity {corp['base']['cost_of_equity']:.2%}; "
              f"WACC {corp['base']['wacc']:.2%}",
              "  DCF low / base / high: " + " / ".join(_money(cases[k]["value_per_share"]) for k in ("low", "base", "high")),
              f"  Rule gives: {_corporate_decision(corp)['action']} -- {_corporate_decision(corp)['reason']}",
              "", f"INVESTMENT (foundation reserve), ERP {res['inv_inputs']['erp']:.2f}%",
              f"  Objective {built['base']['mandate']['objective']:.2f}% (CPI {built['base']['inflation']:.2f}% + "
              f"{res['inv_inputs']['real_return_target']:.1f}%)",
              "  Constrained mix: " + (_mix(dict(zip(built['base']['tickers'], inv_mix['weights']))) +
                                       f", expected {inv_mix['expected_return']:.2f}%, volatility {inv_mix['volatility']:.2f}%"
                                       if inv_mix else "no mix meets the mandate"),
              f"  Stop levels: ERP below {investment.pct(built['erp_floor'])}; CPI above {investment.pct(built['inflation_ceiling'])}",
              "", "HURDLE -- investment output passed to the corporate engine"]
    lines += hurdle_lines(res["hurdle"])
    lines += ["", "MARKET SINCE THE ANALYSIS (after the as-of date; the valuation is not re-dated)"]
    lines += market_lines(res.get("market"))
    lines += ["", "REVERSE LINK -- corporate output passed to the investment engine"]
    if link["implied_erp_pct"] is not None:
        at = link["investment_at_implied_erp"]
        lines += [f"  ERP implied by NVDA's price (beta {link['beta_held']:.3f} held): {link['implied_erp_pct']:.2f}% "
                  f"-> cost of equity {link['implied_cost_of_equity']:.2%}",
                  f"  Reserve at that ERP: {_mix(at['weights_pct'])}"]
    elif link["bound"] == "below":
        lines += ["  Even a near-zero ERP values NVDA below its price: no positive ERP reconciles the two.",
                  f"  Reserve at a near-zero ERP: {_mix(link['investment_at_implied_erp']['weights_pct'])}"]
    else:
        lines.append(f"  Implied ERP not solved ({link['bound']}).")
    lines += ["", f"CONTRADICTION: {'FLAGGED' if res['contradiction']['flagged'] else 'none'} -- {res['contradiction']['text']}",
              "", "ERP MAP (both decisions at each ERP)"]
    for row in res["erp_map"]:
        lines.append(f"  ERP {row['erp_pct']:5.2f}% ({row['label']}): NVDA value {_money(row['corporate_value_per_share'])} "
                     f"-> {row['corporate_action']} | reserve: {_mix(row['investment_weights_pct'])}")
    mon = res["monitoring"] or {}
    lines += ["", f"MONITORING (GenAI reading of the latest 10-Q): {mon.get('status', 'not run')}"]
    for t in mon.get("triggers") or []:
        lines.append(f"  [{t['status'].upper():<12}] {t['name']}: {t['detail']}")
    if res["monitored_corporate"]:
        m = res["monitored_corporate"]
        lines.append(f"  Corporate rule with verified 10-Q facts: {m['action']}"
                     + ("  ** ESCALATE: rerun the valuation before acting **" if m["escalate"] else ""))
    c = res["committee"]
    lines += ["", "COMMITTEE RECOMMENDATION (Drew's; docs/decision-memo.md)",
              f"  Action: {c['action'] or 'not yet recorded'}",
              f"  System for decision use: {c['system_verdict'] or 'not yet recorded'}",
              f"  Committee ask: {c['committee_ask'] or 'not yet recorded'}",
              "", f"All checks passed: {res['all_checks_passed']}"]
    return "\n".join(lines)


def hurdle_lines(h):
    """The hurdle in plain words (report and app)."""
    if h is None:
        return ["  The reserve has no passing mix at any ERP on its 3-7% grid, so there is no hurdle to test NVDA against."]
    if h.get("breakeven_bound") == "at_or_below":
        lines = ["  The reserve has a passing mix even at a near-zero ERP: it needs no equity premium from NVDA."]
    elif h.get("grid_stop_pct") is not None:
        lines = [f"  The reserve needs an ERP of at least {h['hurdle_erp_pct']:.2f}% (its break-even, solved exactly; "
                 f"Project 2's 0.05-point grid stop level is {h['grid_stop_pct']:.2f}%)."]
    else:
        lines = [f"  The reserve needs an ERP of at least {h['hurdle_erp_pct']:.2f}%."]
    if h["meets"] is None:
        return lines + ["  The corporate model refused to value NVDA at that ERP; the hurdle was not tested."]
    lines.append(f"  NVDA's DCF value at that ERP: {_money(h['value_at_hurdle'])} per share at today's price "
                 f"{_money(h['price'])}; break-even price {_money(h['hurdle_price'])}.")
    top = decimal_to_pct(ERP_SEARCH[1])
    offered = (f"{h['offered_erp_pct']:.2f}%" if h["offered_erp_pct"] is not None
               else "less than any positive ERP" if h["offered_bound"] == "below"
               else f"more than {top:.0f}%" if h["offered_bound"] == "above" else "an ERP that was not solved")
    if h["meets"]:
        lines.append(f"  NVDA MEETS the reserve's ERP: the price offers {offered}; it could rise "
                     f"{h['price_change_needed_pct']:.1f}% to {_money(h['hurdle_price'])} and still meet it.")
    else:
        lines.append(f"  NVDA DOES NOT MEET the reserve's ERP: the price offers {offered}; it would have to fall "
                     f"{-h['price_change_needed_pct']:.1f}% to {_money(h['hurdle_price'])}.")
    return lines


def freeze(res):
    if not res["all_checks_passed"]:
        raise SystemExit("Refusing to freeze: a check failed.")
    suites = [(ROOT / "corporate", "test_project"), (ROOT / "investment", "test_project"),
              (ROOT, "test_integration"), (ROOT, "test_genai"), (ROOT, "test_ui")]
    for folder, suite in suites:
        if subprocess.run([sys.executable, "-m", "unittest", suite, "-q"], cwd=folder).returncode != 0:
            raise SystemExit(f"Refusing to freeze: {suite} in {folder.name} failed.")
    OUTPUT.mkdir(exist_ok=True)
    FROZEN.write_text(json.dumps(visible_output(res), indent=2, default=str) + "\n", encoding="utf-8")
    REPORT.write_text(report(res) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- command line

def _parse_corporate_value(key, text, base):
    """Parse a corporate --set value by the type of its base value."""
    if text == "None":
        return None
    if isinstance(base[key], bool):
        if text not in ("True", "False"):
            raise ValueError(f"corp.{key} must be True or False")
        return text == "True"
    if key == "inject_fault":
        return text
    return float(text)


def parse_sets(sets):
    """--set shared.KEY=V | corp.KEY=V | inv.KEY=V  ->  (shared, corp_overrides, inv_overrides)."""
    shared, corp, inv = {}, {}, {}
    for item in sets:
        if "=" not in item or "." not in item.split("=", 1)[0]:
            raise SystemExit(f"Use prefix.key=value, e.g. inv.vol_cap=9 (got {item!r}).")
        target, value = item.split("=", 1)
        prefix, key = target.split(".", 1)
        try:
            if prefix == "shared":
                if key not in SHARED:
                    raise SystemExit(f"Unknown shared input {key}. Choose from: {', '.join(SHARED)}")
                shared[key] = float(value)
            elif prefix == "corp":
                base = corporate.base_inputs()
                if key not in base or isinstance(base[key], list):
                    raise SystemExit(f"corp.{key} is not a scalar corporate input.")
                corp[key] = _parse_corporate_value(key, value, base)
            elif prefix == "inv":
                inv.update(investment.parse_overrides([f"{key}={value}"]))
            else:
                raise SystemExit(f"Unknown prefix {prefix!r}: use shared., corp. or inv.")
        except ValueError as error:
            raise SystemExit(f"Could not read --set {item}: {error}")
    return shared, corp, inv


def main(argv=None):
    sys.stdout.reconfigure(errors="replace")   # filing text can hold characters a Windows console cannot print
    parser = argparse.ArgumentParser(description="Capstone integrated run.")
    parser.add_argument("--set", action="append", default=[], metavar="PREFIX.KEY=VALUE",
                        help="one changed input, e.g. inv.vol_cap=9 (repeatable; never frozen)")
    parser.add_argument("--freeze", action="store_true", help="run every test, then write output/")
    opts = parser.parse_args(sys.argv[1:] if argv is None else argv)   # unknown arguments are refused
    sets = opts.set
    if opts.freeze and sets:
        raise SystemExit("Refusing to freeze a changed-input run; freeze the base only.")
    shared, corp, inv = parse_sets(sets)
    try:
        res = run(shared, corp, inv)
    except SharedInputError as error:
        raise SystemExit(f"Integrated run refused: {error}")
    print(report(res))
    if sets:
        print("\nChanged inputs: " + ", ".join(sets) + " -- not the frozen result.")
    if opts.freeze:
        freeze(res)
        print(f"\nFroze {FROZEN.relative_to(ROOT)} and {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
