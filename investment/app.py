"""Project 2 app: the foundation reserve's portfolio page ("Reserve" in the capstone app).

Masthead and verdict, a tear-sheet strip, then dense tabs: the mandate verdicts, the constrained portfolio,
the stress run, the point-in-time CPI signal and the data behind them. Every number comes from engine.py
via analysis.build(); nothing is computed here. Styling comes from the shared design system (ui.py).

Run from the capstone root (so .streamlit/config.toml is found):   streamlit run investment/app.py
"""

import html
import pathlib
import sys

import altair as alt
import pandas as pd
import streamlit as st

# Capstone: load this component through components.py, because corporate/ also has an analysis.py.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from components import engine, investment as analysis  # noqa: E402
import ui  # noqa: E402

T = ui.T
BASE = analysis.BASE_INPUTS


def esc(value):
    return html.escape(str(value))


def mix_text(weights):
    return " / ".join(f"{w:.0f}" for w in weights) if weights else None


def mandate_pill(passed):
    return ("pass", "PASS") if passed else ("fail", "FAIL")


def case_pill(weights):
    return ("pass", "MIX") if weights else ("fail", "STOP")


def weight_cell(ticker, w):
    """Local helper: a small horizontal weight bar in the fixed asset colour, then the number (0 dp)."""
    colour = ui.ASSET_COLORS.get(ticker, T["data2"])
    return (f'<div style="display:flex;align-items:center;gap:6px;justify-content:flex-end;white-space:nowrap">'
            f'<i style="display:inline-block;height:8px;width:{w * 0.5:.0f}px;background:{colour};border-radius:2px">'
            f'</i>{w:.0f}</div>')


def check_cell(value, passed):
    """Local helper: a mandate-rule value with a pass/fail glyph in the status colour (small text only)."""
    word = "pass" if passed else "fail"
    return (f'<span style="white-space:nowrap"><span style="color:var(--{word})" aria-label="{word}">'
            f'{"✓" if passed else "✕"}</span> {value:.2f}</span>')


def corr_table(tickers, corr):
    """Local helper: correlation matrix as a ui ruled table, cells shaded blue by correlation (rgba(91,155,240, c*0.45))."""
    head = '<th class="l"></th>' + "".join(f"<th>{esc(t)}</th>" for t in tickers)
    body = "".join(
        f'<tr><td class="l nowrap">{esc(a)}</td>' + "".join(
            f'<td class="nowrap" style="background:rgba(91,155,240,{max(c, 0) * 0.45:.2f})">{c:.2f}</td>' for c in row)
        + "</tr>" for a, row in zip(tickers, corr))
    st.html(f'<div class="ui"><div class="wrap"><table class="t"><thead><tr>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div></div>')


def statements():
    import integration  # lazy: the reserve page only needs the two required statements
    return integration.STATEMENTS


@st.cache_data(show_spinner=False)
def compute(inputs_items):
    return analysis.build(dict(inputs_items))


# ---------------------------------------------------------------- inputs (sidebar = the what-if controls)

st.set_page_config(page_title="Reserve · Capstone", layout="wide", initial_sidebar_state="expanded")
ui.inject()

with st.sidebar:
    st.markdown("**What-if**")
    if st.button("Reset to base", width="stretch"):
        for key in ("erp", "real", "cap", "maxw", "reserve", "window", "cost"):
            st.session_state.pop(key, None)
    st.caption("Every control reruns the engine.")
    erp = st.slider("Equity risk premium %", 3.0, 7.0, BASE["erp"], 0.05, key="erp",
                    help="Judgment. VT expected return = 10-year Treasury + this premium.")
    real = st.slider("Real target over CPI %", 3.0, 5.0, BASE["real_return_target"], 0.05, key="real")
    cap = st.slider("Volatility cap %", 7.0, 14.0, BASE["vol_cap"], 0.5, key="cap")
    maxw = st.slider("Largest fund %", 40.0, 100.0, BASE["max_weight"], 5.0, key="maxw")
    reserve = st.slider("BIL reserve min %", 0.0, 20.0, BASE["reserve_min"], 1.0, key="reserve")
    window = st.radio("Risk window", ["All 60 months", "Last 36 months"], key="window")
    cost = st.slider("Extra costs % a year", 0.0, 1.0, BASE["extra_cost"], 0.05, key="cost")

