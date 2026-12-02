"""Shared design system for the three pages: tokens, CSS, HTML components, formatters, chart theme.

Display only. Nothing in this file computes finance: every number it shows is passed in by a page,
and every page gets its numbers from the engines (integration.run(), corporate, investment).

Use:
    import ui
    ui.inject()                         # once per page, after set_page_config
    ui.masthead(...); ui.verdict_banner(...); with ui.panel("key", "Title"): ...

Design notes (from the redesign spec, 2026-12-01): one dark graphite theme; Source Serif 4 for titles and
verdicts, Inter with tabular figures for everything else; one brass accent for thresholds; status colours
only on small chips and always with a glyph and a word; hairlines, no shadows or gradients.
"""

import html
import math
from contextlib import contextmanager

import altair as alt
import streamlit as st

# --------------------------------------------------------------------------- tokens

TOKENS = {
    "bg": "#0B0E13", "surface": "#11151C", "raised": "#171C25", "sidebar": "#0F131A",
    "hairline": "#232A36", "hairline_strong": "#2E3746", "grid": "#1A2029",
    "text": "#E6E9EF", "text2": "#9AA3B2", "text3": "#7A8394",
    "accent": "#C9A24A", "data1": "#5B9BF0", "data2": "#6B7686", "link": "#7FB0F5",
    "pass": "#3FB8AF", "warn": "#F08C3A", "fail": "#E5534B", "info": "#5B9BF0",
    "serif": "'Source Serif 4', Georgia, serif", "sans": "Inter, 'Segoe UI', sans-serif",
    "mono": "'IBM Plex Mono', Consolas, monospace",
}
T = TOKENS
ASSET_COLORS = {"BIL": "#4A5566", "IEF": "#5B9BF0", "LQD": "#8C7CF0", "VT": "#C7D0DC", "NVDA": "#5B9BF0"}
STATUS = {"pass": "✓", "warn": "!", "fail": "✕", "info": "·", "neutral": ""}
TINT = {"pass": "63,184,175", "warn": "240,140,58", "fail": "229,83,75", "info": "91,155,240"}
TNUM = 'font-variant-numeric: tabular-nums lining-nums; font-feature-settings: "tnum","lnum";'

