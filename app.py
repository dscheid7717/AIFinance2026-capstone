"""Capstone app: one Streamlit app, three pages.

Run from the capstone folder:   streamlit run app.py

  Committee        the integrated view (this file): the hurdle verdict, both decisions, the evidence
                   behind them, what would change the view, and the checks
  NVDA valuation   Project 1's NVDA valuation page (corporate/app.py)
  Reserve          Project 2's foundation-reserve page (investment/app.py)
  Ask the analysis the guarded committee-analyst agent (agent_page.py)

The app computes no finance itself. Every number comes from integration.run(), which calls the two
component engines; the frozen copy is output/integrated_visible_output.json. ui.py holds the design
system (display only). A few display values are plain arithmetic on returned fields (the gap between
two ERPs in percentage points, price divided by DCF value); each is labelled where it is shown.
"""

import json

import streamlit as st

import genai
import integration
import ui

st.set_page_config(page_title="Committee · Capstone", layout="wide")
ui.inject()

BASE_ERP = integration.SHARED["equity_risk_premium_pct"]


@st.cache_data(show_spinner="Running both engines…")
def _run(erp_pct, monitoring_stamp):
    # monitoring_stamp is only a cache key: a new GenAI reading or filing reruns the integration.
    return integration.run({"equity_risk_premium_pct": erp_pct}, extras=True)


def _reset_erp():
    st.session_state["erp_whatif"] = BASE_ERP


def _monitoring_state(mon, rejected_runs):
    """(status, pill text, basis) for the 10-Q row of the decision ledger."""
    status = (mon or {}).get("status", "not run")
    guard_line = f"Guard: {rejected_runs} earlier run{'s' if rejected_runs != 1 else ''} rejected, latest accepted." \
        if rejected_runs else "Guard accepted the latest reading."
    if status == "accepted":
        trig = mon.get("triggers") or []
        breached = [t for t in trig if t["status"] == "breached"]
        weakened = [t for t in trig if t["status"] == "weakened"]
        names = "; ".join(t["name"] for t in breached or weakened)
        if breached:
            return "fail", f"BREACHED ({len(breached)})", f"Breached: {names}. {guard_line}"
        if weakened:
            return "warn", f"WEAKENED ({len(weakened)})", f"Weakened: {names}. {guard_line}"
        return "pass", "HOLDS", f"Every trigger holds. {guard_line}"
    if status in ("rejected", "stale", "unverifiable"):
        return ("fail" if status == "rejected" else "warn"), status.upper(), \
            "; ".join((mon.get("guard") or {}).get("errors", [])) or "The saved reading changes nothing."
    return "info", "NOT RUN", "No 10-Q reading yet. Run python genai.py --fetch, then --run."