inputs = {**BASE, "erp": erp, "real_return_target": real, "vol_cap": cap, "max_weight": maxw,
          "reserve_min": reserve, "window_months": 36 if window == "Last 36 months" else None, "extra_cost": cost}
built = compute(tuple(sorted(inputs.items(), key=lambda kv: kv[0])))
result, tickers = built["base"], built["base"]["tickers"]
m, ports = result["mandate"], result["portfolios"]
best = ports.get("Constrained portfolio")
stopped = sum(1 for r in built["stress"] if not r["weights"])
n_stress = len(built["stress"])
decision_date = ui.fmt_date(BASE["decision_date"])
price_span = f"{ui.fmt_date(result['price_dates'][0])} to {ui.fmt_date(result['price_dates'][1])}"
cpi_label = f"{pd.Timestamp(result['cpi_month']):%b %Y}"
stop_erp, stop_cpi = analysis.pct(built["erp_floor"], 2), analysis.pct(built["inflation_ceiling"])

# ---------------------------------------------------------------- masthead, verdict, strip

ui.masthead("FOUNDATION RESERVE · PROJECT 2", "Reserve",
            "BIL / IEF / LQD / VT against CPI + 4% with a 10% volatility cap.",
            meta=[("Decision date", decision_date), ("Prices", price_span),
                  ("CPI", f"ALFRED vintage of {decision_date}, latest {cpi_label}"),
                  ("Yields", f"FRED, {decision_date}")],
            statements=statements())

if best:
    held = " / ".join(f"{t} {w:.0f}" for t, w in zip(tickers, best["weights"]) if w)
    ui.verdict_banner(
        f"MANDATE VERDICT · CPI + {inputs['real_return_target']:.2f}% · {m['vol_cap']:.1f}% VOL CAP",
        f"A mix meets the mandate: {held}",
        f"Expected return {best['expected_return']:.2f}% vs the {m['objective']:.2f}% objective; volatility "
        f"{best['volatility']:.2f}% under the {m['vol_cap']:.1f}% cap. Committee action: {analysis.COMMITTEE_ACTION_SHORT}.",
        "MEETS", "pass")
else:
    ui.verdict_banner(
        f"MANDATE VERDICT · CPI + {inputs['real_return_target']:.2f}% · {m['vol_cap']:.1f}% VOL CAP",
        "No mix meets the mandate at these inputs",
        f"No long-only mix on the 5-point grid reaches the {m['objective']:.2f}% objective within the "
        f"{m['vol_cap']:.1f}% volatility cap and the weight rules. The objective is not lowered.",
        "NO MIX", "fail")

ui.strip([
    {"label": f"CPI y/y ({pd.Timestamp(result['cpi_month']):%b})", "value": f"{result['inflation']:.2f}%"},
    {"label": "Objective", "value": f"{m['objective']:.2f}%", "note": "CPI + real target"},
    {"label": "Vol cap", "value": f"{m['vol_cap']:.1f}%"},
    {"label": "Mix BIL/IEF/LQD/VT", "value": mix_text(best["weights"]) if best else "None",
     "status": None if best else "fail", "note": analysis.COMMITTEE_ACTION_SHORT if best else None},
    {"label": "Stress stops", "value": f"{stopped}/{n_stress}", "status": "fail" if stopped else None},
    {"label": "Stop levels", "value": f"ERP < {stop_erp}", "note": f"CPI > {stop_cpi}"},
], asof=decision_date)

if inputs != BASE:
    ui.whatif_banner([f"{k} {BASE[k]} → {v}" for k, v in inputs.items() if BASE[k] != v])

tab1, tab2, tab3, tab4, tab5 = st.tabs(["Overview", "Mandate", "Stress", "CPI signal", "Data"])