CSS = f"""
:root {{ --bg:{T['bg']}; --surface:{T['surface']}; --raised:{T['raised']}; --hairline:{T['hairline']};
  --hairline-strong:{T['hairline_strong']}; --text:{T['text']}; --text-2:{T['text2']}; --text-3:{T['text3']};
  --accent:{T['accent']}; --data-1:{T['data1']}; --pass:{T['pass']}; --warn:{T['warn']}; --fail:{T['fail']};
  --info:{T['info']}; --serif:{T['serif']}; --sans:{T['sans']}; --mono:{T['mono']}; }}

/* page frame */
[data-testid="stMainBlockContainer"] {{ max-width: 1280px; padding: 76px 32px 48px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
section[data-testid="stSidebar"] {{ border-right: 1px solid var(--hairline); }}
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p {{ font-size: 12px; color: var(--text-2); }}
[data-testid="stTopNavLink"] p, [data-testid="stTopNavLink"] span {{ font-size: 13px; font-weight: 500; }}

/* native widgets brought onto the tokens */
.stTabs [data-baseweb="tab-list"] {{ gap: 20px; border-bottom: 1px solid var(--hairline); }}
.stTabs [data-baseweb="tab"] {{ height: 34px; padding: 0 2px; background: transparent; }}
.stTabs [data-baseweb="tab"] p {{ font-size: 13px; font-weight: 500; color: var(--text-2); }}
.stTabs [aria-selected="true"] p {{ color: var(--text); }}
.stTabs [data-baseweb="tab-highlight"] {{ background: var(--accent); height: 2px; }}
.stTabs [data-baseweb="tab-border"] {{ background: var(--hairline); }}
[data-testid="stExpander"] details {{ border: 1px solid var(--hairline); border-radius: 6px; background: var(--surface); }}
[data-testid="stExpander"] summary p {{ font-size: 14px; font-weight: 600; }}
[data-testid="stMetricValue"] {{ {TNUM} }}
[data-testid="stMetricLabel"] p {{ font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: var(--text-2); }}

/* type */
.ui-eyebrow, .ui-label {{ font: 500 11px/14px var(--sans); text-transform: uppercase; letter-spacing: .06em; color: var(--text-2); }}
.ui-num, .ui table.t td, .ui .val {{ {TNUM} }}
.ui {{ font-family: var(--sans); color: var(--text); }}
.ui code, .ui .mono {{ font-family: var(--mono); font-size: 12px; color: var(--text-2); background: none; padding: 0; }}

/* masthead */
.ui-mast {{ border-bottom: 1px solid var(--hairline); padding-bottom: 14px; margin-bottom: 18px; }}
.ui-mast h1 {{ font: 400 30px/36px var(--serif); letter-spacing: -.01em; margin: 4px 0 4px; padding: 0; color: var(--text); }}
.ui-mast .sub {{ font-size: 15px; line-height: 22px; color: var(--text-2); max-width: 900px; }}
.ui-mast .meta {{ margin-top: 10px; font-size: 12px; color: var(--text-3); {TNUM} }}
.ui-mast .meta b {{ font-weight: 500; color: var(--text-2); }}
.ui-mast .meta .sep {{ margin: 0 8px; color: var(--hairline-strong); }}
.ui-mast .notice {{ margin-top: 10px; display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 12px; line-height: 18px; color: var(--text-2); }}
.ui-mast .notice span.item {{ display: inline-flex; gap: 8px; align-items: baseline; max-width: 100%; }}
.ui-lbl {{ display: inline-block; font: 600 10px/14px var(--sans); text-transform: uppercase; letter-spacing: .06em;
  color: var(--text-2); border: 1px solid var(--hairline-strong); border-radius: 3px; padding: 1px 6px; white-space: nowrap; }}

/* pills */
.ui-pill {{ display: inline-block; font: 600 11px/16px var(--sans); text-transform: uppercase; letter-spacing: .06em;
  padding: 2px 8px; border-radius: 3px; white-space: nowrap; border: 1px solid var(--hairline-strong); color: var(--text-2); }}
""" + "".join(
    f".ui-pill.{k} {{ color: var(--{k}); background: rgba({rgb},.14); border-color: rgba({rgb},.40); }}\n"
    for k, rgb in TINT.items()) + f"""

/* verdict banner */
.ui-verdict {{ display: flex; gap: 24px; justify-content: space-between; align-items: flex-start;
  background: var(--raised); border: 1px solid var(--hairline); border-left: 3px solid var(--accent);
  border-radius: 6px; padding: 20px 24px; margin-bottom: 12px; }}
.ui-verdict h2 {{ font: 500 24px/31px var(--serif); letter-spacing: -.01em; margin: 6px 0 6px; padding: 0; color: var(--text); }}
.ui-verdict .sub {{ font-size: 14px; line-height: 21px; color: var(--text-2); {TNUM} }}

/* strip */
.ui-strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(128px, 1fr)); background: var(--surface);
  border: 1px solid var(--hairline); border-radius: 6px; margin-bottom: 12px; overflow: hidden; }}
.ui-strip .c {{ padding: 10px 14px; border-left: 1px solid var(--hairline); margin-left: -1px; }}
.ui-strip .val {{ font-size: 16px; line-height: 20px; font-weight: 500; margin-top: 4px; color: var(--text); }}
.ui-strip .note {{ font-size: 11px; line-height: 14px; color: var(--text-3); margin-top: 2px; {TNUM} }}
.ui-strip .val.pass {{ color: var(--pass); }} .ui-strip .val.warn {{ color: var(--warn); }} .ui-strip .val.fail {{ color: var(--fail); }}

/* panels: st.container(key="pnl_...") */
[class*="st-key-pnl_"] {{ background: var(--surface); border: 1px solid var(--hairline); border-radius: 6px; padding: 16px; gap: 10px; }}
[data-testid="stHorizontalBlock"]:has([class*="st-key-pnl_"]) {{ align-items: stretch; }}
[data-testid="stColumn"]:has([class*="st-key-pnl_"]) > div,
[data-testid="stColumn"]:has([class*="st-key-pnl_"]) [data-testid="stLayoutWrapper"],
[data-testid="stColumn"] [class*="st-key-pnl_"] {{ height: 100%; }}
.ui-ph {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; border-bottom: 1px solid var(--hairline);
  padding-bottom: 10px; }}
.ui-ph .t {{ font-size: 14px; line-height: 20px; font-weight: 600; color: var(--text); }}
.ui-ph .s {{ font-size: 12px; line-height: 18px; color: var(--text-2); margin-top: 2px; }}
.ui-ph .r {{ display: flex; gap: 8px; align-items: center; font-size: 11px; color: var(--text-3); white-space: nowrap; {TNUM} }}
.ui-note {{ font-size: 11px; line-height: 16px; color: var(--text-3); }}
.ui-p {{ font-size: 14px; line-height: 21px; color: var(--text); margin: 0; {TNUM} }}
.ui-p.muted {{ color: var(--text-2); font-size: 13px; }}
.ui ol, .ui ul {{ margin: 0; padding-left: 20px; font-size: 14px; line-height: 22px; }}

/* tables */
.ui .wrap {{ overflow-x: auto; }}
.ui table.t {{ border-collapse: collapse; width: 100%; font-size: 13px; line-height: 18px; }}
.ui table.t th, .ui table.t td {{ padding: 8px 10px; border: 0; border-bottom: 1px solid var(--hairline); text-align: right;
  vertical-align: top; color: var(--text); background: transparent; }}
.ui table.t thead th {{ font: 500 11px/14px var(--sans); color: var(--text-2); text-transform: uppercase; letter-spacing: .06em;
  border-bottom: 1px solid var(--hairline-strong); white-space: nowrap; }}
.ui table.t .l {{ text-align: left; }}
.ui table.t td.wrapcell {{ white-space: normal; min-width: 220px; color: var(--text-2); }}
.ui table.t td.nowrap {{ white-space: nowrap; }}
.ui table.t td.src {{ font-size: 11px; color: var(--text-3); white-space: nowrap; }}
.ui table.t td.mono {{ font-family: var(--mono); font-size: 12px; color: var(--text-2); }}
.ui table.t tbody tr:hover td {{ background: var(--raised); }}
.ui table.t tr.hl td {{ background: var(--raised); }}
.ui table.t tr.hl td:first-child {{ box-shadow: inset 3px 0 0 var(--accent); }}

/* kpi tiles */
.ui-kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }}
.ui-kpi {{ background: var(--surface); border: 1px solid var(--hairline); border-radius: 6px; padding: 14px 16px; }}
.ui-kpi .val {{ font-size: 26px; line-height: 30px; font-weight: 500; letter-spacing: -.01em; margin-top: 4px; }}
.ui-kpi .d {{ display: inline-block; margin-top: 6px; font-size: 12px; font-weight: 500; padding: 1px 6px; border-radius: 3px; {TNUM}
  color: var(--text-2); background: rgba(154,163,178,.10); }}
""" + "".join(f".ui-kpi .d.{k} {{ color: var(--{k}); background: rgba({rgb},.14); }}\n" for k, rgb in TINT.items()) + f"""
.ui-kpi .ctx {{ font-size: 11px; color: var(--text-3); margin-top: 4px; }}

/* alerts */
.ui-alert {{ background: var(--raised); border: 1px solid var(--hairline); border-left: 3px solid var(--info);
  border-radius: 6px; padding: 12px 16px; margin: 4px 0 12px; }}
.ui-alert.warn {{ border-left-color: var(--warn); }} .ui-alert.fail {{ border-left-color: var(--fail); }}
.ui-alert.pass {{ border-left-color: var(--pass); }}
.ui-alert .h {{ display: flex; gap: 8px; align-items: baseline; font-size: 13px; font-weight: 600; }}
.ui-alert .b {{ font-size: 13px; line-height: 20px; color: var(--text-2); margin-top: 4px; {TNUM} }}

/* section rule */
.ui-section {{ display: flex; align-items: center; gap: 12px; margin: 28px 0 4px; }}
.ui-section span {{ font: 500 11px/14px var(--sans); text-transform: uppercase; letter-spacing: .08em; color: var(--text-2); white-space: nowrap; }}
.ui-section i {{ flex: 1; height: 1px; background: var(--hairline); }}

/* status bar */
.ui-status {{ margin-top: 32px; padding: 10px 0 0; border-top: 1px solid var(--hairline); font-size: 11px; line-height: 18px;
  color: var(--text-3); display: flex; flex-wrap: wrap; gap: 2px 0; {TNUM} }}
.ui-status span.cell + span.cell::before {{ content: "·"; margin: 0 10px; color: var(--hairline-strong); }}
.ui-status b {{ font-weight: 500; color: var(--text-2); }}
.ui-status .warn {{ color: var(--warn); }} .ui-status .fail {{ color: var(--fail); }} .ui-status .pass {{ color: var(--pass); }}

/* small inline graphics */
.ui-bullet {{ margin: 4px 0 14px; }}
.ui-bullet .row {{ display: flex; justify-content: space-between; font-size: 12px; color: var(--text-2); margin-bottom: 4px; {TNUM} }}
.ui-bullet .row b {{ color: var(--text); font-weight: 500; }}
.ui-legend {{ display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-2); margin-top: 6px; {TNUM} }}
.ui-legend i {{ display: inline-block; width: 8px; height: 8px; border-radius: 2px; margin-right: 6px; }}
dl.ui-kv {{ display: grid; grid-template-columns: max-content 1fr; gap: 6px 16px; margin: 0; padding: 0; font-size: 13px; }}
dl.ui-kv dt {{ color: var(--text-2); }} dl.ui-kv dd {{ margin: 0; color: var(--text); {TNUM} }}


/* bullet bars, weight bar, ERP number line (plain HTML/CSS) */
.ui-bullet .track {{ position: relative; height: 18px; }}
.ui-bullet .track::before {{ content: ""; position: absolute; left: 0; right: 0; top: 6px; height: 6px; background: var(--hairline); border-radius: 1px; }}
.ui-bullet .fill {{ position: absolute; left: 0; top: 6px; height: 6px; background: var(--data-1); border-radius: 1px; }}
.ui-bullet .tick {{ position: absolute; top: 0; width: 2px; height: 18px; margin-left: -1px; background: var(--accent); }}
.ui-wbar {{ display: flex; gap: 2px; height: 16px; border-radius: 2px; overflow: hidden; margin: 4px 0 2px; }}
.ui-hline {{ position: relative; height: 128px; margin: 6px 8px 0; font-size: 11px; {TNUM} }}
.ui-hline .axis {{ position: absolute; left: 0; right: 0; top: 96px; height: 1px; background: var(--hairline-strong); }}
.ui-hline .ticks span {{ position: absolute; top: 104px; transform: translateX(-50%); color: var(--text-3); }}
.ui-hline .band {{ position: absolute; right: 0; top: 30px; height: 66px; background: var(--raised); border: 1px solid var(--hairline); border-bottom: 0; }}
.ui-hline .band span {{ position: absolute; right: 6px; top: 4px; color: var(--text-3); white-space: nowrap; }}
.ui-hline .req {{ position: absolute; top: 18px; height: 78px; width: 2px; margin-left: -1px; background: var(--accent); }}
.ui-hline .req span {{ position: absolute; top: -18px; right: 6px; color: var(--accent); white-space: nowrap; font-weight: 500; }}
.ui-hline .gap {{ position: absolute; top: 66px; height: 0; border-top: 1px dashed var(--text-3); }}
.ui-hline .gap span {{ position: absolute; top: -18px; left: 50%; transform: translateX(-50%); color: var(--text-2); white-space: nowrap; }}
.ui-hline .dot {{ position: absolute; top: 60px; width: 12px; height: 12px; margin-left: -6px; border-radius: 50%; background: var(--data-1); box-shadow: 0 0 0 2px var(--surface); }}
.ui-hline .imp {{ position: absolute; top: 76px; margin-left: -6px; color: var(--text); white-space: nowrap; }}
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"] {{ padding: 12px 12px 32px; }}
  .ui-verdict {{ flex-direction: column; gap: 10px; padding: 16px; }}
  .ui-mast h1 {{ font-size: 26px; line-height: 32px; }}
}}
"""


