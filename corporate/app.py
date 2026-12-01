"""Project 1 committee app -- NVIDIA (NVDA).

Capstone: opened as the "NVDA valuation" page of the combined app (streamlit run app.py from the
capstone folder). It also still runs alone:   streamlit run corporate/app.py   (from the capstone root)

Two halves, deliberately separate:
  1. COMMITTEE VIEW renders the frozen visible_output.json -- the validated, reviewable result.
     Nothing in it is computed here.
  2. WHAT-IF PANEL moves a few bounded drivers and calls analysis.run_model(), the same engine
     that produced the frozen file. The app computes no finance itself; it formats what the
     engine returns. "Reset to base" restores the frozen base inputs.

Display goes through the shared design system in ui.py (root): masthead, verdict, strip, panels,
ruled tables and pills. ui.py only formats; every number comes from the frozen file or the engine.
"""

import json
import pathlib
import sys

import pandas as pd
import streamlit as st

# Capstone: load this component through components.py, because investment/ also has an analysis.py.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from components import corporate as analysis  # noqa: E402
import integration  # noqa: E402  (the two required statements)
import ui  # noqa: E402  (shared design system: display only)

HERE = pathlib.Path(__file__).resolve().parent
FROZEN = HERE / "visible_output.json"

# Display mapping only: the rule's action word -> pill state and verdict phrase. WATCH/DEFER is a
# decision, not a pass or a fail, so it stays neutral.
ACTION_STATUS = {"INITIATE": "pass", "WATCH/DEFER": "neutral", "DO NOT INITIATE": "fail"}
ACTION_PHRASE = {"INITIATE": "Initiate", "WATCH/DEFER": "Watch and defer", "DO NOT INITIATE": "Do not initiate"}


def action_pill(action):
    return (ACTION_STATUS.get(action, "neutral"), action)


def sentence(text):
    return text[:1].upper() + text[1:] if text else text


st.set_page_config(page_title="NVDA valuation · Capstone", layout="wide")
ui.inject()

frozen = json.loads(FROZEN.read_text(encoding="utf-8")) if FROZEN.exists() else None
price_date = frozen["as_of"] if frozen else analysis.MARKET["price_date"]
ui.masthead("NVDA VALUATION · PROJECT 1", "NVIDIA (NVDA)",
            "Initiate, watch/defer, or do not initiate: DCF valuation and decision rule.",
            meta=[("NVDA close", ui.fmt_date(price_date)),
                  ("Units", "USD millions unless noted; per-share values in USD")],
            statements=integration.STATEMENTS)

# ---------------------------------------------------------------------------
# 1. COMMITTEE VIEW -- frozen output only
# ---------------------------------------------------------------------------
if frozen is None:
    ui.alert("fail", "The frozen result corporate/visible_output.json is missing.",
             "Run python analysis.py --freeze in corporate/ first.")
    st.stop()
rec = frozen["recommendation"]
val = frozen["valuation"]
price = frozen["material_inputs"]["price"]
low, base, high = val["dcf_low_base_high_per_share"]
what_ifs = val["what_ifs"]

# The headline states only what the frozen numbers show.
if price > high:
    where = "the price is above every DCF case"
elif price < low:
    where = "the price is below every DCF case"
else:
    where = "the price sits inside the DCF range"
ui.verdict_banner("DECISION · FROZEN BASE CASE",
                  f"{ACTION_PHRASE.get(rec['action'], sentence(rec['action'].lower()))}: {where}.",
                  f"Reversal trigger: {frozen['reversal_trigger']}",
                  rec["action"], ACTION_STATUS.get(rec["action"], "neutral"))
ui.paragraph(f"Why: {sentence(rec['reason'])}.", muted=True)

