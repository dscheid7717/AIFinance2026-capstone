"""The system's generative-AI component: read NVIDIA's latest 10-Q and check it against the triggers.

FIN 43900 Capstone. Author: Drew Scheiderer. Education, not investment advice.

The work the AI does that the code cannot: read the filing's prose and tables as written, pick out
the quarter's revenue, prior-year revenue, gross profit, inventory and excess purchase obligations,
and judge whether NVIDIA's export-control disclosure has changed since the Q2 10-Q. Each answer has
to come with the exact passage it was taken from.

The guard (`guard`), before anything reaches the decision:
  - the reply must be JSON in the fixed shape, with every required field;
  - every quote must appear word for word in the filing text (whitespace ignored);
  - every number must appear inside its own quote;
  - invariants: revenue > gross profit > 0, inventory > 0;
  - the export-control status must be one of holds / weakened / breached.
A reply that fails any of these is REJECTED and changes nothing. The trigger thresholds are then
applied by code (`evaluate_triggers`), not by the AI.

Routes:
  python genai.py --fetch                  download the latest 10-Q from SEC EDGAR (needs SEC_USER_AGENT)
  python genai.py --models                 list the GenAI Studio models your key can use
  python genai.py --run                    call GenAI Studio (needs GENAI_STUDIO_API_KEY)
  python genai.py --manual-prompt          write the exact prompt for the manual protocol
  python genai.py --manual-check FILE      guard a reply pasted from the GenAI Studio web chat
  python genai.py --check                  re-run the guard on the saved reading
"""

import datetime
import hashlib
import html.parser
import json
import math
import os
import pathlib
import re
import sys
import time

from components import corporate

ROOT = pathlib.Path(__file__).resolve().parent
DATA = ROOT / "data"
OUTPUT = ROOT / "output"
FILING_TEXT = DATA / "nvda_latest_10q.txt"
FILING_META = DATA / "nvda_latest_10q.json"
RECORD = OUTPUT / "genai_monitoring.json"
PROMPT_FILE = OUTPUT / "genai_prompt.txt"

API_URL = "https://genai.rcac.purdue.edu/api/chat/completions"
MODELS_URL = "https://genai.rcac.purdue.edu/api/models"
DEFAULT_MODEL = "gpt-oss:120b"     # override with GENAI_STUDIO_MODEL in .env
NVIDIA_CIK = "0001045810"
# Note (2026-12-01): the newest 10-Q on EDGAR is still Q2 FY2027 (filed 2026-08-26), the one the
# corporate forecast already uses. Reading it is a known-answer test (Q2 revenue 96,221); rerun
# --fetch and --run once the Q3 FY2027 10-Q is filed.
KNOWN_PERIOD = "2026-07-26"

# Thresholds come from the corporate component's written triggers, not from the AI.
REVENUE_WATCH_FLOOR = 90_000.0                         # DRIVER_RECORD: Q3 below 90,000 lowers the growth path
GROSS_MARGIN_FLOOR = corporate.GROSS_MARGIN_FLOOR      # 67%: the do-not-initiate floor
GROSS_MARGIN_PATH = corporate.BASE_INPUTS["gross_margin"][0]   # 75.0%: FY2027E forecast margin
PURCHASE_OBLIGATION_RATIO = 0.128                      # Lab 12 trigger: excess obligations / inventory
STATUSES = ("holds", "weakened", "breached")
FACTS = ("revenue_quarter", "revenue_prior_year_quarter", "gross_profit_quarter", "inventory",
         "excess_purchase_obligations")
OPTIONAL_FACTS = ("excess_purchase_obligations",)
EXCERPT_KEYWORDS = ["Cost of revenue", "Gross profit", "Total inventories", "Inventories",
                    "purchase obligations", "export control", "license requirement"]


class GenAIError(RuntimeError):
    pass


# --------------------------------------------------------------------------- environment