def inject():
    """Add the design system's CSS to the page. A style-only st.html block takes no layout space."""
    st.html(f"<style>{CSS}</style>")


def _render(markup):
    st.html(f'<div class="ui">{markup}</div>')


def sentence(text):
    """First letter upper case, the rest unchanged."""
    text = str(text or "")
    return text[:1].upper() + text[1:]


def esc(value):
    return html.escape("" if value is None else str(value))


# --------------------------------------------------------------------------- formatters

MINUS = "−"
DASH = "—"


def _bad(x):
    return x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))


def _signed(text, x):
    return (MINUS + text.lstrip("-")) if x < 0 else text


def fmt_money(x, dp=2):
    return DASH if _bad(x) else _signed(f"${abs(x):,.{dp}f}", x)


def fmt_money_big(x):
    """USD millions in, "$4.3T" / "$812.4B" / "$950M" out."""
    if _bad(x):
        return DASH
    a = abs(x)
    text = f"${a / 1e6:,.1f}T" if a >= 1e6 else f"${a / 1e3:,.1f}B" if a >= 1e3 else f"${a:,.0f}M"
    return _signed(text, x)


def fmt_pct(x, dp=2):
    return DASH if _bad(x) else _signed(f"{abs(x):,.{dp}f}%", x)


def fmt_pp(x, dp=2):
    return DASH if _bad(x) else ("+" if x > 0 else MINUS if x < 0 else "") + f"{abs(x):.{dp}f} pp"