ui.strip([
    {"label": "Price", "value": ui.fmt_money(price), "note": f"close {ui.fmt_date(price_date)}"},
    {"label": "DCF low / base / high", "value": " / ".join(ui.fmt_money(v) for v in (low, base, high)),
     "note": "USD per share"},
    {"label": "Price / DCF base", "value": ui.fmt_ratio(price / base)},
    {"label": "Terminal value share of EV", "value": ui.fmt_pct(val["terminal_share_of_ev"] * 100, 1)},
    {"label": "WACC", "value": ui.fmt_pct(frozen["material_inputs"]["wacc"] * 100)},
    {"label": "Cost of equity", "value": ui.fmt_pct(frozen["material_inputs"]["cost_of_equity"] * 100)},
], asof=ui.fmt_date(price_date))

# Valuation range (football field): the DCF cases as one bar with a base tick, named what-ifs as dots.
points = sorted(({"label": name, "value": d["value_per_share"]} for name, d in what_ifs.items()),
                key=lambda p: p["value"])
all_values = [low, high] + [p["value"] for p in points]
if price > max(all_values):
    range_title = "Price sits above every DCF case and every named what-if"
elif price < min(all_values):
    range_title = "Price sits below every DCF case and every named what-if"
else:
    range_title = "Price sits inside the range of DCF cases and what-ifs"
with ui.panel("range", range_title, f"USD per share · dashed rule = price {ui.fmt_money(price)}",
              asof=ui.fmt_date(price_date)):
    ui.chart(ui.range_bar_chart(
        [{"label": "DCF cases (low to high)", "low": low, "high": high, "base": base}], points, price=price))
    ui.note(f"Source: corporate DCF engine, frozen corporate/visible_output.json; NVDA close "
            f"{ui.fmt_date(price_date)}. Each dot is a named what-if that changes one driver from the base case.")

tab_cases, tab_whatifs, tab_comps, tab_reverse, tab_conditions = st.tabs(
    ["Cases", "What-ifs", "Comparables", "Reverse DCF", "Conditions and limitations"])
with tab_cases:
    ui.table([{"key": "case", "label": "Case", "align": "left"},
              {"key": "value", "label": "Value per share, USD", "kind": "num"},
              {"key": "action", "label": "Action under the rule", "align": "left", "kind": "pill"}],
             [{"case": n, "value": ui.fmt_money(v), "action": action_pill(a)}
              for n, v, a in zip(val["case_names"], val["dcf_low_base_high_per_share"], val["case_actions"])],
             highlight=1)
    ui.note("Low, base and high cases, with the action the rule gives under each. The base case is highlighted.")
with tab_whatifs:
    ui.table([{"key": "name", "label": "Named what-if", "align": "left"},
              {"key": "value", "label": "Value per share, USD", "kind": "num"},
              {"key": "action", "label": "Action under the rule", "align": "left", "kind": "pill"}],
             [{"name": n, "value": ui.fmt_money(d["value_per_share"]), "action": action_pill(d["action"])}
              for n, d in what_ifs.items()])
with tab_comps:
    ui.table([{"key": "ticker", "label": "Company", "align": "left"},
              {"key": "ev_ebitda", "label": "EV/EBITDA (x)", "kind": "num"},
              {"key": "pe", "label": "P/E (x)", "kind": "num"}],
             [{"ticker": t, "ev_ebitda": f"{m['ev_ebitda']:,.1f}", "pe": f"{m['pe']:,.1f}"}
              for t, m in val["comparables"].items()],
             highlight=[i for i, t in enumerate(val["comparables"]) if t == "NVDA"])
    ui.note(f"One definition across companies; prices at the {ui.fmt_date(price_date)} close.")
with tab_reverse:
    r = val["reverse_dcf"]
    ui.table([{"key": "what", "label": "What the price implies (one assumption at a time)", "align": "left"},
              {"key": "value", "label": "Implied", "kind": "num"}],
             [{"what": "FY2028-31 revenue growth above base, every year",
               "value": ui.fmt_pp(r["uniform_growth_shift_pp"], 1)},
              {"what": "Beta", "value": f"{r['implied_beta']:.2f}"},
              {"what": "Cost of equity at that beta", "value": ui.fmt_pct(r["implied_cost_of_equity"] * 100)}])
    ui.note("One consistent assumption set, not proof of mispricing.")