def load_env(path=ROOT / ".env"):
    """Read KEY=VALUE lines from .env into os.environ (no extra package needed)."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# --------------------------------------------------------------------------- the filing

class _TextExtractor(html.parser.HTMLParser):
    """HTML -> plain text. Skips scripts, styles and the hidden inline-XBRL header."""
    BLOCKS = {"p", "div", "br", "tr", "li", "table", "h1", "h2", "h3", "h4"}
    SKIP = {"script", "style", "ix:header"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip_depth = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag in self.BLOCKS:
            self.parts.append("\n")
        elif tag in ("td", "th"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def html_to_text(markup):
    parser = _TextExtractor()
    parser.feed(markup)
    text = "".join(parser.parts).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def fetch_latest_10q(user_agent, get=None):
    """Download the newest NVIDIA 10-Q from EDGAR; save its text and where it came from."""
    if get is None:
        import requests
        get = requests.get
    headers = {"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"}
    index = get(f"https://data.sec.gov/submissions/CIK{NVIDIA_CIK}.json", headers=headers, timeout=60)
    index.raise_for_status()
    recent = index.json()["filings"]["recent"]
    rows = [dict(zip(recent, values)) for values in zip(*recent.values())]
    tenqs = sorted((r for r in rows if r["form"] == "10-Q"), key=lambda r: r["filingDate"], reverse=True)
    if not tenqs:
        raise GenAIError("No 10-Q found in NVIDIA's EDGAR submissions.")
    latest = tenqs[0]
    accession = latest["accessionNumber"]
    url = (f"https://www.sec.gov/Archives/edgar/data/{int(NVIDIA_CIK)}/"
           f"{accession.replace('-', '')}/{latest['primaryDocument']}")
    doc = get(url, headers=headers, timeout=120)
    doc.raise_for_status()
    text = html_to_text(doc.text)
    DATA.mkdir(exist_ok=True)
    FILING_TEXT.write_text(text, encoding="utf-8")
    meta = {"form": "10-Q", "accession": accession, "filed": latest["filingDate"],
            "period": latest["reportDate"], "url": url,
            "downloaded_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "text_chars": len(text)}
    FILING_META.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def load_filing():
    if not FILING_TEXT.exists() or not FILING_META.exists():
        raise GenAIError("No saved 10-Q. Run: python genai.py --fetch")
    return FILING_TEXT.read_text(encoding="utf-8"), json.loads(FILING_META.read_text(encoding="utf-8"))


def excerpts(text, keywords=EXCERPT_KEYWORDS, window=700, per_keyword=3, limit=20_000):
    """The passages the model reads: windows around each keyword, merged, capped in length."""
    spans = []
    for word in keywords:
        for match in list(re.finditer(re.escape(word), text, flags=re.IGNORECASE))[:per_keyword]:
            spans.append((max(0, match.start() - window), min(len(text), match.end() + window)))
    spans.sort()
    merged = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    out, used = [], 0
    for start, end in merged:
        piece = text[start:end]
        if used + len(piece) > limit:
            break
        out.append(piece)
        used += len(piece)
    return "\n[...]\n".join(out)


# --------------------------------------------------------------------------- the prompt

def build_prompt(text, meta):
    return f"""You are reading excerpts from NVIDIA's Form 10-Q for the quarter ended {meta['period']} (filed {meta['filed']}).
Return ONE JSON object and nothing else, in exactly this shape:

{{
  "facts": {{
    "revenue_quarter":             {{"value": <number, USD millions, this quarter>, "quote": "<exact text>"}},
    "revenue_prior_year_quarter":  {{"value": <number, USD millions, same quarter one year earlier>, "quote": "<exact text>"}},
    "gross_profit_quarter":        {{"value": <number, USD millions, this quarter>, "quote": "<exact text>"}},
    "inventory":                   {{"value": <number, USD millions, total inventories at quarter end>, "quote": "<exact text>"}},
    "excess_purchase_obligations": {{"value": <number in USD millions, or null if not disclosed>, "quote": "<exact text, or empty>"}}
  }},
  "export_controls": {{
    "status": "holds" | "weakened" | "breached",
    "quote": "<exact text>",
    "reason": "<one sentence>"
  }}
}}