def fmt_bp(x):
    return DASH if _bad(x) else ("+" if x > 0 else MINUS if x < 0 else "") + f"{abs(x):,.0f} bp"


def fmt_delta(x, unit="%", dp=1):
    """Always signed: +2.5% / -63.5% (with a true minus)."""
    return DASH if _bad(x) else ("+" if x > 0 else MINUS if x < 0 else "") + f"{abs(x):,.{dp}f}{unit}"


def fmt_ratio(x, dp=2):
    return DASH if _bad(x) else f"{x:,.{dp}f}×"


def fmt_date(iso):
    """'2026-10-14' -> '14 Oct 2026'."""
    import datetime
    if not iso:
        return DASH
    try:
        return datetime.date.fromisoformat(str(iso)[:10]).strftime("%d %b %Y").lstrip("0")
    except ValueError:
        return str(iso)


# --------------------------------------------------------------------------- components

def pill(status, text):
    """A discrete state: pass / warn / fail / info / neutral, always glyph + word."""
    glyph = STATUS.get(status, "")
    return f'<span class="ui-pill {esc(status)}">{glyph + " " if glyph else ""}{esc(text)}</span>'


def masthead(eyebrow, title, subtitle, meta=(), statements=()):
    """Eyebrow, serif title, subtitle, meta row, and the required statements as a quiet notice line."""
    meta_html = '<span class="sep">·</span>'.join(f"{esc(k)} <b>{esc(v)}</b>" for k, v in meta)
    labels = ("AI use", "Not investment advice")
    notice = "".join(f'<span class="item"><span class="ui-lbl">{esc(labels[i] if i < 2 else "Note")}</span>'
                     f'<span>{esc(s)}</span></span>' for i, s in enumerate(statements))
    _render(f'<div class="ui-mast"><div class="ui-eyebrow">{esc(eyebrow)}</div><h1>{esc(title)}</h1>'
            f'<div class="sub">{esc(subtitle)}</div>'
            + (f'<div class="meta">{meta_html}</div>' if meta else "")
            + (f'<div class="notice">{notice}</div>' if statements else "") + "</div>")


def verdict_banner(eyebrow, headline, sub, pill_text, status):
    """The page's one bottom-line statement, directly under the masthead."""
    _render(f'<div class="ui-verdict"><div><div class="ui-eyebrow">{esc(eyebrow)}</div><h2>{esc(headline)}</h2>'
            f'<div class="sub">{esc(sub)}</div></div><div>{pill(status, pill_text)}</div></div>')


def strip(cells, asof=None):
    """Tear-sheet strip: [{"label", "value", "note"?, "status"?}], 5-7 cells."""
    out = []
    for c in cells:
        cls = f' {c["status"]}' if c.get("status") in ("pass", "warn", "fail") else ""
        out.append(f'<div class="c"><div class="ui-label">{esc(c["label"])}</div><div class="val{cls}">{esc(c["value"])}</div>'
                   + (f'<div class="note">{esc(c["note"])}</div>' if c.get("note") else "") + "</div>")
    if asof:
        out.append(f'<div class="c"><div class="ui-label">As of</div><div class="note" style="margin-top:6px">{esc(asof)}</div></div>')
    _render(f'<div class="ui-strip">{"".join(out)}</div>')


def table_html(columns, rows, highlight=None):
    """Ruled table. columns: [{"key", "label", "align": "right"|"left", "kind": "text"|"num"|"pill"|"mono"|"wrap"|"src"}].
    A "pill" cell takes a (status, text) tuple. None renders as an em dash. highlight: row index or set of indexes."""
    hl = {highlight} if isinstance(highlight, int) else set(highlight or ())
    head = "".join(f'<th class="{"l" if c.get("align", "right") == "left" else ""}">{esc(c["label"])}</th>' for c in columns)
    body = []
    for i, row in enumerate(rows):
        cells = []
        for c in columns:
            v, kind = row.get(c["key"]), c.get("kind", "text")
            cls = ["l"] if c.get("align", "right") == "left" else []
            if kind == "pill":
                content = DASH if not v else pill(*v)
                cls.append("nowrap")
            elif kind == "html":
                content = DASH if v is None else v
            else:
                content = DASH if v is None or v == "" else esc(v)
                cls += {"wrap": ["wrapcell"], "src": ["src"], "mono": ["mono"]}.get(kind, ["nowrap"])
            cells.append(f'<td class="{" ".join(cls)}">{content}</td>')
        body.append(f'<tr class="{"hl" if i in hl else ""}">{"".join(cells)}</tr>')
    return f'<div class="wrap"><table class="t"><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def table(columns, rows, highlight=None):
    _render(table_html(columns, rows, highlight))