# ---------------------------------------------------------------- overview
with tab1:
    if best:
        ui.kpi_row([
            {"label": "Expected return", "value": f"{best['expected_return']:.2f}%",
             "delta": f"{ui.fmt_pp(best['expected_return'] - m['objective'])} vs objective", "delta_status": "pass"},
            {"label": "Volatility", "value": f"{best['volatility']:.2f}%",
             "delta": f"{m['vol_cap'] - best['volatility']:.2f} pp under cap", "delta_status": "pass"},
            {"label": "BIL reserve", "value": f"{best['weights'][tickers.index('BIL')]:.0f}%",
             "context": f"min {m['reserve_min']:.0f}%"},
            {"label": "Max drawdown (hist.)", "value": ui.fmt_pct(best["history"]["max_drawdown"], 1),
             "context": "60 months, monthly rebal."},
            {"label": "Stress cases passing", "value": f"{n_stress - stopped}/{n_stress}",
             "delta": f"{stopped} leave no mix", "delta_status": "fail" if stopped else "pass"},
        ])
    else:
        ui.kpi_row([
            {"label": "Constrained portfolio", "value": "None", "delta": "no mix meets every rule", "delta_status": "fail"},
            {"label": "Objective", "value": f"{m['objective']:.2f}%", "context": "CPI + target"},
            {"label": "Vol cap", "value": f"{m['vol_cap']:.1f}%"},
        ])

    with ui.panel("compare", "Portfolio monitor", "Weights %, returns % a year", asof=decision_date):
        order = [n for n in ("Constrained portfolio", "Benchmark 60/40 VT/LQD", "Equal weight") if n in ports]
        cols = ([{"key": "name", "label": "Portfolio", "align": "left", "kind": "html"}]
                + [{"key": t, "label": f"{t} %", "kind": "html"} for t in tickers]
                + [{"key": "er", "label": "Exp. ret %"}, {"key": "vol", "label": "Vol %"},
                   {"key": "hr", "label": "Hist. ret %"}, {"key": "dd", "label": "Max DD %"},
                   {"key": "ok", "label": "Mandate", "kind": "pill"}])
        rows = []
        for name in order:
            p = ports[name]
            why = f'<div class="ui-note">{esc("; ".join(p["failed"]))}</div>' if p["failed"] else ""
            rows.append({"name": f'<span style="font-weight:500">{esc(name)}</span>{why}',
                         **{t: weight_cell(t, w) for t, w in zip(tickers, p["weights"])},
                         "er": f"{p['expected_return']:.2f}", "vol": f"{p['volatility']:.2f}",
                         "hr": f"{p['history']['annual_return']:.2f}", "dd": ui.fmt_pct(p["history"]["max_drawdown"], 1).rstrip("%"),
                         "ok": mandate_pill(not p["failed"])})
        ui.table(cols, rows, highlight=order.index("Constrained portfolio") if "Constrained portfolio" in order else None)
        ui.note("Exp. ret: yields known on the decision date, net of expense ratios. Hist.: 60 months, monthly "
                "rebalanced; history, not a forecast.")

    left, right = st.columns([1.5, 1])
    with left, ui.panel("chart", "Only the constrained mix sits above the objective and inside the cap",
                        "Expected return vs volatility, % a year"):
        pts = [{"name": t, "kind": "fund", "vol": v, "ret": r}
               for t, v, r in zip(tickers, result["vols"], result["expected_returns"])]
        pts += [{"name": n.replace(" VT/LQD", "").replace(" portfolio", ""),
                 "kind": "constrained" if n == "Constrained portfolio" else "baseline",
                 "vol": p["volatility"], "ret": p["expected_return"]} for n, p in ports.items()]
        df = pd.DataFrame(pts)
        x = alt.X("vol:Q", title="Volatility % a year", scale=alt.Scale(zero=True))
        y = alt.Y("ret:Q", title="Expected return % a year", scale=alt.Scale(zero=False))
        base_chart = alt.Chart(df)
        kinds = ["constrained", "baseline", "fund"]
        colour = alt.Color("kind:N", legend=None, scale=alt.Scale(domain=kinds, range=[T["data1"], T["data2"], T["data2"]]))
        label_colour = alt.Color("kind:N", legend=None, scale=alt.Scale(domain=kinds, range=[T["text"], T["text2"], T["text2"]]))
        tip = [alt.Tooltip("name:N", title="Name"), alt.Tooltip("ret:Q", title="Exp. return %", format=".2f"),
               alt.Tooltip("vol:Q", title="Volatility %", format=".2f")]
        layers = [
            base_chart.mark_rule(color=T["accent"], strokeWidth=1).encode(x=alt.datum(m["vol_cap"])),
            base_chart.mark_rule(color=T["accent"], strokeWidth=1).encode(y=alt.datum(m["objective"])),
            base_chart.mark_text(align="left", dx=4, baseline="top", color=T["accent"]).encode(
                x=alt.datum(m["vol_cap"]), y=alt.value(4), text=alt.value(f"Vol cap {m['vol_cap']:.1f}%")),
            base_chart.mark_text(align="left", dx=4, dy=-7, color=T["accent"]).encode(
                y=alt.datum(m["objective"]), x=alt.value(4), text=alt.value(f"Objective {m['objective']:.2f}%")),
            base_chart.mark_point(size=90, filled=True, opacity=1, stroke=T["surface"], strokeWidth=2).encode(
                x=x, y=y, color=colour, shape=alt.Shape("kind:N", legend=None, scale=alt.Scale(
                    domain=kinds, range=["circle", "circle", "diamond"])), tooltip=tip),
            base_chart.mark_text(align="left", dx=8, dy=-7).encode(x=x, y=y, text="name:N", color=label_colour),
        ]
        ui.chart(alt.layer(*layers), 300)
        ui.note(f"Pass = above the objective and left of the cap. Source: investment engine; yields and CPI as known "
                f"on {decision_date}; volatility from monthly returns {price_span}.")
    with right, ui.panel("decision", "Decision panel", "For the committee"):
        rng = built["range"]
        pairs = [("Action", analysis.COMMITTEE_ACTION_SHORT)]
        pairs += ([(t, f"{lo:.0f}% – {hi:.0f}%") for t, (lo, hi) in rng.items()] if rng
                  else [("Range", "none: no case has a mix")])
        pairs += [("Stop if", f"ERP below {analysis.pct(built['erp_floor'])}"),
                  ("Stop if", f"CPI y/y above {analysis.pct(built['inflation_ceiling'])}"),
                  ("Watch (suggested)", "each CPI release; 10y yield; realized vol; BIL after rebalance")]
        ui.kv(pairs)
        ui.paragraph(f"Committee action: {analysis.COMMITTEE_ACTION}", muted=True)
        ui.note("Range: lowest and highest weight across the base case and every stress case that still has a mix.")