Rules:
- Every "quote" must be copied character for character from the excerpts below, and must contain the number you report.
- For a number in a table, quote the whole table line as printed, including the other columns' numbers. Never drop
  or rearrange columns: "Revenue $ 96,221 $ 46,743" is a valid quote, "Revenue $ 46,743" is not if the line has more.
- Numbers are in USD millions as printed in the filing; write them without commas or $ signs.
- export_controls judges what this filing says happened during the quarter or after it:
  "holds" = no new or tightened U.S. export restriction on NVIDIA's data-center products;
  "weakened" = a new or tightened restriction or licensing uncertainty, with no stated material revenue loss or charge;
  "breached" = a new restriction the filing says materially reduces data-center revenue or caused a charge.
- If you cannot find a fact, use null and an empty quote. Do not estimate.

EXCERPTS:
{excerpts(text)}
"""


# --------------------------------------------------------------------------- the call

def call_genai(prompt, api_key, model, post=None, sleep=time.sleep, retries=3):
    """One chat-completion call to GenAI Studio. Retries on rate limits, server errors and null bodies."""
    if post is None:
        import requests
        post = requests.post
    payload = {"model": model, "stream": False, "temperature": 0,
               "messages": [{"role": "user", "content": prompt}]}
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    last = "no attempt made"
    for attempt in range(retries):
        response = post(API_URL, headers=headers, json=payload, timeout=300)
        if response.status_code == 429 or response.status_code >= 500:
            last = f"HTTP {response.status_code}"
        elif response.status_code != 200:
            raise GenAIError(f"GenAI Studio refused the call: HTTP {response.status_code} {response.text[:200]}")
        else:
            body = response.json()          # GenAI Studio can return JSON null when rate limited
            choices = (body or {}).get("choices") if isinstance(body, dict) else None
            if choices:
                return choices[0]["message"]["content"]
            last = "empty or null body"
        sleep(5 * 2 ** attempt)
    raise GenAIError(f"No usable reply after {retries} attempts ({last}). Use the manual protocol.")


def list_models(api_key, get=None):
    if get is None:
        import requests
        get = requests.get
    response = get(MODELS_URL, headers={"Authorization": f"Bearer {api_key}"}, timeout=60)
    response.raise_for_status()
    return [m.get("id") for m in response.json().get("data", [])]


# --------------------------------------------------------------------------- the guard

def _squash(text):
    """Compare text ignoring whitespace, case, and curly-vs-straight quotes and dashes."""
    text = (text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
            .replace("—", "-").replace("–", "-"))
    return re.sub(r"\s+", "", text).lower()


def _reject_constant(name):
    raise ValueError(f"{name} is not a number")


def parse_reply(reply):
    """The JSON object inside the reply (tolerates ``` fences and text around it). NaN/Infinity refused."""
    if not isinstance(reply, str):
        raise ValueError("reply is not text")
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object in the reply")
    return json.loads(reply[start:end + 1], parse_constant=_reject_constant)


# A whole printed number: 101,500 or 96221 or 74.6 -- never a piece of a longer number.
NUMBER_TOKEN = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?![\d])")


def _number_in_quote(value, quote):
    """True only if the value equals one WHOLE number printed in the quote (101,500 does not match 1,500)."""
    tokens = [float(t.replace(",", "")) for t in NUMBER_TOKEN.findall(quote)]
    return any(abs(t - value) < 1e-9 for t in tokens)


# Plausibility bands (code, not AI). They catch a figure taken from the wrong column -- a nine-month
# total, a prior year-to-date figure, a thousands-vs-millions slip -- which a genuine quote cannot catch.
LATEST_KNOWN_QUARTER = corporate.Q2_FY2027_REVENUE        # 96,221
FY2026_INVENTORY = 21_403.0                               # 10-K inventory, the base in DRIVER_RECORD
BANDS = {
    "revenue_quarter": (0.5 * LATEST_KNOWN_QUARTER, 2.0 * LATEST_KNOWN_QUARTER),
    "gross_margin": (0.50, 0.85),
    "prior_to_current": (0.25, 1.5),
    "inventory": (0.25 * FY2026_INVENTORY, 4.0 * FY2026_INVENTORY),
}
EXPORT_WORDS = ("export", "license", "licence")


def guard(parsed, source_text, meta=None):
    """Every check the AI's answer must pass before it can touch the decision. Returns (passed, errors)."""
    errors = []
    source = _squash(source_text)
    facts = parsed.get("facts") if isinstance(parsed, dict) else None
    if not isinstance(facts, dict):
        return False, ["missing 'facts' object"]
    for name in FACTS:
        item = facts.get(name)
        if not isinstance(item, dict) or "value" not in item or "quote" not in item:
            errors.append(f"{name}: missing value or quote")
            continue
        value, quote = item["value"], item["quote"]
        if value is None:
            if name not in OPTIONAL_FACTS:
                errors.append(f"{name}: required but null")
            continue
        if (not isinstance(value, (int, float)) or isinstance(value, bool)
                or not math.isfinite(value) or value < 0):
            errors.append(f"{name}: value is not a finite, non-negative number ({value!r})")
            continue
        if not isinstance(quote, str) or len(_squash(quote)) < 8:
            errors.append(f"{name}: quote missing or too short")
        elif _squash(quote) not in source:
            errors.append(f"{name}: quote not found word for word in the filing")
        elif not _number_in_quote(value, quote):
            errors.append(f"{name}: value {value} is not one of the numbers printed in its own quote")
    if not errors:
        rev, prior = facts["revenue_quarter"]["value"], facts["revenue_prior_year_quarter"]["value"]
        gp, inv = facts["gross_profit_quarter"]["value"], facts["inventory"]["value"]
        if not rev > gp > 0:
            errors.append(f"invariant failed: revenue {rev} > gross profit {gp} > 0")
        elif not prior > 0 or not inv > 0:
            errors.append("invariant failed: prior-year revenue and inventory must be positive")
        else:
            low, high = BANDS["revenue_quarter"]
            if not low <= rev <= high:
                errors.append(f"plausibility: quarterly revenue {rev:,.0f} is outside {low:,.0f}-{high:,.0f} "
                              "(half to twice the latest known quarter); wrong column or units?")
            low, high = BANDS["gross_margin"]
            if not low <= gp / rev <= high:
                errors.append(f"plausibility: gross margin {gp / rev:.1%} is outside {low:.0%}-{high:.0%}")
            low, high = BANDS["prior_to_current"]
            if rev == prior or not low <= prior / rev <= high:
                errors.append(f"plausibility: prior-year quarter {prior:,.0f} vs this quarter {rev:,.0f} "
                              f"(ratio must be {low}-{high} and not identical); year-to-date column?")
            low, high = BANDS["inventory"]
            if not low <= inv <= high:
                errors.append(f"plausibility: inventory {inv:,.0f} is outside {low:,.0f}-{high:,.0f}")
    # Known answer: for the Q2 FY2027 10-Q the quarter's revenue is already a sourced fact in corporate/.
    if not errors and meta and meta.get("period") == KNOWN_PERIOD:
        if abs(facts["revenue_quarter"]["value"] - corporate.Q2_FY2027_REVENUE) > 0.5:
            errors.append(f"known answer failed: Q2 FY2027 revenue is {corporate.Q2_FY2027_REVENUE:,.0f}, "
                          f"the reply says {facts['revenue_quarter']['value']:,.0f}")
    ec = parsed.get("export_controls")
    if not isinstance(ec, dict) or ec.get("status") not in STATUSES:
        errors.append(f"export_controls: status must be one of {', '.join(STATUSES)}")
    elif not isinstance(ec.get("quote"), str) or len(_squash(ec["quote"])) < 8:
        errors.append("export_controls: quote missing or too short")
    elif _squash(ec["quote"]) not in source:
        errors.append("export_controls: quote not found word for word in the filing")
    elif not any(word in ec["quote"].lower() for word in EXPORT_WORDS):
        errors.append("export_controls: the quote is not about export controls or licensing")
    return not errors, errors


# --------------------------------------------------------------------------- triggers (code, not AI)

def evaluate_triggers(parsed):
    """Apply the corporate component's written thresholds to guarded facts.

    status   holds / weakened / breached / not reported (what the evidence says)
    escalate True when the corporate record says the valuation must be rerun before acting: every
             'breached', plus quarterly revenue below 90,000 (DRIVER_RECORD: that changes the FY2027E
             growth driver). 'weakened' alone is informational.
    """
    f = {k: (parsed["facts"][k] or {}).get("value") for k in FACTS}
    rev, prior, gp = f["revenue_quarter"], f["revenue_prior_year_quarter"], f["gross_profit_quarter"]
    margin = gp / rev
    if rev < prior:
        rev_status = "breached"
    elif rev < REVENUE_WATCH_FLOOR or rev < corporate.Q2_FY2027_REVENUE:
        rev_status = "weakened"
    else:
        rev_status = "holds"
    if margin < GROSS_MARGIN_FLOOR:
        gm_status = "breached"
    elif margin < GROSS_MARGIN_PATH:
        gm_status = "weakened"
    else:
        gm_status = "holds"
    if f["excess_purchase_obligations"] is None:
        po_status, po_detail = "not reported", "excess purchase obligations not disclosed in this filing"
    else:
        ratio = f["excess_purchase_obligations"] / f["inventory"]
        po_status = "breached" if ratio > PURCHASE_OBLIGATION_RATIO else "holds"
        po_detail = (f"{f['excess_purchase_obligations']:,.0f} / inventory {f['inventory']:,.0f} = {ratio:.1%} "
                     f"(trigger above {PURCHASE_OBLIGATION_RATIO:.1%})")
    ec = parsed["export_controls"]
    triggers = [
        {"id": "revenue", "name": "Quarterly revenue", "status": rev_status,
         "escalate": rev_status == "breached" or rev < REVENUE_WATCH_FLOOR,
         "detail": f"{rev:,.0f} vs {prior:,.0f} a year earlier and {corporate.Q2_FY2027_REVENUE:,.0f} in Q2 "
                   f"(breached if below a year earlier; weakened if below Q2; rerun if below "
                   f"{REVENUE_WATCH_FLOOR:,.0f})"},
        {"id": "gross_margin", "name": "Quarterly gross margin", "status": gm_status,
         "detail": f"{gp:,.0f} / {rev:,.0f} = {margin:.2%} (breached below {GROSS_MARGIN_FLOOR:.0%}; "
                   f"weakened below the {GROSS_MARGIN_PATH:.1%} forecast)"},
        {"id": "purchase_obligations", "name": "Excess purchase obligations / inventory", "status": po_status,
         "detail": po_detail},
        {"id": "export_controls", "name": "Export controls (AI judgment)", "status": ec["status"],
         "detail": ec.get("reason", "")},
    ]
    for t in triggers:
        t.setdefault("escalate", t["status"] == "breached")
    return triggers


# --------------------------------------------------------------------------- the record

def make_record(reply, route, model, text, meta, prompt):
    try:
        parsed = parse_reply(reply)
        passed, errors = guard(parsed, text, meta)
    except (ValueError, TypeError, OverflowError) as error:     # JSONDecodeError is a ValueError
        parsed, passed, errors = None, False, [f"reply is not usable JSON: {error}"]
    return {
        "route": route, "model": model,
        "called_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "filing": meta, "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "raw_reply": reply, "parsed": parsed,
        "guard": {"passed": passed, "errors": errors},
        "status": "accepted" if passed else "rejected",
        "triggers": evaluate_triggers(parsed) if passed else None,
    }


def save_record(record):
    OUTPUT.mkdir(exist_ok=True)
    RECORD.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")


def load_monitoring(path=RECORD):
    """The saved reading, RE-GUARDED against the saved filing. Neither the record nor its meta is trusted:
    the filing on disk must be the one the reading was made from (same SHA-256), and the guard uses the
    on-disk source record.
    """
    if not path.exists():
        return {"status": "not run", "triggers": None}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict):
            raise ValueError("record is not a JSON object")
    except (ValueError, OSError) as error:
        return {"status": "rejected", "triggers": None,
                "guard": {"passed": False, "errors": [f"unreadable record: {error}"]}}
    if not FILING_TEXT.exists() or not FILING_META.exists():
        return {**record, "status": "unverifiable", "triggers": None,
                "guard": {"passed": False, "errors": ["saved filing text or its source record is missing"]}}
    text = FILING_TEXT.read_text(encoding="utf-8")
    meta = json.loads(FILING_META.read_text(encoding="utf-8"))
    on_disk = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if on_disk != (record.get("filing") or {}).get("text_sha256") or on_disk != meta.get("text_sha256"):
        return {**record, "status": "stale", "triggers": None,
                "guard": {"passed": False, "errors": ["the filing on disk is not the one this reading was made "
                                                      "from; rerun python genai.py --run"]}}
    if record.get("parsed") is None:
        return {**record, "status": "rejected", "triggers": None}
    try:
        passed, errors = guard(record["parsed"], text, meta)
        triggers = evaluate_triggers(record["parsed"]) if passed else None
    except (TypeError, KeyError, ValueError, ZeroDivisionError, AttributeError) as error:
        passed, errors, triggers = False, [f"saved reading is malformed: {error}"], None
    return {**record, "filing": meta, "guard": {"passed": passed, "errors": errors},
            "status": "accepted" if passed else "rejected", "triggers": triggers}


# --------------------------------------------------------------------------- command line

def _print_record(record):
    print(f"Route {record['route']}, model {record['model']}, status {record['status'].upper()}")
    for error in record["guard"]["errors"]:
        print(f"  guard: {error}")
    for t in record.get("triggers") or []:
        print(f"  [{t['status'].upper():<12}] {t['name']}: {t['detail']}")


def main(argv=None):
    sys.stdout.reconfigure(errors="replace")   # filing text can hold characters a Windows console cannot print
    args = sys.argv[1:] if argv is None else argv
    load_env()
    if "--fetch" in args:
        agent = os.environ.get("SEC_USER_AGENT")
        if not agent:
            raise SystemExit("Set SEC_USER_AGENT in .env (SEC asks for a name and contact email).")
        meta = fetch_latest_10q(agent)
        print(f"Saved {meta['form']} for period {meta['period']}, filed {meta['filed']} ({meta['accession']}).")
        return 0
    key = os.environ.get("GENAI_STUDIO_API_KEY")
    model = os.environ.get("GENAI_STUDIO_MODEL") or DEFAULT_MODEL
    if "--models" in args:
        if not key:
            raise SystemExit("Set GENAI_STUDIO_API_KEY in .env first.")
        print("\n".join(m for m in list_models(key) if m))
        return 0
    if "--check" in args:
        _print_record(load_monitoring())
        return 0
    text, meta = load_filing()
    prompt = build_prompt(text, meta)
    OUTPUT.mkdir(exist_ok=True)
    PROMPT_FILE.write_text(prompt, encoding="utf-8")
    if "--manual-prompt" in args:
        print(f"Wrote {PROMPT_FILE.relative_to(ROOT)}. Paste it into GenAI Studio, save the reply to a file, "
              "then run: python genai.py --manual-check <file>")
        return 0
    if "--manual-check" in args:
        reply_path = pathlib.Path(args[args.index("--manual-check") + 1])
        record = make_record(reply_path.read_text(encoding="utf-8"), "manual (GenAI Studio web chat)",
                             model, text, meta, prompt)
    elif "--run" in args:
        if not key:
            raise SystemExit("Set GENAI_STUDIO_API_KEY in .env, or use the manual protocol.")
        record = make_record(call_genai(prompt, key, model), "api", model, text, meta, prompt)
    else:
        print(__doc__)
        return 0
    save_record(record)
    _print_record(record)
    return 0 if record["status"] == "accepted" else 1


if __name__ == "__main__":
    sys.exit(main())