def ledger(rows):
    """Decision ledger: [{"item", "status", "pill_text", "basis", "source"}]."""
    table([{"key": "item", "label": "Decision", "align": "left"},
           {"key": "state", "label": "State", "align": "left", "kind": "pill"},
           {"key": "basis", "label": "Basis", "align": "left", "kind": "wrap"},
           {"key": "source", "label": "Source", "align": "left", "kind": "src"}],
          [{"item": r["item"], "state": (r["status"], r["pill_text"]), "basis": r["basis"], "source": r["source"]}
           for r in rows])


@contextmanager
def panel(key, title, sub=None, asof=None, source=None):
    """A bordered panel with a header row. Use as:  with ui.panel("curve", "Title", "units"): st.altair_chart(...)"""
    with st.container(key=f"pnl_{key}"):
        right = (esc(asof) if asof else "") + (f' <span class="ui-lbl">{esc(source)}</span>' if source else "")
        _render(f'<div class="ui-ph"><div><div class="t">{esc(title)}</div>'
                + (f'<div class="s">{esc(sub)}</div>' if sub else "") + f'</div><div class="r">{right}</div></div>')
        yield


def kpi_row(items):
    """[{"label", "value", "delta"?, "delta_status"?, "context"?}], at most 5 tiles."""
    tiles = []
    for k in items:
        d = (f'<div><span class="d {esc(k.get("delta_status") or "")}">{esc(k["delta"])}</span></div>'
             if k.get("delta") else "")
        tiles.append(f'<div class="ui-kpi"><div class="ui-label">{esc(k["label"])}</div><div class="val">{esc(k["value"])}</div>{d}'
                     + (f'<div class="ctx">{esc(k["context"])}</div>' if k.get("context") else "") + "</div>")
    _render(f'<div class="ui-kpis">{"".join(tiles)}</div>')


def alert(level, title, body=""):
    """info / warn / fail / pass notice with the numbers that triggered it. Replaces st.info/success/warning/error."""
    word = {"info": "Note", "warn": "Warning", "fail": "Breach", "pass": "OK"}.get(level, "Note")
    _render(f'<div class="ui-alert {esc(level)}"><div class="h">{pill(level, word)}<span>{esc(title)}</span></div>'
            + (f'<div class="b">{esc(body)}</div>' if body else "") + "</div>")


def whatif_banner(changes):
    alert("warn", "What-if active: not the frozen result", " · ".join(changes))


def section(label):
    _render(f'<div class="ui-section"><span>{esc(label)}</span><i></i></div>')


def paragraph(text, muted=False):
    _render(f'<p class="ui-p{" muted" if muted else ""}">{esc(text)}</p>')


def note(text):
    _render(f'<div class="ui-note">{esc(text)}</div>')