def committee_page():
    # ------------------------------------------------------------------ sidebar: what-if only
    st.sidebar.markdown("**What-if**")
    st.sidebar.button("Reset to base", on_click=_reset_erp, width="stretch")
    st.session_state.setdefault("erp_whatif", BASE_ERP)
    erp = st.sidebar.slider("Shared ERP, both engines (%)", 3.0, 7.0, step=0.05, key="erp_whatif",
                            help="One judgment used by both engines. Base 5.00%.")
    st.sidebar.caption("Moves the shared equity risk premium for this page only. The NVDA valuation and "
                       "Reserve pages have their own what-if controls and start from the base inputs.")

    stamp = tuple(f.stat().st_mtime if f.exists() else 0 for f in (genai.RECORD, genai.FILING_TEXT, genai.FILING_META,
                                                          integration.market.PRICES, integration.market.EVENTS,
                                                          integration.market.MARKET_ERP))
    try:
        res = _run(erp, stamp)
    except integration.SharedInputError as error:
        ui.alert("fail", "Integrated run refused", str(error))
        st.stop()

    corp, built, link, h = res["corporate"], res["investment"], res["link"], res["hurdle"]
    cases = corp["cases"]
    decision = integration._corporate_decision(corp)
    inv_mix = built["base"]["portfolios"].get("Constrained portfolio")
    tickers = built["base"]["tickers"]
    mon = res["monitoring"] or {}
    filing = mon.get("filing") or {}
    price = res["corp_inputs"]["price"]
    price_date = ui.fmt_date(integration.corporate.MARKET["price_date"])
    decision_date = ui.fmt_date(res["inv_inputs"]["decision_date"])

    # ------------------------------------------------------------------ 1. masthead
    meta = [("NVDA price", price_date), ("Reserve decision date", decision_date)]
    if filing.get("filed"):
        meta.append(("10-Q filed", ui.fmt_date(filing["filed"])))
    meta.append(("Shared ERP", ui.fmt_pct(erp)))
    if res.get("market"):
        last = res["market"]["points"][-1]
        meta.append(("Latest close", f"{ui.fmt_money(last['close'])} on {ui.fmt_date(last['date'])}"))
    ui.masthead("Investment committee", "Committee",
                "NVIDIA initiation and the foundation reserve, tested against one shared equity risk premium.",
                meta, integration.STATEMENTS)
    if erp != BASE_ERP:
        ui.whatif_banner([f"Shared ERP {ui.fmt_pct(BASE_ERP)} → {ui.fmt_pct(erp)}", "both engines rerun"])

    # ------------------------------------------------------------------ 2. hurdle verdict
    if h is None or h["meets"] is None:
        ui.verdict_banner("Hurdle verdict · NVDA vs the reserve's ERP", "Hurdle not computed",
                          " ".join(integration.hurdle_lines(h)).strip(), "NOT COMPUTED", "info")
    else:
        offered = h["offered_erp_pct"]
        gap = None if offered is None else offered - h["hurdle_erp_pct"]   # display arithmetic: pp between two ERPs
        offered_txt = ui.fmt_pct(offered) if offered is not None else "less than any positive ERP"
        if h["meets"]:
            headline = (f"NVDA meets the reserve's {ui.fmt_pct(h['hurdle_erp_pct'])} equity risk premium "
                        f"at {ui.fmt_money(price)}.")
            sub = (f"Its price implies {offered_txt}. It stays within the hurdle up to {ui.fmt_money(h['hurdle_price'])}, "
                   f"{ui.fmt_delta(h['price_change_needed_pct'])} from today's price.")
        else:
            headline = (f"NVDA does not meet the reserve's {ui.fmt_pct(h['hurdle_erp_pct'])} equity risk premium "
                        f"at {ui.fmt_money(price)}.")
            short = f", {ui.fmt_pp(gap).lstrip(ui.MINUS)} short" if gap is not None else ""
            sub = (f"Its price implies {offered_txt}{short}. It would meet the hurdle at "
                   f"{ui.fmt_money(h['hurdle_price'])} or below, {ui.fmt_delta(h['price_change_needed_pct'])} "
                   f"from today's price.")
        ui.verdict_banner("Hurdle verdict · NVDA vs the reserve's ERP", headline, sub,
                          "MEETS" if h["meets"] else "DOES NOT MEET", "pass" if h["meets"] else "fail")

    # ------------------------------------------------------------------ 3. decision ledger
    rejected_runs = len(list(integration.OUTPUT.glob("genai_run*_rejected_*.json")))
    mon_status, mon_pill, mon_basis = _monitoring_state(mon, rejected_runs)
    action = decision["action"]
    action_status = "pass" if action == "INITIATE" else "fail" if action.startswith(("DO NOT", "REFUSED")) else "neutral"
    flag = res["contradiction"]
    if link["implied_erp_pct"] is not None and built["erp_floor"] is not None:
        flag_basis = (f"NVDA's price implies {ui.fmt_pct(link['implied_erp_pct'])}; at that ERP the reserve "
                      + ("has no passing mix" if not link["investment_at_implied_erp"]["feasible"] else "still has a passing mix")
                      + f" (it needs at least {ui.fmt_pct(h['hurdle_erp_pct'] if h else built['erp_floor'])}).")
    else:
        flag_basis = flag["text"]
    rows = [
        {"item": "NVDA initiation", "status": action_status, "pill_text": action,
         "basis": ui.sentence(decision["reason"]) + ".", "source": "Corporate engine, base case"},
        {"item": "Reserve allocation", "status": "pass" if inv_mix else "fail",
         "pill_text": "MEETS MANDATE" if inv_mix else "NO MIX",
         "basis": (" / ".join(f"{t} {w:.0f}" for t, w in zip(tickers, inv_mix["weights"]))
                   + f"; expected {ui.fmt_pct(inv_mix['expected_return'])} vs objective "
                     f"{ui.fmt_pct(built['base']['mandate']['objective'])}; volatility "
                     f"{ui.fmt_pct(inv_mix['volatility'])} vs {ui.fmt_pct(built['base']['mandate']['vol_cap'], 1)} cap")
         if inv_mix else "No mix meets the mandate at this ERP.",
         "source": "Investment engine"},
        {"item": "Cross-component contradiction", "status": "warn" if flag["flagged"] else "pass",
         "pill_text": "FLAGGED" if flag["flagged"] else "NONE", "basis": flag_basis, "source": "Integration"},
        *([{"item": "Market since the analysis", "status": "warn" if res["market"]["points"][-1]["change_vs_analysis_pct"] < -10 else "neutral",
             "pill_text": ui.fmt_delta(res["market"]["points"][-1]["change_vs_analysis_pct"]),
             "basis": f"Close {ui.fmt_money(res['market']['points'][-1]['close'])} on {ui.fmt_date(res['market']['points'][-1]['date'])}"
                      f" (low {ui.fmt_money(res['market']['points'][1]['close'])} on {ui.fmt_date(res['market']['points'][1]['date'])}). "
                      f"At the latest close the price implies {ui.fmt_pct(res['market']['points'][-1]['implied_erp_pct'])}: "
                      + ("still short of" if not res["market"]["points"][-1]["meets_reserve_erp"] else "now meets")
                      + f" the reserve's {ui.fmt_pct(res['market']['hurdle_erp_pct'])}.",
             "source": "Yahoo Finance; same engines"}] if res.get("market") else []),
        *([{"item": "Market-wide ERP (independent source)",
             "status": "warn" if not res["market_erp"]["reserve_feasible"] else "pass",
             "pill_text": ui.fmt_pct(res["market_erp"]["erp_pct"]),
             "basis": f"Damodaran's implied ERP for the S&P 500 on {ui.fmt_date(res['market_erp']['date'])}; "
                      f"{len(res['market_erp']['methods_below_breakeven'])} of {res['market_erp']['methods_count']} of his "
                      f"methods are below the reserve's {ui.fmt_pct(h['hurdle_erp_pct'])}. At {ui.fmt_pct(res['market_erp']['erp_pct'])} "
                      + ("the reserve has no passing mix." if not res["market_erp"]["reserve_feasible"] else "the reserve still has a mix."),
             "source": "Damodaran workbook, saved"}] if res.get("market_erp") and h else []),
        {"item": "10-Q monitoring", "status": mon_status, "pill_text": mon_pill, "basis": mon_basis,
         "source": "10-Q, GenAI, guard-verified" if mon.get("status") == "accepted" else "genai.py"},
    ]
    with ui.panel("ledger", "Decision ledger", "Where each decision stands at the shared ERP"):
        ui.ledger(rows)

    # ------------------------------------------------------------------ 4. committee ask
    rec = res["committee"]
    with ui.panel("ask", "Committee recommendation", "Drew Scheiderer's, from docs/decision-memo.md"):
        if rec["action"]:
            ui.kv([("Action", rec["action"]), ("System for decision use", rec["system_verdict"]),
                   ("Committee ask", rec["committee_ask"])])
        else:
            ui.paragraph("Recommendation not yet recorded. It is written in docs/decision-memo.md and "
                         "entered in integration.COMMITTEE.", muted=True)

    # ------------------------------------------------------------------ 5. tear-sheet strip
    base_value = cases["base"]["value_per_share"]
    cells = [{"label": "Price", "value": ui.fmt_money(price), "note": price_date},
             {"label": "DCF value, base", "value": ui.fmt_money(base_value),
              "note": f"low {ui.fmt_money(cases['low']['value_per_share'], 0)} · high {ui.fmt_money(cases['high']['value_per_share'], 0)}"},
             {"label": "Price / DCF base", "value": ui.fmt_ratio(price / base_value) if base_value else ui.DASH}]
    if h and h["meets"] is not None:
        gap = None if h["offered_erp_pct"] is None else h["offered_erp_pct"] - h["hurdle_erp_pct"]
        cells += [{"label": "Implied ERP", "value": ui.fmt_pct(h["offered_erp_pct"]), "note": f"at {ui.fmt_money(price)}"},
                  {"label": "Required ERP", "value": ui.fmt_pct(h["hurdle_erp_pct"]), "note": "reserve break-even"},
                  {"label": "Gap", "value": ui.fmt_pp(gap), "status": "pass" if h["meets"] else "fail",
                   "note": "implied − required"},
                  {"label": "Break-even price", "value": ui.fmt_money(h["hurdle_price"]),
                   "note": f"{ui.fmt_delta(h['price_change_needed_pct'])} vs price"}]
    ui.strip(cells)

    # ------------------------------------------------------------------ 5b. since the analysis date
    mkt = res.get("market")
    if mkt:
        pts = {r["point"]: r for r in mkt["points"]}
        latest, low = pts["latest"], pts["low"]
        verdict_same = all(not r["meets_reserve_erp"] for r in mkt["points"]) or all(r["meets_reserve_erp"] for r in mkt["points"])
        ui.section("Since the analysis date")
        title = (f"A {abs(latest['change_vs_analysis_pct']):.0f}% fall since {ui.fmt_date(pts['analysis']['date'])} "
                 if latest["change_vs_analysis_pct"] < 0 else
                 f"A {latest['change_vs_analysis_pct']:.0f}% rise since {ui.fmt_date(pts['analysis']['date'])} ")
        title += (f"leaves the verdict unchanged: the price now implies {ui.fmt_pct(latest['implied_erp_pct'])}, "
                  f"still {'below' if not latest['meets_reserve_erp'] else 'above'} the reserve's {ui.fmt_pct(mkt['hurdle_erp_pct'])}"
                  if verdict_same else "changes the hurdle verdict")
        with ui.panel("market", title, "NVDA daily close, USD; the valuation itself is not re-dated",
                      source="Yahoo Finance · SEC 8-K"):
            low_dcf, _, high_dcf = latest["dcf_low_base_high"]
            labels = {"analysis": f"{ui.fmt_money(pts['analysis']['close'])}", "low": f"Low {ui.fmt_money(low['close'])}",
                      "latest": f"{ui.fmt_money(latest['close'])}"}
            ui.chart(ui.price_history_chart(mkt["prices"], pts["analysis"]["date"], low_dcf, high_dcf, mkt["break_even_price"],
                                            [{"date": r["date"], "close": r["close"], "label": labels[r["point"]]} for r in mkt["points"]],
                                            mkt["events"]))
            ro = res.get("rolling")
            if ro and ro["closest"]:
                ui.section("Implied ERP at every close")
                anchor = res.get("market_erp")
                steps = ([{"date": anchor["date"], "erp_pct": anchor["erp_pct"]}]
                         + [{"date": l["date"], "erp_pct": l["erp_pct"], "later": True} for l in anchor["later"]]) if anchor else []
                ui.chart(ui.rolling_erp_chart(ro["rows"], mkt["hurdle_erp_pct"], steps, mkt["events"]))
                c = ro["closest"]
                ui.note(f"{ro['days']} closes since {ui.fmt_date(ro['start'])}; the price met the reserve's ERP on "
                        f"{ro['days_meeting']}. Closest: {ui.fmt_pct(c['implied_erp_pct'])} on {ui.fmt_date(c['date'])} at "
                        f"{ui.fmt_money(c['close'])}, identified after the fact. Price-only: forecast, beta and rates held as "
                        "of the analysis date. Slate steps: Damodaran's market-wide ERP by month (dashed after the as-of date).")
            names = {"analysis": "Analysis date", "low": "Lowest close since", "latest": "Latest close"}
            ui.table([{"key": "point", "label": "Point", "align": "left"}, {"key": "date", "label": "Date"},
                      {"key": "close", "label": "Close, USD"}, {"key": "chg", "label": "vs analysis"},
                      {"key": "erp", "label": "Implied ERP"},
                      {"key": "meets", "label": f"Meets {ui.fmt_pct(mkt['hurdle_erp_pct'])}?", "align": "left", "kind": "pill"},
                      {"key": "rule", "label": "NVDA rule", "align": "left"},
                      {"key": "dcf", "label": "vs DCF high case", "align": "left"}],
                     [{"point": names[r["point"]], "date": ui.fmt_date(r["date"]), "close": ui.fmt_money(r["close"]),
                       "chg": ui.DASH if r["point"] == "analysis" else ui.fmt_delta(r["change_vs_analysis_pct"]),
                       "erp": ui.fmt_pct(r["implied_erp_pct"]),
                       "meets": ("pass", "YES") if r["meets_reserve_erp"] else ("fail", "NO"),
                       "rule": r["rule_action"],
                       "dcf": ("above " if r["close"] > r["dcf_low_base_high"][2] else "at or below ")
                              + ui.fmt_money(r["dcf_low_base_high"][2])} for r in mkt["points"]],
                     highlight={2})
            ev_html = ui.table_html([{"key": "date", "label": "Filed", "align": "left"},
                                     {"key": "event", "label": "SEC filing", "align": "left"},
                                     {"key": "detail", "label": "What it says", "align": "left", "kind": "wrap"},
                                     {"key": "src", "label": "Source", "align": "left", "kind": "html"}],
                                    [{"date": ui.fmt_date(e["date"]), "event": e["label"], "detail": e["detail"],
                                      "src": f'<a href="{ui.esc(e["url"])}" target="_blank">{ui.esc(e["form"])}</a>'
                                             f'<div class="ui-note">{ui.esc(e["accession"])}</div>'} for e in mkt["events"]])
            st.html(f'<div class="ui">{ev_html}</div>')
            src = mkt["meta"]
            ui.note(f"Prices: {src.get('source', 'saved file')}, unadjusted closes, fetched {ui.fmt_date(src.get('fetched_utc'))}. "
                    "Only the price changes here: the forecast, beta, risk-free rate and balance sheet stay as of the "
                    "analysis, so this isolates what the market move alone does. The filings record what happened; "
                    "they do not show why the price moved on any given day.")

    # ------------------------------------------------------------------ 6. why: value curve + hurdle bar
    ui.section("Why")
    if h and h["meets"] is not None:
        left, right = st.columns([3, 2], gap="small")
        with left:
            with ui.panel("curve", "NVDA's DCF value falls below its price at any ERP above "
                                   + (ui.fmt_pct(h["offered_erp_pct"]) if h["offered_erp_pct"] is not None else "zero"),
                          "DCF value per share, USD, against the equity risk premium (%)", source="Corporate engine"):
                ui.chart(ui.value_curve_chart(res["value_curve"], price, h["hurdle_erp_pct"], h["value_at_hurdle"],
                                              h["offered_erp_pct"]))
                ui.note(f"Source: corporate DCF engine; NVDA close {price_date}. Beta "
                        f"{link['beta_held']:.3f} and the forecast held at the base case.")
        with right:
            with ui.panel("hurdle", f"The price pays {ui.fmt_pct(h['offered_erp_pct'])}; "
                                    f"the reserve needs {ui.fmt_pct(h['hurdle_erp_pct'])}",
                          "Equity risk premium, %", source="Both engines"):
                ui.hurdle_line(h["offered_erp_pct"], h["hurdle_erp_pct"])
                ui.note("The reserve's break-even: the lowest ERP at which a mix still meets the mandate, solved "
                        f"exactly (Project 2's 0.05-point grid rounds it up to {ui.fmt_pct(h.get('grid_stop_pct'))}). "
                        "NVDA meets the hurdle only if its price pays at least that.")
                ui.kv([("Price test", f"{ui.fmt_money(price)} vs {ui.fmt_money(h['hurdle_price'])} break-even price"),
                       ("ERP test", f"{ui.fmt_pct(h['offered_erp_pct'])} vs {ui.fmt_pct(h['hurdle_erp_pct'])} required"),
                       ("Both agree", "yes" if integration.hurdle_agrees(h) else "NO: see checks")])

    # ------------------------------------------------------------------ 6b. independent ERP source
    me = res.get("market_erp")
    if me and h and h["meets"] is not None:
        below = len(me["methods_below_breakeven"])
        title = (f"The market as a whole was priced {'below' if me['erp_pct'] < h['hurdle_erp_pct'] else 'above'} the reserve's "
                 f"{ui.fmt_pct(h['hurdle_erp_pct'])} on {ui.fmt_date(me['date'])}: {ui.fmt_pct(me['erp_pct'])}")
        with ui.panel("anchor", title, "Damodaran's implied equity risk premium for the S&P 500, an independent source",
                      source="Damodaran"):
            left, right = st.columns([3, 2], gap="small")
            with left:
                ui.table([{"key": "erp", "label": "ERP"}, {"key": "what", "label": "Measure", "align": "left"},
                          {"key": "nvda", "label": "NVDA value, USD"},
                          {"key": "res", "label": "Reserve", "align": "left", "kind": "pill"}],
                         [{"erp": ui.fmt_pct(me["erp_pct"]), "what": f"Market-wide, {ui.fmt_date(me['date'])} (his headline)",
                           "nvda": ui.fmt_money(me["nvda_value_per_share"]),
                           "res": ("pass", "MIX") if me["reserve_feasible"] else ("fail", "NO MIX")},
                          {"erp": ui.fmt_pct(me["rebased_pct"]["corporate_rf"]), "what": "Re-based to the corporate risk-free rate",
                           "nvda": None, "res": None},
                          {"erp": ui.fmt_pct(me["rebased_pct"]["reserve_dgs10"]), "what": "Re-based to the reserve's 10-year yield",
                           "nvda": None, "res": None},
                          {"erp": ui.fmt_pct(h["hurdle_erp_pct"]), "what": "Reserve break-even", "nvda": ui.fmt_money(h["value_at_hurdle"]),
                           "res": ("pass", "MIX")},
                          {"erp": ui.fmt_pct(h["offered_erp_pct"]), "what": "Implied by NVDA's price", "nvda": ui.fmt_money(price),
                           "res": None}], highlight={0})
            with right:
                ui.kv([("His methods", f"{ui.fmt_pct(me['range_pct'][0])} to {ui.fmt_pct(me['range_pct'][1])}"),
                       ("Below the reserve's break-even", f"{below} of {me['methods_count']}"),
                       ("Later months", ", ".join(f"{ui.fmt_pct(l['erp_pct'])} ({ui.fmt_date(l['date'])})" for l in me["later"])
                        + " · comparison only"),
                       ("Checked by the student", "yes" if me.get("verified_by_student") else "not yet")])
            ui.note(" ".join(me["caveats"]) + f" Source: {me['url']} (SHA-256 {me['file_sha256'][:12]}…).")

    # ------------------------------------------------------------------ 6c. reverse stress
    rs = res.get("reverse_stress")
    if rs and rs["at_base_beta"]["solved"]:
        b = rs["at_base_beta"]
        mult = b["fy2031_revenue"] / rs["base_fy2031_revenue"]
        with ui.panel("reverse", f"To pay the reserve's {ui.fmt_pct(rs['hurdle_erp_pct'])} at {ui.fmt_money(rs['price'])}, NVDA's "
                                 f"FY2031 revenue would need to be {mult:.1f}× the base forecast",
                      f"Reverse stress at the {ui.fmt_date(integration.corporate.MARKET['price_date'])} price: FY2031 revenue "
                      "needed (USD bn) at each beta", source="Corporate engine"):
            left, right = st.columns([3, 2], gap="small")
            with left:
                ui.chart(ui.frontier_chart(rs["frontier"], integration.corporate.BASE_INPUTS["beta"],
                                           integration.corporate.BLUME_BETA, rs["base_fy2031_revenue"] / 1e3))
            with right:
                bl = rs["at_blume_beta"]
                ui.kv([("Growth alone, own beta 2.216", f"${b['fy2031_revenue'] / 1e3:,.0f}B FY2031 revenue "
                                                         f"({ui.fmt_delta(b['growth_shift_pp'], ' pp/yr')} on FY2028E–FY2031E)"),
                       ("Growth alone, Blume beta 1.815", f"${bl['fy2031_revenue'] / 1e3:,.0f}B ({ui.fmt_delta(bl['growth_shift_pp'], ' pp/yr')})"
                        if bl["solved"] else "not reachable"),
                       ("Base forecast", f"${rs['base_fy2031_revenue'] / 1e3:,.0f}B FY2031 revenue"),
                       ("Beta alone", f"{rs['beta_alone']:.2f}, with the base forecast" if rs["beta_alone"] else "not reachable")])
                ui.note(f"One of many paths: a uniform shift to FY2028E–FY2031E growth, FY2027E held. Held fixed: "
                        f"{rs['held_fixed']}.")

    # ------------------------------------------------------------------ 7. valuation range
    valid = all(cases[k]["value_per_share"] is not None for k in ("low", "base", "high"))
    if valid:
        low, high = cases["low"]["value_per_share"], cases["high"]["value_per_share"]
        where = ("above every DCF case" if price > high else "below every DCF case" if price < low
                 else "inside the DCF range")
        points = ([{"label": f"Value at reserve ERP ({ui.fmt_pct(h['hurdle_erp_pct'])})", "value": h["value_at_hurdle"]}]
                  if h and h["value_at_hurdle"] is not None else [])
        with ui.panel("range", f"The price sits {where}",
                      "DCF value per share, USD: low, base and high cases", source="Corporate engine"):
            ui.chart(ui.range_bar_chart([{"label": "DCF low – high", "low": low, "high": high, "base": base_value}],
                                        points, price, None))
            ui.note(f"Dashed line: price {ui.fmt_money(price)} ({price_date}). Blue dot: NVDA's DCF value at the "
                    "reserve's break-even ERP. Cases from the corporate engine at the shared ERP.")

    # ------------------------------------------------------------------ 8. reserve fit
    with ui.panel("reserve", "Reserve fit at the shared ERP" if inv_mix else "No reserve mix meets the mandate",
                  "BIL / IEF / LQD / VT against CPI + 4% and a 10% volatility cap", source="Investment engine"):
        if inv_mix:
            ui.weight_bar(dict(zip(tickers, inv_mix["weights"])))
            m = built["base"]["mandate"]
            ui.bullet("Expected return vs objective", inv_mix["expected_return"], m["objective"], better="higher",
                      domain=(0, max(inv_mix["expected_return"], m["objective"]) * 1.3), target_label="objective")
            ui.bullet("Volatility vs cap", inv_mix["volatility"], m["vol_cap"], better="lower",
                      domain=(0, max(inv_mix["volatility"], m["vol_cap"]) * 1.3), target_label="cap")
        else:
            ui.paragraph("At this ERP no BIL / IEF / LQD / VT mix meets the mandate.", muted=True)
        ui.note(f"Stop levels: ERP below {integration.investment.pct(built['erp_floor'])}; CPI above "
                f"{integration.investment.pct(built['inflation_ceiling'])}. Objective = CPI "
                f"{ui.fmt_pct(built['base']['inflation'])} + {res['inv_inputs']['real_return_target']:.1f}%.")

    # ------------------------------------------------------------------ 9. reverse link + ERP map
    with ui.panel("map", "Both decisions at each ERP that matters",
                  "The shared ERP, the reserve's stop level and the ERP NVDA's price implies", source="Integration"):
        if link["implied_erp_pct"] is not None:
            at = link["investment_at_implied_erp"]
            ui.paragraph(f"Reverse link: passing NVDA's implied {ui.fmt_pct(link['implied_erp_pct'])} into the reserve "
                         "engine leaves " + ("no mix that meets the mandate." if not at["feasible"] else
                                             " / ".join(f"{t} {w:.0f}" for t, w in at["weights_pct"].items()) + "."))
        map_rows = [{"erp": ui.fmt_pct(r["erp_pct"]), "point": r["label"],
                     "value": ui.fmt_money(r["corporate_value_per_share"]), "rule": r["corporate_action"],
                     "mix": " / ".join(f"{w:.0f}" for w in r["investment_weights_pct"].values())
                     if r["investment_weights_pct"] else "no mix"} for r in res["erp_map"]]
        ui.table([{"key": "erp", "label": "ERP"}, {"key": "point", "label": "Point", "align": "left"},
                  {"key": "value", "label": "NVDA value, USD"}, {"key": "rule", "label": "NVDA rule", "align": "left"},
                  {"key": "mix", "label": "Reserve BIL / IEF / LQD / VT"}],
                 map_rows, highlight={i for i, r in enumerate(res["erp_map"]) if r["label"] == "shared ERP"})

    # ------------------------------------------------------------------ 10. what would change the view
    trig_rows = []
    if h and h["meets"] is not None:
        trig_rows.append({"cond": "NVDA price at or below its break-even price at the reserve's ERP",
                          "state": ("pass", "MET") if h["meets"] else ("fail", "NOT MET"),
                          "detail": f"{ui.fmt_money(price)} vs {ui.fmt_money(h['hurdle_price'])} "
                                    f"({ui.fmt_delta(h['price_change_needed_pct'])})", "source": "Market, both engines"})
    if built["erp_floor"] is not None:
        ok = erp >= built["erp_floor"]
        trig_rows.append({"cond": "Shared ERP at or above the reserve's stop level (Project 2, 0.05 grid)",
                          "state": ("pass", "HOLDS") if ok else ("fail", "BREACHED"),
                          "detail": f"{ui.fmt_pct(erp)} vs {ui.fmt_pct(built['erp_floor'])}", "source": "Investment engine"})
    if built["inflation_ceiling"] is not None:
        ok = built["base"]["inflation"] <= built["inflation_ceiling"]
        trig_rows.append({"cond": "CPI inflation at or below the reserve's ceiling",
                          "state": ("pass", "HOLDS") if ok else ("fail", "BREACHED"),
                          "detail": f"{ui.fmt_pct(built['base']['inflation'])} vs {ui.fmt_pct(built['inflation_ceiling'])}",
                          "source": "ALFRED CPI vintage"})
    for t in mon.get("triggers") or []:
        st_map = {"holds": "pass", "weakened": "warn", "breached": "fail"}
        trig_rows.append({"cond": t["name"], "state": (st_map.get(t["status"], "info"), t["status"].upper()),
                          "detail": t["detail"], "source": "10-Q, GenAI, guard-verified"})
    with ui.panel("triggers", "What would change the view", "Reversal triggers and where each one stands"):
        ui.table([{"key": "cond", "label": "Condition", "align": "left"},
                  {"key": "state", "label": "State", "align": "left", "kind": "pill"},
                  {"key": "detail", "label": "Reading", "align": "left", "kind": "wrap"},
                  {"key": "source", "label": "Source", "align": "left", "kind": "src"}], trig_rows)
        if mon.get("triggers"):
            ui.note(f"10-Q reading: route {mon.get('route')} · model {mon.get('model')} · "
                    f"{filing.get('form', '10-Q')} period {ui.fmt_date(filing.get('period'))} · filed "
                    f"{ui.fmt_date(filing.get('filed'))} · accession {filing.get('accession', ui.DASH)}")
        m = res["monitored_corporate"]
        if m and m["escalate"]:
            ui.alert("fail", "A 10-Q trigger is breached: rerun the valuation before acting",
                     f"Corporate rule with the verified 10-Q facts: {m['action']}.")
        elif m:
            ui.note(f"Corporate rule with the verified 10-Q facts: {m['action']}.")
        elif mon.get("status") in ("rejected", "stale", "unverifiable"):
            ui.alert("warn", f"The last GenAI reading is {mon['status']} and changes nothing",
                     "; ".join((mon.get("guard") or {}).get("errors", [])))

    # ------------------------------------------------------------------ 11. checks and limitations
    shown = [c for c in res["checks"] if not c["check"].startswith("Corporate: ")]
    passed = sum(c["passed"] for c in res["checks"])
    with st.expander(f"Checks and limitations · {passed}/{len(res['checks'])} pass", icon=":material/fact_check:"):
        ui.table([{"key": "check", "label": "Cross-component check", "align": "left"},
                  {"key": "state", "label": "Result", "align": "left", "kind": "pill"},
                  {"key": "detail", "label": "Detail", "align": "left", "kind": "wrap"}],
                 [{"check": c["check"], "state": ("pass", "PASS") if c["passed"] else ("fail", "FAIL"),
                   "detail": c["detail"]} for c in shown])
        ui.note(f"All checks pass (shared and corporate): {'yes' if res['all_checks_passed'] else 'NO'}.")
        if integration.FROZEN.exists():
            frozen = json.loads(integration.FROZEN.read_text(encoding="utf-8"))
            ui.note(f"Frozen output: {integration.FROZEN.relative_to(integration.ROOT).as_posix()} "
                    f"(implied ERP {ui.fmt_pct(frozen['link']['implied_erp_pct'])}).")
        ui.section("Limitations")
        for text in integration.visible_output(res)["limitations"]:
            ui.paragraph(text, muted=True)

    # ------------------------------------------------------------------ 12. status bar
    ui.status_bar([("NVDA price", price_date, None), ("Reserve", decision_date, None),
                   ("10-Q", filing.get("accession", "not run"), None),
                   ("Guard", (mon.get("status") or "not run"), "pass" if mon.get("status") == "accepted" else "warn"),
                   ("Checks", f"{passed}/{len(res['checks'])}", "pass" if res["all_checks_passed"] else "fail")])


pages = st.navigation([
    st.Page(committee_page, title="Committee", icon=":material/gavel:", default=True),
    st.Page("corporate/app.py", title="NVDA valuation", icon=":material/query_stats:", url_path="corporate"),
    st.Page("investment/app.py", title="Reserve", icon=":material/account_balance:", url_path="investment"),
    st.Page("agent_page.py", title="Ask the analysis", icon=":material/forum:", url_path="ask"),
], position="top")
pages.run()