# ---------------------------------------------------------------- mandate
with tab2:
    left, right = st.columns([1.5, 1])
    with left, ui.panel("rules", "Mandate check", "Values in percent"):
        names = list(ports)
        short = {"Equal weight": "Equal", "Benchmark 60/40 VT/LQD": "60/40", "Constrained portfolio": "Constrained"}
        cols = ([{"key": "rule", "label": "Rule", "align": "left"},
                 {"key": "limit", "label": "Limit", "align": "left", "kind": "html"}]
                + [{"key": n, "label": short.get(n, n), "kind": "html"} for n in names])
        rows = []
        for i, (rule, _, limit, _) in enumerate(ports[names[0]]["checks"]):
            row = {"rule": rule, "limit": esc(limit)}
            for n in names:
                _, value, _, passed = ports[n]["checks"][i]
                row[n] = check_cell(value, passed)
            rows.append(row)
        rows.append({"rule": "Verdict", "limit": "", **{n: ui.pill(*mandate_pill(not ports[n]["failed"])) for n in names}})
        ui.table(cols, rows)
    with right, ui.panel("mandate", "Mandate", "Foundation reserve"):
        ui.kv([("Objective", f"CPI as known + {inputs['real_return_target']:.2f}% = {m['objective']:.2f}%"),
               ("Risk measure", f"annual volatility ≤ {m['vol_cap']:.1f}%"),
               ("Reserve", f"BIL ≥ {m['reserve_min']:.0f}% (12 months of payouts)"),
               ("Concentration", f"any fund ≤ {m['max_weight']:.0f}%"),
               ("Benchmark", "60% VT / 40% LQD"), ("Style", "long-only, 5-point grid")])
        ui.paragraph('The search keeps the lowest-volatility mix that passes every rule; if none does, the answer '
                     'is "no mix", never a lower objective.', muted=True)