def kv(pairs):
    """Definition list: [(label, value)]."""
    _render('<dl class="ui-kv">' + "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in pairs) + "</dl>")


def status_bar(cells):
    """[(label, value, status-or-None)]; the last cell is always the not-advice line."""
    parts = [f'<span class="cell">{esc(k)} <b class="{esc(s or "")}">{esc(v)}</b></span>' if k else
             f'<span class="cell {esc(s or "")}">{esc(v)}</span>' for k, v, s in cells]
    parts.append('<span class="cell">Educational capstone, not investment advice</span>')
    _render(f'<div class="ui-status">{"".join(parts)}</div>')


def bullet(label, value, target, unit="%", better="higher", domain=None, target_label="target"):
    """A bullet bar: value bar vs a target tick. better='higher' or 'lower' decides meets/misses."""
    lo, hi = domain or (0, max(value, target) * 1.25)
    span = (hi - lo) or 1
    pos = lambda x: max(0.0, min(100.0, (x - lo) / span * 100))
    ok = value >= target if better == "higher" else value <= target
    _render(f'<div class="ui-bullet"><div class="row"><span>{esc(label)}</span>'
            f'<span><b>{value:.2f}{esc(unit)}</b> vs {esc(target_label)} {target:.2f}{esc(unit)} · {fmt_pp(value - target)} '
            f'{pill("pass" if ok else "fail", "meets" if ok else "misses")}</span></div>'
            f'<div class="track" role="img" aria-label="{esc(label)}: {value:.2f}{esc(unit)} vs {esc(target_label)} '
            f'{target:.2f}{esc(unit)}"><div class="fill" style="width:{pos(value):.2f}%"></div>'
            f'<div class="tick" style="left:{pos(target):.2f}%"></div></div></div>')


def weight_bar(weights):
    """One stacked bar of portfolio weights in the fixed asset colours, with a legend line."""
    total = sum(w for w in weights.values() if w) or 1
    segs = "".join(f'<div style="width:{w / total * 100:.3f}%;background:{ASSET_COLORS.get(t, T["data2"])}" '
                   f'title="{esc(t)} {w:.0f}%"></div>' for t, w in weights.items() if w)
    legend = "".join(f'<span><i style="background:{ASSET_COLORS.get(t, T["data2"])}"></i>{esc(t)} {w:.0f}%</span>'
                     for t, w in weights.items())
    _render(f'<div class="ui-wbar" role="img" aria-label="weights">{segs}</div><div class="ui-legend">{legend}</div>')


def hurdle_line(implied, required, top=6.0):
    """ERP number line (HTML): the band where NVDA would meet the hurdle, the brass required ERP,
    the blue ERP the price implies and the gap between them."""
    top = max(top, (implied or 0) + 0.75, required + 0.75)
    pos = lambda x: max(0.0, min(100.0, x / top * 100))
    ticks = "".join(f'<span style="left:{pos(t):.2f}%">{t:g}%</span>' for t in range(0, int(top) + 1))
    parts = [f'<div class="band" style="left:{pos(required):.2f}%"><span>Meets hurdle</span></div>',
             f'<div class="req" style="left:{pos(required):.2f}%"><span>Reserve needs {fmt_pct(required)}</span></div>']
    if implied is not None:
        a, b = sorted((pos(implied), pos(required)))
        parts += [f'<div class="gap" style="left:{a:.2f}%;width:{b - a:.2f}%"><span>{fmt_pp(implied - required)}</span></div>',
                  f'<div class="dot" style="left:{pos(implied):.2f}%"></div>',
                  f'<div class="imp" style="left:{pos(implied):.2f}%">Price implies {fmt_pct(implied)}</div>']
    _render(f'<div class="ui-hline" role="img" aria-label="Price implies {fmt_pct(implied)}; reserve needs '
            f'{fmt_pct(required)}"><div class="axis"></div>{"".join(parts)}<div class="ticks">{ticks}</div></div>')


# --------------------------------------------------------------------------- charts (Altair)

@alt.theme.register("capstone", enable=True)
def _altair_theme():
    return alt.theme.ThemeConfig({"config": {
        "background": "transparent", "font": "Inter", "view": {"stroke": None},
        "axis": {"labelColor": T["text3"], "labelFontSize": 11, "titleColor": T["text2"], "titleFontSize": 11,
                 "titleFontWeight": 500, "gridColor": T["grid"], "gridDash": [2, 3], "domainColor": T["hairline_strong"],
                 "ticks": False, "labelPadding": 6, "tickCount": 5},
        "axisX": {"grid": False}, "axisY": {"domain": False},
        "legend": {"labelColor": T["text2"], "titleColor": T["text2"], "labelFontSize": 11, "titleFontSize": 11},
        "range": {"category": [T["data1"], T["data2"], "#8C7CF0", "#C7D0DC", "#4A5566"]},
        "line": {"strokeWidth": 2}, "point": {"size": 70, "filled": True},
        "text": {"fontSize": 11, "color": T["text2"], "font": "Inter"},
    }})


def chart(c, height=None):
    """Render an Altair chart with the capstone theme (Streamlit's own theme off)."""
    st.altair_chart(c.properties(height=height) if height else c, width="stretch", theme=None)


def value_curve_chart(curve, price, hurdle_erp, hurdle_price, implied_erp=None, height=300):
    """NVDA DCF value vs ERP: subject line, dashed price rule, brass hurdle rule and dot, blue implied dot."""
    import pandas as pd
    df = pd.DataFrame([{"erp": p["erp_pct"], "value": p["value_per_share"]} for p in curve if p["value_per_share"] is not None])
    x = alt.X("erp:Q", title="Equity risk premium (%)", scale=alt.Scale(domain=[0, 8], nice=False))
    y = alt.Y("value:Q", title=None, axis=alt.Axis(orient="right", format="$,.0f"))
    tip = [alt.Tooltip("erp:Q", title="ERP (%)", format=".2f"), alt.Tooltip("value:Q", title="DCF value", format="$,.2f")]
    line = alt.Chart(df).mark_line(color=T["data1"]).encode(x=x, y=y, tooltip=tip)
    price_rule = alt.Chart(pd.DataFrame({"value": [price]})).mark_rule(color=T["text2"], strokeDash=[4, 4], strokeWidth=1).encode(y="value:Q")
    price_lbl = alt.Chart(pd.DataFrame({"erp": [8], "value": [price], "t": [f"Price {fmt_money(price)}"]})).mark_text(
        align="right", dy=-8, color=T["text2"]).encode(x=x, y=y, text="t:N")
    layers = [line, price_rule, price_lbl]
    if hurdle_erp is not None and hurdle_price is not None:
        h = pd.DataFrame({"erp": [hurdle_erp], "value": [hurdle_price],
                          "t": [f"Reserve needs {fmt_pct(hurdle_erp)} → {fmt_money(hurdle_price)}"]})
        layers += [alt.Chart(h).mark_rule(color=T["accent"], strokeWidth=1).encode(x=x),
                   alt.Chart(h).mark_point(color=T["accent"], stroke=T["surface"], strokeWidth=2).encode(x=x, y=y, tooltip=tip),
                   alt.Chart(h).mark_text(align="left", dx=8, dy=-10, color=T["accent"]).encode(x=x, y=y, text="t:N")]
    if implied_erp is not None:
        i = pd.DataFrame({"erp": [implied_erp], "value": [price], "t": [f"Price implies {fmt_pct(implied_erp)}"]})
        layers += [alt.Chart(i).mark_point(color=T["data1"], stroke=T["surface"], strokeWidth=2).encode(x=x, y=y, tooltip=tip),
                   alt.Chart(i).mark_text(align="left", dx=8, dy=14, color=T["text"]).encode(x=x, y=y, text="t:N")]
    return alt.layer(*layers).properties(height=height)


def range_bar_chart(ranges, points=(), price=None, hurdle_price=None, height=None):
    """Football field on one USD axis.
    ranges: [{"label", "low", "high", "base"?}] drawn as slate bars with a base tick;
    points: [{"label", "value"}] drawn as blue dots; price = dashed rule; hurdle_price = brass rule."""
    import pandas as pd
    order = [r["label"] for r in ranges] + [p["label"] for p in points]
    rows = [dict(r) for r in ranges]
    vals = [v for r in ranges for v in (r["low"], r["high"])] + [p["value"] for p in points]
    vals += [v for v in (price, hurdle_price) if v is not None]
    hi = max(vals) * 1.12 if vals else 1
    x = alt.X("low:Q", title="USD per share", scale=alt.Scale(domain=[0, hi], nice=False), axis=alt.Axis(format="$,.0f"))
    y = alt.Y("label:N", sort=order, title=None, axis=alt.Axis(labelLimit=220, labelColor=T["text2"], labelFontSize=12))
    layers = []
    if rows:
        df = pd.DataFrame(rows)
        tip = [alt.Tooltip("label:N", title=" "), alt.Tooltip("low:Q", format="$,.2f", title="Low"),
               alt.Tooltip("high:Q", format="$,.2f", title="High")]
        layers.append(alt.Chart(df).mark_bar(color=T["data2"], height=14, cornerRadius=2).encode(x=x, x2="high:Q", y=y, tooltip=tip))
        layers.append(alt.Chart(df.assign(t=df["low"].map(fmt_money))).mark_text(align="right", dx=-6, color=T["text2"]).encode(
            x="low:Q", y=y, text="t:N"))
        layers.append(alt.Chart(df.assign(t=df["high"].map(fmt_money))).mark_text(align="left", dx=6, color=T["text2"]).encode(
            x="high:Q", y=y, text="t:N"))
        if "base" in df:
            b = df.dropna(subset=["base"]).assign(t=lambda d: "Base " + d["base"].map(fmt_money))
            layers.append(alt.Chart(b).mark_tick(color=T["text"], thickness=2, size=22).encode(x="base:Q", y=y))
            layers.append(alt.Chart(b).mark_text(dy=-16, color=T["text"]).encode(x="base:Q", y=y, text="t:N"))
    if points:
        pdf = pd.DataFrame([{"label": p["label"], "low": p["value"], "t": fmt_money(p["value"])} for p in points])
        layers.append(alt.Chart(pdf).mark_point(color=T["data1"], stroke=T["surface"], strokeWidth=2, size=90).encode(
            x=x, y=y, tooltip=[alt.Tooltip("label:N", title=" "), alt.Tooltip("low:Q", format="$,.2f", title="Value")]))
        layers.append(alt.Chart(pdf).mark_text(align="left", dx=9, color=T["text"]).encode(x=x, y=y, text="t:N"))
    if price is not None:
        pr = pd.DataFrame({"low": [price], "t": [f"Price {fmt_money(price)}"]})
        layers.append(alt.Chart(pr).mark_rule(color=T["text2"], strokeDash=[4, 4]).encode(x="low:Q"))
        layers.append(alt.Chart(pr).mark_text(align="right", baseline="top", dx=-6, y=2, color=T["text2"]).encode(
            x="low:Q", text="t:N"))
    if hurdle_price is not None:
        layers.append(alt.Chart(pd.DataFrame({"low": [hurdle_price]})).mark_rule(color=T["accent"]).encode(x="low:Q"))
    n = len(order)
    return alt.layer(*layers).properties(height=height or max(90, 46 * n + 30))


def price_history_chart(prices, analysis_date, dcf_low, dcf_high, break_even=None, points=(), events=(), height=320):
    """NVDA closes over time: the DCF low-high band (slate), the break-even price (brass), a dashed rule at
    the analysis date, filings as thin labelled rules, and labelled dots at the key points."""
    import pandas as pd
    df = pd.DataFrame([{"date": d, "close": c} for d, c in prices])
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0, tickCount=8))
    y = alt.Y("close:Q", title=None, axis=alt.Axis(orient="right", format="$,.0f"),
              scale=alt.Scale(domain=[0, max(df["close"].max(), dcf_high) * 1.12], nice=False))
    first, last = df["date"].iloc[0], df["date"].iloc[-1]
    band = alt.Chart(pd.DataFrame({"date": [first], "date2": [last], "close": [dcf_low], "close2": [dcf_high]})).mark_rect(
        color=T["data2"], opacity=0.18).encode(x="date:T", x2="date2:T", y=y, y2="close2:Q")
    band_lbl = alt.Chart(pd.DataFrame({"date": [first], "close": [dcf_high], "t": [f"DCF range {fmt_money(dcf_low, 0)}–{fmt_money(dcf_high, 0)}"]})).mark_text(
        align="left", dx=4, dy=10, color=T["text3"]).encode(x="date:T", y="close:Q", text="t:N")
    layers = [band, band_lbl]
    if break_even is not None:
        be = pd.DataFrame({"close": [break_even], "date": [first], "t": [f"Break-even at the reserve's ERP {fmt_money(break_even)}"]})
        layers += [alt.Chart(be).mark_rule(color=T["accent"]).encode(y="close:Q"),
                   alt.Chart(be).mark_text(align="left", dx=4, dy=-7, color=T["accent"]).encode(x="date:T", y="close:Q", text="t:N")]
    asof = pd.DataFrame({"date": [analysis_date], "t": ["Analysis date"]})
    layers += [alt.Chart(asof).mark_rule(color=T["text2"], strokeDash=[4, 4]).encode(x="date:T"),
               alt.Chart(asof).mark_text(align="left", dx=4, y=8, color=T["text2"]).encode(x="date:T", text="t:N")]
    if events:
        ev = pd.DataFrame([{"date": e["date"], "t": e["label"]} for e in events])
        ev["row"] = [22 + 14 * (i % 3) for i in range(len(ev))]
        layers += [alt.Chart(ev).mark_rule(color=T["hairline_strong"]).encode(x="date:T", tooltip=["t:N"]),
                   alt.Chart(ev).mark_text(align="left", dx=4, color=T["text3"]).encode(x="date:T", y=alt.Y("row:Q", scale=None), text="t:N")]
    tip = [alt.Tooltip("date:T", format="%d %b %Y", title="Date"), alt.Tooltip("close:Q", format="$,.2f", title="Close")]
    layers.append(alt.Chart(df).mark_line(color=T["data1"]).encode(x=x, y=y, tooltip=tip))
    if points:
        pts = pd.DataFrame([{"date": q["date"], "close": q["close"], "t": q["label"]} for q in points])
        layers += [alt.Chart(pts).mark_point(color=T["data1"], stroke=T["surface"], strokeWidth=2, size=80).encode(x=x, y=y, tooltip=tip),
                   alt.Chart(pts).mark_text(align="center", dy=-12, color=T["text"]).encode(x=x, y=y, text="t:N")]
    return alt.layer(*layers).properties(height=height)