with tab_conditions:
    ui.table([{"key": "kind", "label": "Type", "align": "left"},
              {"key": "text", "label": "Statement", "align": "left", "kind": "wrap"}],
             [{"kind": "Condition", "text": c} for c in rec["conditions"]]
             + [{"kind": "Limitation", "text": t} for t in frozen["limitations"]])

# ---------------------------------------------------------------------------
# 2. WHAT-IF PANEL -- bounded drivers, same engine
# ---------------------------------------------------------------------------
BASE = analysis.base_inputs()
DEFAULTS = {
    "fy2027_growth": round(BASE["revenue_growth"][0] * 100, 1),
    "later_growth_shift": 0.0,
    "margin_shift": 0.0,
    "beta": BASE["beta"],
    "terminal_growth": BASE["terminal_growth"] * 100,
    "sbc_cost": False,
    "fault": "none",
}
for key, value in DEFAULTS.items():
    st.session_state.setdefault(key, value)


def reset_to_base():
    for key, value in DEFAULTS.items():
        st.session_state[key] = value


st.sidebar.markdown("**What-if**")
st.sidebar.button("Reset to base", on_click=reset_to_base, width="stretch")
st.sidebar.caption("Bounded drivers. Each move reruns the same engine that produced the frozen file.")
st.sidebar.slider("FY2027E revenue growth (%)", 55.0, 95.0, key="fy2027_growth", step=0.5,
                  help="Base 71.5%: H1 reported + H2 at the Q2 run rate.")
st.sidebar.slider("FY2028E-FY2031E growth shift (pp)", -15.0, 15.0, key="later_growth_shift",
                  step=0.5)
st.sidebar.slider("Gross margin shift, every year (pp)", -6.0, 3.0, key="margin_shift", step=0.5)
st.sidebar.slider("Beta", 1.0, 3.0, key="beta", step=0.05,
                  help="Raw 2.216; Blume-adjusted 1.815.")
st.sidebar.slider("Terminal growth (%)", 1.0, 4.0, key="terminal_growth", step=0.25)
st.sidebar.checkbox("Treat stock compensation as a cash cost", key="sbc_cost")
st.sidebar.selectbox(
    "Inject a fault (shows the checks failing loudly)",
    ["none", "drop_sbc_equity_credit", "opening_mapping_error"], key="fault")

s = st.session_state
inputs = analysis.apply_overrides(BASE, {
    # At the slider's default the exact base growth (71.47%) is used, not the rounded slider
    # value, so "Reset to base" reproduces the frozen base value to the cent.
    "revenue_growth": [BASE["revenue_growth"][0] if s.fy2027_growth == DEFAULTS["fy2027_growth"]
                       else s.fy2027_growth / 100]
                      + [g + s.later_growth_shift / 100 for g in BASE["revenue_growth"][1:]],
    "gross_margin": [m + s.margin_shift / 100 for m in BASE["gross_margin"]],
    "beta": s.beta,
    "terminal_growth": s.terminal_growth / 100,
    "sbc_as_cash_cost": s.sbc_cost,
    "inject_fault": None if s.fault == "none" else s.fault,
})

base_run = analysis.run_model(BASE)
run = analysis.run_model(inputs)
base_value = base_run["valuation"]["value_per_share"]

checks = run["checks"]
failed = [c for c in checks if not c["passed"]]

ui.section("What-if · live engine")

# What differs from the base inputs (display of the slider state only).
changes = []
if s.fy2027_growth != DEFAULTS["fy2027_growth"]:
    changes.append(f"FY2027E growth {ui.fmt_pct(DEFAULTS['fy2027_growth'], 1)} → {ui.fmt_pct(s.fy2027_growth, 1)}")
if s.later_growth_shift != DEFAULTS["later_growth_shift"]:
    changes.append(f"FY2028E-31E growth shift {ui.fmt_pp(s.later_growth_shift, 1)}")
if s.margin_shift != DEFAULTS["margin_shift"]:
    changes.append(f"gross margin shift {ui.fmt_pp(s.margin_shift, 1)}")