# ---------------------------------------------------------------- stress
with tab3:
    left, right = st.columns([2.4, 1])
    with left, ui.panel("stress", "Stress run", f"One change at a time · {stopped} of {n_stress} stop the process"):
        ui.table([{"key": "group", "label": "Group", "align": "left", "kind": "src"},
                  {"key": "label", "label": "Change", "align": "left"},
                  {"key": "res", "label": "Result", "kind": "pill"},
                  {"key": "mix", "label": "Mix BIL/IEF/LQD/VT"},
                  {"key": "moved", "label": "Move pts"}],
                 [{"group": r["group"], "label": r["label"], "res": case_pill(r["weights"]),
                   "mix": mix_text(r["weights"]) or "none",
                   "moved": None if r["largest_change"] is None else f"{r['largest_change']:.0f}"}
                  for r in built["stress"]])
    with right, ui.panel("range", "Allocation range and stop", "Across cases with a mix"):
        rng = built["range"]
        pairs = [(t, f"{lo:.0f}% – {hi:.0f}%") for t, (lo, hi) in rng.items()] if rng else [("Range", "none")]
        pairs += [("Stop if", f"ERP below {analysis.pct(built['erp_floor'])}"),
                  ("Stop if", f"CPI y/y above {analysis.pct(built['inflation_ceiling'])}"),
                  ("CPI now", f"{result['inflation']:.2f}%")]
        ui.kv(pairs)
        ui.note("Move the sliders in the sidebar to test any other case; the strip updates with every change.")

    with ui.panel("erp", "Equity risk premium range", "The load-bearing judgment, its own range"):
        ladder = built["erp_ladder"]
        current = [i for i, r in enumerate(ladder) if abs(r["erp"] - inputs["erp"]) < 1e-9]
        ui.table([{"key": "erp", "label": "ERP", "align": "left"},
                  {"key": "res", "label": "Result", "kind": "pill"},
                  {"key": "mix", "label": "Mix BIL/IEF/LQD/VT"},
                  {"key": "vol", "label": "Vol %"}],
                 [{"erp": f"{r['erp']:.2f}%", "res": case_pill(r["weights"]), "mix": mix_text(r["weights"]) or "none",
                   "vol": None if r["volatility"] is None else f"{r['volatility']:.2f}"} for r in ladder],
                 highlight=current)

    with ui.panel("regime", "Risk regime check", "Why the base mix holds two funds · not a stress case"):
        reg = built["regime"]
        rmix = reg["portfolios"].get("Constrained portfolio")
        pairs = [("IEF", "VT"), ("LQD", "VT"), ("IEF", "LQD")]
        rows = [{"k": f"{a}-{b}", "base": f"{result['corr'][tickers.index(a)][tickers.index(b)]:.2f}",
                 "reg": f"{reg['corr'][tickers.index(a)][tickers.index(b)]:.2f}"} for a, b in pairs]
        rows.append({"k": "Mix BIL/IEF/LQD/VT", "base": mix_text(best["weights"]) if best else "none",
                     "reg": mix_text(rmix["weights"]) if rmix else "none"})
        rows.append({"k": "Volatility", "base": f"{best['volatility']:.2f}%" if best else None,
                     "reg": f"{rmix['volatility']:.2f}%" if rmix else None})
        ui.table([{"key": "k", "label": "Correlation", "align": "left"},
                  {"key": "base", "label": f"{result['price_dates'][0][:4]}-{result['price_dates'][1][:4]} (base)"},
                  {"key": "reg", "label": f"{built['regime_dates'][0][:4]}-{built['regime_dates'][1][:4]}"}],
                 rows, highlight=len(pairs))
        ui.paragraph("Since 2021 bonds have moved with stocks, so they add risk without enough return and the search "
                     "drops them. With the decade before the rate shock, Treasuries hedge stocks and enter the mix. "
                     "Same funds, same expected returns, same mandate.", muted=True)

