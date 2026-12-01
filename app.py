"""Capstone app: one Streamlit app, three pages.

Run from the capstone folder:   streamlit run app.py

  Committee      the integrated view: both decisions, the shared ERP, the link, the contradiction,
                 the GenAI 10-Q monitoring and the committee recommendation (this file)
  Corporate      Project 1's NVDA valuation page (corporate/app.py)
  Investment     Project 2's foundation-reserve terminal (investment/app.py)

The app computes no finance itself. Every number comes from integration.run(), which calls the two
component engines; the frozen copy is output/integrated_visible_output.json.
"""

import json

import pandas as pd
import streamlit as st

import genai
import integration

st.set_page_config(page_title="Capstone -- Integrated System", layout="wide")


def _md(text):
    return str(text).replace("$", r"\$")


@st.cache_data(show_spinner="Running both engines...")
def _run(erp_pct, monitoring_stamp):
    # monitoring_stamp is only a cache key: a new GenAI reading reruns the integration.
    return integration.run({"equity_risk_premium_pct": erp_pct})


def committee_page():
    st.title("Integrated Financial Analysis System")
    st.caption("NVIDIA valuation (corporate) + foundation reserve (investment) -> one committee decision")
    for statement in integration.STATEMENTS:
        st.info(statement)

    base_erp = integration.SHARED["equity_risk_premium_pct"]
    erp = st.sidebar.slider("Shared equity risk premium (%)", 3.0, 7.0, base_erp, 0.05,
                            help="One judgment, used by both engines. Base 5.00%.")
    st.sidebar.caption("This slider moves the ERP for the integrated view only. The Corporate and Investment "
                       "pages have their own what-if controls and start from the base inputs.")
    # Cache key: a new GenAI reading or a newly fetched filing reruns the integration.
    stamp = tuple(f.stat().st_mtime if f.exists() else 0 for f in (genai.RECORD, genai.FILING_TEXT, genai.FILING_META))
    try:
        res = _run(erp, stamp)
    except integration.SharedInputError as error:
        st.error(f"Integrated run refused: {error}")
        st.stop()
    if erp != base_erp:
        st.warning(f"WHAT-IF ACTIVE: shared ERP {base_erp:.2f}% -> {erp:.2f}%. Not the frozen result.")

    corp, built, link = res["corporate"], res["investment"], res["link"]
    inv_mix = built["base"]["portfolios"].get("Constrained portfolio")
    mon = res["monitoring"] or {}
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Shared ERP", f"{erp:.2f}%")
    decision = integration._corporate_decision(corp)
    c2.metric("NVDA rule (base case)", decision["action"])
    c3.metric("Reserve", "mix passes" if inv_mix else "NO MIX",
              " / ".join(f"{w:.0f}" for w in inv_mix["weights"]) if inv_mix else None)
    c4.metric("Contradiction", "FLAGGED" if res["contradiction"]["flagged"] else "none")
    c5.metric("10-Q monitoring", mon.get("status", "not run"))

    st.subheader("Committee recommendation")
    rec = res["committee"]
    if rec["action"]:
        st.write(f"**Action:** {_md(rec['action'])}")
        st.write(f"**System for decision use:** {rec['system_verdict']}")
        st.write(f"**Committee ask:** {_md(rec['committee_ask'])}")
    else:
        st.write("Not yet recorded. The recommendation is Drew's and is written in docs/decision-memo.md.")

    left, right = st.columns(2)
    with left:
        st.subheader("Corporate: NVDA")
        cases = corp["cases"]
        st.write(_md(f"Price **${res['corp_inputs']['price']:,.2f}** ({integration.corporate.MARKET['price_date']}); "
                     f"cost of equity {corp['base']['cost_of_equity']:.2%}; WACC {corp['base']['wacc']:.2%}"))
        st.table(pd.DataFrame({"case": [cases[k]["name"] for k in ("low", "base", "high")],
                               "DCF value per share": [integration._money(cases[k]["value_per_share"]) for k in ("low", "base", "high")],
                               "rule gives": [cases[k]["action"] for k in ("low", "base", "high")]}))
        st.caption(_md(decision["reason"]))
    with right:
        st.subheader("Investment: foundation reserve")
        st.write(f"Objective **{built['base']['mandate']['objective']:.2f}%** (CPI {built['base']['inflation']:.2f}% "
                 f"+ {res['inv_inputs']['real_return_target']:.1f}%), volatility cap {built['base']['mandate']['vol_cap']:.1f}%")
        if inv_mix:
            st.table(pd.DataFrame({"fund": built["base"]["tickers"], "weight %": [f"{w:.0f}" for w in inv_mix["weights"]]}))
            st.write(f"Expected {inv_mix['expected_return']:.2f}%, volatility {inv_mix['volatility']:.2f}%")
        else:
            st.error("No mix meets the mandate at this ERP.")
        st.caption(f"Stop levels: ERP below {integration.investment.pct(built['erp_floor'])}; "
                   f"CPI above {integration.investment.pct(built['inflation_ceiling'])}")

    st.subheader("The link: corporate output -> investment input")
    if link["implied_erp_pct"] is not None:
        at = link["investment_at_implied_erp"]
        st.write(f"The ERP that makes NVDA's DCF value equal its price (beta {link['beta_held']:.3f} and the forecast "
                 f"held) is **{link['implied_erp_pct']:.2f}%**, a cost of equity of {link['implied_cost_of_equity']:.2%}. "
                 "Passed into the reserve's engine: "
                 + ("**no mix meets the mandate**." if not at["feasible"]
                    else " / ".join(f"{t} {w:.0f}" for t, w in at["weights_pct"].items()) + "."))
    (st.error if res["contradiction"]["flagged"] else st.success)(_md(res["contradiction"]["text"]))

    st.write("**ERP map:** both decisions at the shared ERP, the reserve's stop level and the market-implied ERP. "
             "At the implied ERP the DCF value equals the price by construction.")
    st.table(pd.DataFrame([{
        "ERP %": f"{row['erp_pct']:.2f}",
        "point": row["label"],
        "NVDA value": "n/a" if row["corporate_value_per_share"] is None else f"${row['corporate_value_per_share']:,.2f}",
        "NVDA rule": row["corporate_action"],
        "reserve mix (BIL/IEF/LQD/VT)": " / ".join(f"{w:.0f}" for w in row["investment_weights_pct"].values())
        if row["investment_weights_pct"] else "no mix"} for row in res["erp_map"]]))

    st.subheader("Monitoring: GenAI reading of NVIDIA's latest 10-Q")
    if mon.get("triggers"):
        filing = mon.get("filing") or {}
        st.write(f"Route **{mon.get('route')}**, model **{mon.get('model')}**, filing {filing.get('form')} for "
                 f"{filing.get('period')} (filed {filing.get('filed')}). Every quote and number passed the guard.")
        st.table(pd.DataFrame([{"trigger": t["name"], "status": t["status"].upper(), "detail": _md(t["detail"])}
                               for t in mon["triggers"]]))
        m = res["monitored_corporate"]
        if m:
            text = f"Corporate rule with the verified 10-Q facts: **{m['action']}**"
            (st.error if m["escalate"] else st.write)(
                text + (" -- a trigger is breached: rerun the valuation before acting." if m["escalate"] else ""))
    elif mon.get("status") in ("rejected", "stale", "unverifiable"):
        st.error(f"The last GenAI reading is {mon['status'].upper()} and changes nothing: "
                 + "; ".join(mon.get("guard", {}).get("errors", [])))
    else:
        st.write(f"Status: {mon.get('status', 'not run')}. Run `python genai.py --fetch` then `python genai.py --run` "
                 "(or the manual protocol) to add it.")

    with st.expander("Shared-input checks and limitations"):
        st.table(pd.DataFrame([c for c in res["checks"] if not c["check"].startswith("Corporate: ")]))
        st.write(f"All checks passed (shared + corporate): **{res['all_checks_passed']}**")
        if integration.FROZEN.exists():
            frozen = json.loads(integration.FROZEN.read_text(encoding="utf-8"))
            st.caption(f"Frozen output: {integration.FROZEN.relative_to(integration.ROOT)} "
                       f"(implied ERP {frozen['link']['implied_erp_pct']}%).")
        st.write("Limitations: the implied ERP comes from one stock's price with beta and forecast held fixed, so it is "
                 "evidence about NVDA's pricing, not the market-wide ERP. The two components price on different days "
                 "(2026-10-14 and 2026-10-30).")


pages = st.navigation([
    st.Page(committee_page, title="Committee", icon=":material/gavel:", default=True),
    st.Page("corporate/app.py", title="Corporate: NVDA valuation", icon=":material/query_stats:", url_path="corporate"),
    st.Page("investment/app.py", title="Investment: reserve", icon=":material/account_balance:", url_path="investment"),
])
pages.run()