if s.beta != DEFAULTS["beta"]:
    changes.append(f"beta {DEFAULTS['beta']:.3f} → {s.beta:.2f}")
if s.terminal_growth != DEFAULTS["terminal_growth"]:
    changes.append(f"terminal growth {ui.fmt_pct(DEFAULTS['terminal_growth'])} → {ui.fmt_pct(s.terminal_growth)}")
if s.sbc_cost != DEFAULTS["sbc_cost"]:
    changes.append("stock compensation treated as a cash cost")
if s.fault != DEFAULTS["fault"]:
    changes.append(f"fault injected: {s.fault}")
if changes:
    ui.whatif_banner(changes)

if run["valid"]:
    value = run["valuation"]["value_per_share"]
    comps = analysis.comparables()
    action, reason = analysis.decide(inputs["price"], value, comps["nvda_below_every_peer"],
                                     analysis.ebitda_persists(run),
                                     analysis.margin_holds(inputs))
    diff = value - base_value
    ui.kpi_row([
        {"label": "Value per share", "value": ui.fmt_money(value),
         "delta": f"{'+' if diff > 0 else ''}{ui.fmt_money(diff)} vs base"},
        {"label": "Change vs base", "value": ui.fmt_delta((value / base_value - 1) * 100)},
        {"label": "WACC", "value": ui.fmt_pct(run["wacc"] * 100)},
        {"label": "Action under these inputs", "value": action},
    ])
    ui.paragraph(f"Why: {sentence(reason)}.", muted=True)
else:
    ui.alert("fail", f"Model refused to value: {len(failed)} of {len(checks)} checks failed",
             "No number is shown for a broken model. Failed: " + "; ".join(c["check"] for c in failed) + ".")

n_pass = len(checks) - len(failed)
checks_title = (f"All {len(checks)} checks pass" if not failed
                else f"{len(failed)} of {len(checks)} checks fail")
with ui.panel("checks", checks_title, "Live engine, these inputs"):
    ui.table([{"key": "check", "label": "Check", "align": "left", "kind": "wrap"},
              {"key": "result", "label": "Result", "align": "left", "kind": "pill"},
              {"key": "detail", "label": "Detail", "align": "left", "kind": "wrap"}],
             [{"check": c["check"], "result": ("pass", "PASS") if c["passed"] else ("fail", "FAIL"),
               "detail": c.get("detail")} for c in checks],
             highlight=[i for i, c in enumerate(checks) if not c["passed"]])
    if failed and run["valid"]:
        ui.note(f"{len(failed)} check(s) failed: " + "; ".join(c["check"] for c in failed))

if run.get("projection"):
    table = pd.DataFrame(run["projection"]).set_index("label")[
        ["revenue", "gross_profit", "operating_income", "net_income", "cash",
         "total_assets", "equity", "balance_gap", "fcfe"]]
    table["fcff"] = run["fcff"]
    proforma = table.T
    with ui.panel("proforma", "Pro-forma, USD millions", "Under the what-if inputs"):
        # "localized" + step=0.1: thousands separators and one decimal (sprintf-js has no "," flag).
        st.dataframe(proforma, width="stretch",
                     column_config={c: st.column_config.NumberColumn(format="localized", step=0.1)
                                    for c in proforma.columns})

frozen_pass = sum(c["passed"] for c in frozen["checks"])
ui.note("The interface does not establish finance quality: sources, conventions, tests and the frozen "
        "validation record are in docs/ and corporate/test_project.py.")
ui.status_bar([
    ("NVDA close", ui.fmt_date(price_date), None),
    ("Frozen result", "corporate/visible_output.json", None),
    ("Frozen checks", f"{frozen_pass}/{len(frozen['checks'])} pass",
     "pass" if frozen["all_checks_passed"] else "fail"),
    ("Live checks", f"{n_pass}/{len(checks)} pass", "pass" if not failed else "fail"),
    ("Inputs", "what-if active" if changes else "base", "warn" if changes else None),
])
