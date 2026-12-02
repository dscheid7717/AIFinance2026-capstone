"""Ask the analysis: a guarded AI analyst that explains the integrated analysis with the system's own engines.

Runs as a page of app.py (st.navigation) or alone:   streamlit run agent_page.py

Every number comes from agent.py's read-only tools (wrapping integration.py); the guard in agent.py checks
each answer before it is shown as checked. The page never shows or logs the API key. Without a key it runs
offline: the suggested questions are answered by fixed templates from the same tools and the same guard.
"""

import html
import json
import pathlib
import re
import sys

import streamlit as st

ROOT = pathlib.Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import agent  # noqa: E402
import integration  # noqa: E402  (the two required statements)
import ui  # noqa: E402  (shared design system: display only)

st.set_page_config(page_title="Ask the analysis · Capstone", layout="wide")
ui.inject()

KEY = agent.api_key()                     # read from .env; never displayed
LIVE = KEY is not None
MODE = "Live · GenAI Studio" if LIVE else "Offline · fixed templates"
MODEL = agent.MODEL if LIVE else "none (offline)"
LIVE_EXTRA = ["If NVDA's price were $80, would it meet the hurdle?",
              "How does Damodaran's market-wide ERP compare with the reserve's break-even ERP?"]
SUGGESTED = [p["question"] for p in agent.PRESETS] + (LIVE_EXTRA if LIVE else [])

st.session_state.setdefault("agent_turns", [])


def _pick():
    st.session_state["agent_pending"] = st.session_state.get("agent_pill")
    st.session_state["agent_pill"] = None


def _clear():
    st.session_state["agent_turns"] = []


def _md(answer):
    """Answer text for st.markdown: no LaTeX from $ signs, citations as small code badges."""
    text = answer.replace("$", "\\$")
    return re.sub(r"\[T(\d+)\]", r" `T\1`", text)


def _cell(value):
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= 160 else text[:157] + "…"


def _result_table(result):
    if not isinstance(result, dict):
        ui.note(_cell(result))
        return
    ui.table([{"key": "k", "label": "Field", "align": "left"}, {"key": "v", "label": "Value", "align": "left", "kind": "wrap"}],
             [{"k": k, "v": _cell(v)} for k, v in result.items()])


def _tool_steps(res):
    calls = res["tool_calls"]
    errors = sum(1 for c in calls if isinstance(c["result"], dict) and "error" in c["result"])
    label = (f"{len(calls)} tool call{'s' if len(calls) != 1 else ''}"
             + (f" · {errors} returned an error" if errors else "")
             + f" · {res['mode']}" + (f" · {res['http_calls']} model call(s)" if res["mode"] == "live" else ""))
    with st.status(label, state="error" if errors else "complete", expanded=False):
        if not calls:
            ui.note("No tool was called.")
        for c in calls:
            st.markdown(f"**{c['ref']}** `{c['name']}({json.dumps(c['args'])})`")
            _result_table(c["result"])


def _checks(res):
    with st.expander("How this answer was checked"):
        if res["checks"]:
            ui.table([{"key": "check", "label": "Check (code, not AI)", "align": "left"},
                      {"key": "state", "label": "Result", "align": "left", "kind": "pill"},
                      {"key": "detail", "label": "Detail", "align": "left", "kind": "wrap"}],
                     [{"check": c["check"], "state": ("pass", "pass") if c["passed"] else ("fail", "fail"),
                       "detail": c["detail"]} for c in res["checks"]])
        ui.kv([("Mode", res["mode"] + (f" ({res['offline_reason']})" if res.get("offline_reason") else "")),
               ("Model", res["model"]), ("Temperature", str(agent.TEMPERATURE)),
               ("Tool rounds / model calls", f"{res['rounds']} / {res['http_calls']} (limits {agent.MAX_TOOL_ROUNDS} / "
                                             f"{agent.MAX_HTTP_CALLS})"),
               ("Logged to", "output/agent_log.jsonl (no key, no model reasoning)")])
        ui.note("Every number must equal a value in this turn's tool results at the digits shown, and match the kind of "
                "field it describes; numbers typed in the question do not count. Decision words must agree with the "
                "results; any buy/sell/hold-type statement is rejected. Definitions come from docs/agent-glossary.json.")