def frontier_chart(frontier, base_beta, blume_beta, base_fy2031_bn, height=300):
    """Reverse stress: FY2031 revenue NVDA would need (USD bn) at each beta, against the base forecast (slate rule)."""
    import pandas as pd
    df = pd.DataFrame([{"beta": f["beta"], "rev": f["fy2031_revenue"] / 1e3, "shift": f["growth_shift_pp"]}
                       for f in frontier if f["solved"]])
    x = alt.X("beta:Q", title="Beta", scale=alt.Scale(zero=False, nice=False, padding=12))
    y = alt.Y("rev:Q", title=None, axis=alt.Axis(orient="right", format="$,.0f", labelExpr="'$' + format(datum.value, ',.0f') + 'B'"),
              scale=alt.Scale(domain=[0, df["rev"].max() * 1.12], nice=False))
    tip = [alt.Tooltip("beta:Q", format=".3f", title="Beta"), alt.Tooltip("rev:Q", format="$,.0f", title="FY2031 revenue, $B"),
           alt.Tooltip("shift:Q", format="+.1f", title="Growth shift, pp/yr")]
    base = pd.DataFrame({"rev": [base_fy2031_bn], "beta": [df["beta"].min()], "t": [f"Base forecast ${base_fy2031_bn:,.0f}B"]})
    marks = df[df["beta"].isin([base_beta, blume_beta])].copy()
    marks["t"] = marks["beta"].map(lambda b: f"Own beta {b:.3f}" if abs(b - base_beta) < 1e-9 else f"Blume {b:.3f}")
    return alt.layer(
        alt.Chart(base).mark_rule(color=T["data2"], strokeDash=[4, 4]).encode(y="rev:Q"),
        alt.Chart(base).mark_text(align="left", dx=4, dy=-8, color=T["text2"]).encode(x="beta:Q", y="rev:Q", text="t:N"),
        alt.Chart(df).mark_line(color=T["data1"]).encode(x=x, y=y, tooltip=tip),
        alt.Chart(marks).mark_point(color=T["data1"], stroke=T["surface"], strokeWidth=2, size=90).encode(x=x, y=y, tooltip=tip),
        alt.Chart(marks).mark_text(align="right", dx=-10, dy=-8, color=T["text"]).encode(x=x, y=y, text="t:N"),
    ).properties(height=height)