# ---------------------------------------------------------------- CPI signal
with tab4:
    data = engine.load_data(inputs)
    series = engine.cpi_inflation_series(data["cpi_rows"])
    left, right = st.columns([1.5, 1])
    ceiling_val = built["inflation_ceiling"]
    title = (f"CPI inflation is {series[-1][1]:.2f}%, below the {analysis.pct(ceiling_val)} stop level"
             if ceiling_val is not None and series and series[-1][1] < ceiling_val
             else f"CPI inflation as known on {decision_date}")
    with left, ui.panel("cpi", title, "CPI y/y %, ALFRED vintage of the decision date", asof=decision_date):
        sdf = pd.DataFrame(series, columns=["month", "inflation"])
        x = alt.X("month:T", title=None)
        y = alt.Y("inflation:Q", title="CPI y/y %", scale=alt.Scale(zero=False))
        line = alt.Chart(sdf).mark_line(color=T["data1"], strokeWidth=2).encode(
            x=x, y=y, tooltip=[alt.Tooltip("month:T", title="Month", format="%Y-%m"),
                               alt.Tooltip("inflation:Q", title="CPI y/y %", format=".2f")])
        last_df = sdf.tail(1).assign(t=lambda d: d["inflation"].map(lambda v: f"{v:.2f}%"))
        last = alt.Chart(last_df).mark_point(filled=True, size=70, color=T["data1"], stroke=T["surface"],
                                             strokeWidth=2).encode(x="month:T", y="inflation:Q")
        last_lbl = alt.Chart(last_df).mark_text(align="right", dx=-8, dy=12, color=T["text"]).encode(
            x="month:T", y="inflation:Q", text="t:N")
        layers = [line, last, last_lbl]
        if ceiling_val is not None:
            layers += [alt.Chart(sdf).mark_rule(color=T["accent"], strokeWidth=1).encode(y=alt.datum(ceiling_val)),
                       alt.Chart(sdf).mark_text(align="left", dx=4, dy=-7, color=T["accent"]).encode(
                           y=alt.datum(ceiling_val), x=alt.value(4),
                           text=alt.value(f"Stop level {analysis.pct(ceiling_val)}"))]
        ui.chart(alt.layer(*layers), 260)
        ui.note(f"Brass line = CPI stop level. Source: BLS CPI-U (CPIAUCSL) via ALFRED, vintage of {decision_date}; "
                f"latest month {cpi_label}.")
    with right, ui.panel("card", "Data card", "CPIAUCSL"):
        ui.kv([("Source", "BLS via FRED / ALFRED"), ("Measure", "CPI-U, all items, SA"),
               ("Units", "index, 1982–84 = 100"),
               ("Latest known", f"{result['cpi_month'][:7]} → {result['inflation']:.2f}% y/y"),
               ("Lag", "~2 weeks after month end"), ("Revisions", "SA factors, each February, 5 years"),
               ("Gap", "2025-10 never published"), ("Rule", "later vintage refused")])

# ---------------------------------------------------------------- data
with tab5:
    left, right = st.columns([1.2, 1])
    with left, ui.panel("est", "Estimates", "% a year", asof=decision_date):
        ui.table([{"key": "t", "label": "Fund", "align": "left"}, {"key": "r", "label": "Expected"},
                  {"key": "h", "label": "Hist. mean (not used)"}, {"key": "v", "label": "Volatility"}],
                 [{"t": t, "r": f"{r:.2f}", "h": f"{h:.2f}", "v": f"{v:.2f}"}
                  for t, r, h, v in zip(tickers, result["expected_returns"], result["historical_mean"], result["vols"])])
        rates = data["rates"]
        ui.kv([("BIL", f"3m bill {rates['DTB3'][1]:.2f}"),
               ("IEF", f"avg 7y {rates['DGS7'][1]:.2f} / 10y {rates['DGS10'][1]:.2f}"),
               ("LQD", f"IG yield {rates['BAMLC0A0CMEY'][1]:.2f}"),
               ("VT", f"10y {rates['DGS10'][1]:.2f} + ERP {inputs['erp']:.2f}"),
               ("Net of", "expense ratios")])
    with right, ui.panel("corr", "Correlation", f"{result['months']} monthly returns"):
        corr_table(tickers, result["corr"])
        ui.note("Shade = correlation (blue, darker = higher). Sources: Yahoo Finance prices; FRED/ALFRED yields and "
                "CPI, vintage of the decision date.")

ui.status_bar([
    ("Decision date", decision_date, None),
    ("Prices", price_span, None),
    ("CPI", f"ALFRED vintage {decision_date}", None),
    ("Mandate", "MEETS" if best else "NO MIX", None if best else "fail"),
    ("Stress stops", f"{stopped}/{n_stress}", "warn" if stopped else None),
    ("What-if", "active" if inputs != BASE else "off (base)", "warn" if inputs != BASE else None),
])