def render_turn(turn):
    res = turn["result"]
    with st.chat_message("user"):
        st.text(turn["question"])
    with st.chat_message("assistant"):
        _tool_steps(res)
        if res["answer"] is None:
            if res["mode"] == "offline":
                ui.alert("info", "Offline mode answers the suggested questions only",
                         res.get("stopped") or "Pick one of the suggested questions above.")
            else:
                ui.alert("fail", "No answer", "; ".join(res["guard_errors"]) or "The model returned nothing usable.")
        elif res["accepted"]:
            st.html(f'<div class="ui">{ui.pill("pass", "Checked")}'
                    + (f' <span class="ui-lbl">Offline template</span>' if res["mode"] == "offline" else "")
                    + "</div>")
            st.markdown(_md(res["answer"]))
        else:
            st.html(f'<div class="ui">{ui.pill("fail", "Rejected")}</div>')
            ui.alert("fail", "Rejected by the guard: not an answer", " · ".join(res["guard_errors"]))
            st.html('<div class="ui" style="opacity:.5"><p class="ui-p" style="white-space:pre-wrap">'
                    + html.escape(res["answer"]) + "</p></div>")
            ui.note("Raw tool results for this question (what the system actually says):")
            for c in res["tool_calls"]:
                st.markdown(f"**{c['ref']}** `{c['name']}`")
                _result_table(c["result"])
        if res.get("live_error"):
            ui.note(f"Live model unavailable this turn, answered offline: {res['live_error']}")
        if res["glossary"]:
            ui.note("Defined terms, from the system's glossary (DRAFT, Drew to review), not the model's words:")
            ui.kv([(g["term"], g["definition"]) for g in res["glossary"]])
        _checks(res)


# ------------------------------------------------------------------ page

ui.masthead(
    "COMMITTEE ANALYST · AI", "Ask the analysis",
    "Ask about the integrated NVDA and foundation-reserve analysis. A model calls the system's own engines, "
    "cites each result, and code checks every number before the answer is shown.",
    meta=[("Mode", MODE), ("Model", MODEL), ("Tools", f"{len(agent.TOOLS)} read-only"), ("Analysis as of", "14 Oct 2026")],
    statements=integration.STATEMENTS)
ui.alert("info", "The model explains Drew's analysis using the system's own engines; it cannot make or change the "
                 "decision; every number is checked",
         "Answers cite tool results as T1, T2 … An answer that fails a check is shown as rejected, next to the raw results. "
         "What-ifs change only the shared ERP or NVDA's price.")
if not LIVE:
    ui.alert("warn", "Offline mode: no GenAI Studio key found",
             "The suggested questions are answered by fixed templates from the same tools, through the same guard. "
             "Add GENAI_STUDIO_API_KEY to .env to use the live model.")

st.pills("Suggested questions", SUGGESTED, key="agent_pill", on_change=_pick)

for t in st.session_state["agent_turns"]:
    render_turn(t)

typed = st.chat_input("Ask about the analysis…" if LIVE else "Offline: ask one of the suggested questions…",
                      max_chars=agent.MAX_QUESTION_CHARS, submit_mode="disable")
question = typed or st.session_state.pop("agent_pending", None)
if question:
    history = []
    for t in st.session_state["agent_turns"][-2:]:
        if t["result"]["accepted"]:
            history += [{"role": "user", "content": t["question"]}, {"role": "assistant", "content": t["result"]["answer"]}]
    with st.chat_message("user"):
        st.text(question)
    with st.chat_message("assistant"):
        with st.status("Working: the model is choosing tools…" if LIVE else "Running the tools…", expanded=True) as box:
            def on_event(ev):
                if ev["type"] == "tool":
                    st.markdown(f"**{ev['ref']}** `{ev['name']}({json.dumps(ev['args'])})`")
            result = agent.ask(question, history, KEY, on_event=on_event)
            box.update(label="Done", state="complete")
    st.session_state["agent_turns"].append({"question": question, "result": result})
    st.rerun()

if st.session_state["agent_turns"]:
    st.button("Clear conversation", on_click=_clear)

turns = st.session_state["agent_turns"]
checked = sum(1 for t in turns if t["result"]["accepted"])
ui.status_bar([("Mode", MODE, "pass" if LIVE else "warn"), ("Model", MODEL, None),
               ("Answers checked", f"{checked} of {len(turns)}", None),
               ("Audit log", "output/agent_log.jsonl", None)])