def rolling_erp_chart(rows, hurdle_erp, anchor_steps=(), events=(), height=280):
    """Implied ERP at each close since the analysis date vs the reserve's break-even (brass) and the market-wide
    ERP as monthly steps (slate; months after the as-of date dashed)."""
    import pandas as pd
    df = pd.DataFrame([{"date": r["date"], "erp": r["implied_erp_pct"], "close": r["close"]} for r in rows if r["implied_erp_pct"] is not None])
    top = max(df["erp"].max(), hurdle_erp, *(a["erp_pct"] for a in anchor_steps)) * 1.15 if anchor_steps else max(df["erp"].max(), hurdle_erp) * 1.15
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0, tickCount=7))
    y = alt.Y("erp:Q", title=None, scale=alt.Scale(domain=[0, top], nice=False),
              axis=alt.Axis(orient="right", labelExpr="format(datum.value, '.1f') + '%'"))
    first, last = df["date"].iloc[0], df["date"].iloc[-1]
    hr = pd.DataFrame({"erp": [hurdle_erp], "date": [first], "t": [f"Reserve needs {fmt_pct(hurdle_erp)}"]})
    layers = [alt.Chart(hr).mark_rule(color=T["accent"]).encode(y="erp:Q"),
              alt.Chart(hr).mark_text(align="left", dx=4, dy=-7, color=T["accent"]).encode(x="date:T", y="erp:Q", text="t:N")]
    if anchor_steps:
        steps = []
        for i, a in enumerate(anchor_steps):
            start = max(a["date"], first)
            end = anchor_steps[i + 1]["date"] if i + 1 < len(anchor_steps) else last
            if end < first:
                continue
            steps.append({"date": start, "date2": min(end, last), "erp": a["erp_pct"], "later": a.get("later", False),
                          "t": f"Market-wide {fmt_pct(a['erp_pct'])}" + (" (later, comparison only)" if a.get("later") else "")})
        st_df = pd.DataFrame(steps)
        layers += [alt.Chart(st_df).mark_rule(color=T["data2"], strokeWidth=2).encode(
                       x="date:T", x2="date2:T", y="erp:Q", strokeDash=alt.condition("datum.later", alt.value([4, 3]), alt.value([1, 0])),
                       tooltip=["t:N"]),
                   alt.Chart(st_df.iloc[:1]).mark_text(align="left", dx=4, dy=-7, color=T["text2"]).encode(x="date:T", y="erp:Q", text="t:N")]
    if events:
        ev = pd.DataFrame([{"date": e["date"], "t": e["label"]} for e in events])
        layers += [alt.Chart(ev).mark_rule(color=T["hairline_strong"]).encode(x="date:T", tooltip=["t:N"])]
    tip = [alt.Tooltip("date:T", format="%d %b %Y", title="Date"), alt.Tooltip("erp:Q", format=".2f", title="Implied ERP, %"),
           alt.Tooltip("close:Q", format="$,.2f", title="Close")]
    layers += [alt.Chart(df).mark_line(color=T["data1"]).encode(x=x, y=y, tooltip=tip),
               alt.Chart(df).mark_point(color=T["data1"], size=18, filled=True).encode(x=x, y=y, tooltip=tip)]
    return alt.layer(*layers).properties(height=height)

