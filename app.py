"""Receipts web app.  Run locally with:  streamlit run app.py

Four pages: the weekly watchlist (the default), a new brief for any ticker and week, how it works, and test results.
"""
import html
import io
import json
import os
import re
import threading
import zipfile
from datetime import date, timedelta
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
# Streamlit Cloud secrets -> environment. Runs on every rerun, because Streamlit Cloud updates secrets
# without restarting the app, and accepts the common names people use for the key.
SECRET_NAMES = {
    "RECEIPTS_ANTHROPIC_API_KEY": ("RECEIPTS_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY", "anthropic_api_key", "api_key"),
    "RECEIPTS_LLM_BACKEND": ("RECEIPTS_LLM_BACKEND",),
    "SEC_USER_AGENT": ("SEC_USER_AGENT",),
    "RECEIPTS_MODEL": ("RECEIPTS_MODEL",),
}


def _find_secret(names):
    try:
        sec = st.secrets
        for n in names:  # top level
            if n in sec and not hasattr(sec[n], "keys"):
                return str(sec[n])
        for section in sec.keys():  # one level down, e.g. [anthropic] api_key = "..."
            sub = sec[section]
            if hasattr(sub, "keys"):
                for n in names:
                    if n in sub:
                        return str(sub[n])
    except Exception:
        pass
    return None


for env_name, names in SECRET_NAMES.items():
    val = _find_secret(names)
    if val:
        os.environ[env_name] = val.strip()

from receipts import agent, service, weekly  # noqa: E402
from receipts.assess import ACTION_ORDER, assess, position_check  # noqa: E402
from receipts.collect import edgar  # noqa: E402
from receipts.companies import clean_name  # noqa: E402
from receipts.companies import name as company_name  # noqa: E402
from receipts.config import CASES_DIR, COMPANIES, WATCHLIST  # noqa: E402
from receipts.packet import load, week_window  # noqa: E402

REPO = "https://github.com/Horace-Maxwell/receipts-70445"
SERVER_KEY = os.environ.get("RECEIPTS_ANTHROPIC_API_KEY", "")  # read on every rerun
DAILY_SERVER_RUNS = 20  # shared by every visitor; only applies when the deployment has its own key
CHECK_OK = "Quotes and numbers found in sources"
CHECK_NOTE = ("Each quote is word for word in its document and each number is in its quote. This does not show that "
              "every document was collected or that numbers are used correctly.")
DISCLAIMER = "Research tool. Not investment advice. The analyst makes the call."

st.set_page_config(page_title="Receipts", page_icon=":material/receipt_long:", layout="wide")

st.markdown("""
<style>
.block-container {padding: 2.4rem 2rem 3rem 2rem; max-width: 1320px;}
@media (max-width: 640px) {.block-container {padding: 2rem 1rem 2.5rem 1rem;}}
.rc-mono {font-family: 'IBM Plex Mono', ui-monospace, monospace; font-variant-numeric: tabular-nums;}
.rc-brand {display: flex; align-items: baseline; gap: .9rem; flex-wrap: wrap; margin: 0 0 1.1rem 0;}
.rc-brand b {font-family: 'Source Serif 4', Georgia, serif; font-size: 1.75rem; font-weight: 600; color: #14171F;
             letter-spacing: -.01em;}
.rc-brand span {color: #4A505C; font-size: .95rem;}
.rc-agenda {font-size: .95rem; color: #4A505C; margin: .1rem 0 1.4rem 0; line-height: 1.5;}
.rc-agenda b {color: #14171F; font-weight: 600;}
.rc-up, .rc-facts .v.rc-up {color: #1E6B45;} .rc-down, .rc-facts .v.rc-down {color: #A3341C;}
.rc-warn, .rc-facts .v.rc-warn {color: #8A4B08;}
.rc-head {display: flex; flex-wrap: wrap; align-items: baseline; gap: .3rem 1rem;}
.rc-head .tk {font-family: 'IBM Plex Mono', monospace; font-size: 1.4rem; font-weight: 600; color: #14171F;}
.rc-head .nm {font-size: 1.05rem; color: #4A505C;}
.rc-sub {font-size: .85rem; color: #4A505C; margin-top: .2rem;}
.rc-headline {font-family: 'Source Serif 4', Georgia, serif; font-size: 1.85rem; line-height: 1.22; font-weight: 600;
              letter-spacing: -.01em; color: #14171F; margin: .8rem 0 1.1rem 0;}
@media (max-width: 640px) {.rc-headline {font-size: 1.4rem;}}
.rc-facts {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); border-top: 1px solid #14171F;
           border-bottom: 1px solid #DADDE2; margin: 0 0 1.3rem 0;}
.rc-facts > div {padding: .75rem 1rem .85rem 1rem; border-left: 1px solid #DADDE2;}
.rc-facts > div:first-child {border-left: 0; padding-left: 0;}
.rc-facts .k {font-size: .72rem; letter-spacing: .06em; color: #4A505C; text-transform: uppercase;}
.rc-facts .v {font-size: 1.25rem; font-weight: 600; margin: .2rem 0 .1rem 0; color: #14171F;}
.rc-facts .n {font-size: .8rem; color: #4A505C; line-height: 1.4;}
@media (max-width: 900px) {.rc-facts {grid-template-columns: repeat(2, minmax(0, 1fr));}
  .rc-facts > div:nth-child(3) {border-left: 0; padding-left: 0;}
  .rc-facts > div:nth-child(n+3) {border-top: 1px solid #E3E5E8;}}
.rc-summary {font-size: 1.05rem; line-height: 1.62; color: #14171F; margin: 0 0 .4rem 0;}
.rc-h {font-size: .76rem; letter-spacing: .07em; text-transform: uppercase; color: #4A505C; font-weight: 600;
       margin: 1.9rem 0 .2rem 0;}
.rc-list {list-style: none; margin: 0; padding: 0;}
.rc-list li {display: grid; grid-template-columns: 1.8rem minmax(0, 1fr); padding: .9rem 0; border-bottom: 1px solid #E3E5E8;
             margin: 0;}
.rc-list li > span {font-family: 'IBM Plex Mono', monospace; color: #4A505C;}
.rc-list p, .rc-list div {margin: 0;}
.rc-claim {font-size: 1rem; line-height: 1.5;}
.rc-q {font-family: 'Source Serif 4', Georgia, serif; font-size: 1rem; line-height: 1.5; color: #333944;
       margin-top: .45rem !important;}
.rc-src {font-size: .8rem; color: #4A505C; margin-top: .35rem !important; line-height: 1.5;}
.rc-src a {color: #1F3F8F; text-decoration: none;} .rc-src a:hover {text-decoration: underline;}
.rc-src code {font-family: 'IBM Plex Mono', monospace; font-size: .75rem; color: #4A505C; background: none; padding: 0;}
.rc-ranks {width: 100%; border-collapse: collapse; font-size: .9rem; margin: 0;}
.rc-ranks th {text-align: left; font-weight: 500; padding: .5rem 0; border: 0; border-bottom: 1px solid #E3E5E8; width: 34%;}
.rc-ranks td {padding: .5rem .75rem; border: 0; border-bottom: 1px solid #E3E5E8;}
.rc-ranks td.p {text-align: right; padding-right: 0; width: 24%; white-space: nowrap; color: #4A505C;}
.rc-ranks td.p b {font-family: 'IBM Plex Mono', monospace; color: #14171F; font-weight: 500;}
.rc-bar {height: 6px; background: #E3E5E8; border-radius: 3px;} .rc-bar > div {height: 6px; background: #14171F; border-radius: 3px;}
.rc-note {font-size: .82rem; color: #4A505C; line-height: 1.5; margin: .55rem 0 0 0;}
.rc-muted {color: #4A505C; font-size: .88rem; line-height: 1.55;}
.rc-gaps {color: #4A505C; font-size: .88rem; line-height: 1.5; border-left: 3px solid #8A4B08; padding: .1rem 0 .1rem .7rem; margin: .2rem 0 1rem 0;}
.rc-why {margin: 0 0 .6rem 0; line-height: 1.55;}
.rc-price {color: #4A505C; font-size: .85rem; margin: .2rem 0 .8rem 0; line-height: 1.7;}
.rc-price b {color: #14171F; font-family: 'IBM Plex Mono', monospace; font-weight: 500;}
.rc-foot {color: #4A505C; font-size: .78rem; margin-top: 2.5rem; border-top: 1px solid #DADDE2; padding-top: .8rem;}
.rc-foot a {color: #4A505C;}
.rc-section {margin: 2rem 0 .75rem 0; font-size: 1.1rem;}
.rc-gap {height: 1rem;}
.rc-badge {font-weight: 600; font-size: .85rem;} .rc-ok {color: #1E6B45;} .rc-bad {color: #A3341C;}
.rc-tile {display: flex; flex-direction: column; min-height: 9.5rem; padding: .2rem .1rem;}
.rc-tile .rc-badge {margin-top: auto;}
.rc-kicker {font-size: .74rem; text-transform: uppercase; letter-spacing: .07em; color: #4A505C; font-weight: 600;
            margin-bottom: .4rem;}
.rc-big {font-size: 1.5rem; font-weight: 600; line-height: 1.2; margin-bottom: .35rem; font-family: 'IBM Plex Mono', monospace;}
.rc-verdict {border-top: 1px solid #14171F; border-bottom: 1px solid #DADDE2; padding: .8rem 0; margin: .4rem 0 1.6rem 0;
             line-height: 1.65;}
.rc-aside h4 {font-family: 'IBM Plex Sans', sans-serif; font-size: .76rem; letter-spacing: .07em; text-transform: uppercase;
              color: #4A505C; margin: 0 0 .4rem 0;}
/* the stock list: radio options drawn as table rows */
.rc-listhead {display: flex; font-size: .72rem; letter-spacing: .06em; color: #4A505C; text-transform: uppercase;
              border-bottom: 1px solid #14171F; padding: 0 .6rem .45rem .6rem;}
.rc-listhead span:first-child {width: 3.8rem;}
.rc-listhead span {white-space: nowrap;} .rc-listhead span:last-child {margin-left: auto;}
@media (min-width: 900px) {.st-key-stocklist {position: sticky; top: 4.2rem; z-index: 2;}}
.st-key-stocklist [role="radiogroup"] {gap: 0; width: 100%;}
.st-key-stocklist [data-testid="stElementContainer"], .st-key-stocklist .stRadio,
.st-key-stocklist [role="radiogroup"] > div {width: 100% !important;}
.st-key-stocklist [role="radiogroup"] > label, .st-key-stocklist [data-testid="stRadioOption"] {
    width: 100%; margin: 0; padding: .7rem .6rem; border: 0; border-bottom: 1px solid #E3E5E8; border-radius: 0;
    background: #fff; cursor: pointer; box-sizing: border-box;}
.st-key-stocklist [role="radiogroup"] > label:hover, .st-key-stocklist [data-testid="stRadioOption"]:hover {background: #F7F8FA;}
.st-key-stocklist [role="radiogroup"] > label:has(input:checked),
.st-key-stocklist [data-testid="stRadioOption"][data-selected="true"] {background: #EEF1F6;}
.st-key-stocklist [role="radiogroup"] > label > div:first-child {display: none;}
.st-key-stocklist [data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {display: none;}
.st-key-stocklist label > div, .st-key-stocklist [data-testid="stMarkdownContainer"] {width: 100%;}
.st-key-stocklist label p {display: flex; align-items: baseline; gap: .5rem; width: 100%; font-size: .88rem; line-height: 1.4;
                           white-space: nowrap;}
.st-key-stocklist label p > strong:first-child {font-family: 'IBM Plex Mono', monospace; width: 3.3rem; flex: none;}
.st-key-stocklist label p > span:last-child {margin-left: auto; font-family: 'IBM Plex Mono', monospace;
                                            font-variant-numeric: tabular-nums;}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s if s is not None else ""))


def call_badge(call):
    cls = {"Bullish": "rc-bull", "Bearish": "rc-bear"}.get(call, "rc-neut")
    return f'<span class="rc-badge {cls}">{esc(call or "?")}</span>'


ACTION_CLS = {"Discuss": "rc-crit", "Check first": "rc-mix", "Watch": "rc-info", "No change": "rc-neut"}
LEAN_CLS = {"Bullish": "rc-bull", "Bearish": "rc-bear"}


def action_badge(a):
    return f'<span class="rc-badge {ACTION_CLS.get(a, "rc-neut")}">{esc(a)}</span>'


def lean_badge(lean):
    return f'<span class="rc-badge {LEAN_CLS.get(lean, "rc-neut")}">{esc(lean)}</span>'


def dir_badge(d):
    d = (d or "").lower()
    cls = "rc-pos" if d.startswith("pos") else "rc-neg" if d.startswith("neg") else "rc-mix"
    return f'<span class="rc-badge {cls}">{esc(d or "unclear")}</span>'


def company(ticker):
    return COMPANIES.get(ticker, {}).get("name") or company_name(ticker)


def week_label(start, end):
    a, b = date.fromisoformat(start), date.fromisoformat(end)
    return f"{a:%b} {a.day}–{b:%b} {b.day}, {b.year}" if a.month != b.month else f"{a:%b} {a.day}–{b.day}, {b.year}"


def pct(v):
    return "n/a" if v is None else f"{v:+.1f}%"


def src_label(item):
    kind = item.get("kind", "")
    parts = [item.get("source", "")] + ([kind] if kind and kind.lower() not in item.get("source", "").lower() else []) \
        + [item.get("date", "")]
    return " · ".join(p for p in parts if p)


def src_line(item, iid):
    if not item:
        return f'<div class="rc-src"><code>{esc(iid)}</code> not in this week\'s documents</div>'
    url = item.get("url", "")
    label = esc(src_label(item))
    link = f'{label} · <a href="{esc(url)}" target="_blank">Open source</a>' if url.startswith("http") else label
    return f'<p class="rc-src">{link} &nbsp;<code>{esc(iid)}</code></p>'


def quote(q):
    return f'<p class="rc-q">“{esc(q)}”</p>' if q else ""


def n_critical(b):
    return sum(bool(x.get("critical")) for x in b.get("flags", []))


GAP_SHORT = (("SEC EDGAR: no filings", "no SEC filings by the company"),
             ("News: GDELT did not answer", "news is headlines only (the full-text news source did not answer)"),
             ("FRED:", "no macro snapshot (FRED did not answer)"))


def show_gaps(meta, items, note=None):
    """Serious gaps as warnings; routine source gaps as one quiet line."""
    serious, minor = [], []
    for g in gaps_for(meta, items, note):
        short = next((v for k, v in GAP_SHORT if g.startswith(k)), None)
        (minor if short else serious).append(short or g)
    for g in serious:
        st.warning(g, icon=":material/report:")
    if minor:
        st.markdown(f'<p class="rc-gaps">Data gaps this week: {esc("; ".join(minor))}.</p>', unsafe_allow_html=True)


def gaps_for(meta, items, note=None):
    """Plain warnings about what the packet is missing, shown above the brief."""
    out = list(meta.get("warnings") or [])
    if note:
        out.insert(0, note)
    elif not any(it.get("source", "").startswith(("SEC EDGAR", "News")) for it in items):
        out.append("No company filings or news this week. The call rests on nothing company-specific.")
    return out


def brief_markdown(t, brief, meta, items, note=None):
    """A brief as Markdown, for the Monday meeting (download)."""
    by_id = {it["id"]: it for it in items}

    def src(iid):
        it = by_id.get(iid)
        return f"{src_label(it)} ({iid}) {it.get('url', '')}".strip() if it else iid

    chk = brief.get("_check", {})
    a = assess(brief, meta, items)
    move = f"±{a['expected_move_pct']}%" if a["expected_move_pct"] is not None else "n/a"
    L = [f"## {t} · {company(t)}: {a['action']}",
         f"Week of {week_label(meta['window_start'], meta['window_end'])} · {len(items)} documents read",
         "",
         f"**Monday action:** {a['action']}. {' '.join(a['action_why'])}  ",
         f"**Lean vs. S&P 500:** {a['lean']}" + (f" ({a['lean_strength']})" if a["lean_strength"] else "")
         + f" · typical 20-day move {move}  ",
         f"**Source check:** {CHECK_OK if chk.get('passed') else 'a quote or number was not found in its source'}",
         "", plain(brief.get("summary", ""))]
    for g in gaps_for(meta, items, note):
        L += ["", f"> Note: {g}"]
    flags = sorted(brief.get("flags", []), key=lambda f: not f.get("critical"))
    if flags:
        L += ["", "### What matters"]
        for f in flags:
            tag = "CRITICAL, " if f.get("critical") else ""
            L += [f"- **{tag}{f.get('direction', '')}:** {f.get('why', '')}",
                  f"  > \"{f.get('quote', '')}\"", f"  Source: {src(f.get('item_id'))}"]
    for key, title in (("evidence_for", "Evidence for the call"), ("evidence_against", "Evidence against")):
        if brief.get(key):
            L += ["", f"### {title}"]
            for e in brief[key]:
                L += [f"- {e.get('claim', '')}", f"  > \"{e.get('quote', '')}\"", f"  Source: {src(e.get('item_id'))}"]
    if brief.get("would_change_call"):
        L += ["", f"**What would change the view:** {brief['would_change_call']}"]
    L += ["", f"_{a['reliability']} Claude's own call: {brief.get('call')} at {brief.get('confidence')}%._"]
    return "\n".join(L) + "\n"


def price_line(feats):
    if feats:
        st.markdown(f'<div class="rc-price">Prices as of {esc(feats.get("as_of", ""))}: '
                    f'week vs S&amp;P 500 <b>{pct(feats.get("excess_return_5d_vs_spy_pct"))}</b> · '
                    f'21-day return <b>{pct(feats.get("return_21d_pct"))}</b> · '
                    f'12-1 momentum <b>{pct(feats.get("momentum_12_1_pct"))}</b> · '
                    f'20-day volatility <b>{feats.get("volatility_20d_annualized_pct", "n/a")}%</b></div>',
                    unsafe_allow_html=True)


RANKS_DIR = ROOT / "research" / "data" / "ranks"
RANK_ROWS = (("momentum", "Momentum, last 12 months", "price gain from 12 to 1 month ago"),
             ("profitability", "Profitability", "gross profit / assets, last fiscal year"),
             ("value", "Value", "earnings yield, last fiscal year"),
             ("volatility", "Volatility", "last 60 trading days; higher is more volatile"))


@st.cache_data(show_spinner=False)
def ranks_for(monday):
    p = RANKS_DIR / f"{monday}.json"
    return json.loads(p.read_text()) if p.exists() else None


def ordinal(n):
    n = int(round(n))
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def show_ranks(ticker, monday):
    """Where the stock sits among S&P 500 members on four well-known factors. Context, not a forecast."""
    data = ranks_for(monday) if monday else None
    r = (data or {}).get("ranks", {}).get(ticker)
    if not r:
        return
    rows = ""
    for k, label, how in RANK_ROWS:
        v = r.get(k)
        bar = f'<div class="rc-bar"><div style="width:{max(2, v):.0f}%"></div></div>' if v is not None else ""
        val = f"<b>{ordinal(v)}</b> pct" if v is not None else "n/a"
        rows += (f'<tr><th scope="row" title="{esc(how)}">{esc(label)}</th><td>{bar}</td>'
                 f'<td class="p">{val}</td></tr>')
    st.markdown(f'<div class="rc-h">Where {esc(ticker)} ranks among {data["n"]} S&amp;P 500 stocks</div>'
                f'<table class="rc-ranks">{rows}</table>'
                f'<div class="rc-note">The four traits factor investors rank stocks on, as of {esc(data["as_of"])} '
                f'(fiscal {data["fiscal_year"]} numbers from SEC filings). Context for the discussion, not a forecast: '
                f'from 2024 to 2026 none of them sorted the next month\'s returns of S&amp;P 500 stocks '
                f'(<a href="{REPO}/blob/main/research/SIGNALS.md" target="_blank">our test</a>).</div>',
                unsafe_allow_html=True)


def action_note(a, brief, items):
    """A few words under the Monday action."""
    crit = n_critical(brief)
    if a["action"] == "Check first":
        return "a source did not check out" if not (brief.get("_check") or {}).get("passed") else "no company documents"
    if a["action"] == "Discuss":
        if crit:
            return f"{crit} critical item{'s' if crit > 1 else ''}"
        return "earnings week" if any("Item 2.02" in it.get("title", "") for it in items) else "large move or several items"
    if a["action"] == "Watch":
        n = len(brief.get("flags", []))
        return f"{n} material item{'s' if n > 1 else ''}, none critical"
    return "nothing material"


def plain(text):
    """Swap the pipeline's words for the analyst's: "packet" is this week's reading, "SPY" is the S&P 500.
    "Reading" is singular like "packet", so the model's verbs still agree ("the packet is" -> "this week's reading is")."""
    text = re.sub(r"\bthe packet\b", "this week's reading", text or "")
    text = re.sub(r"\bThe packet\b", "This week's reading", text)
    text = re.sub(r"\bpacket\b", "reading", text)
    return re.sub(r"\b(the )?SPY\b", "the S&P 500", text)


_META_WORDS = re.compile(r"packet|price input|\bSPY\b|\bthe call\b|confidence|\d+(\.\d+)?%")


def headline(brief):
    """(headline, rest of the summary). A critical item leads; otherwise the summary's first sentence, unless it is
    about the inputs or the price rather than the company; otherwise the top item; otherwise nothing material."""
    flags = sorted(brief.get("flags", []), key=lambda f: not f.get("critical"))
    summary = (brief.get("summary") or "").strip()
    if flags and flags[0].get("critical") and flags[0].get("why"):
        return flags[0]["why"], summary
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])", summary, maxsplit=1)
    if parts[0] and not _META_WORDS.search(parts[0]) and len(parts[0]) <= 220:
        return parts[0], (parts[1] if len(parts) > 1 else "")
    if flags and flags[0].get("why"):
        return flags[0]["why"], summary
    return "Nothing material in this week's filings and news.", summary


def direction_word(f):
    d = (f.get("direction") or "").lower()
    if f.get("critical"):
        return '<b class="rc-down">Critical.</b> ' if d.startswith("neg") else '<b>Critical.</b> '
    if d.startswith("neg"):
        return '<b class="rc-down">Negative.</b> '
    if d.startswith("pos"):
        return '<b class="rc-up">Positive.</b> '
    return '<b>Unclear direction.</b> '


def item_li(n, text_html, q, item, iid):
    return (f'<li><span>{n}</span><div><p class="rc-claim">{text_html}</p>{quote(q)}'
            f'{src_line(item, iid)}</div></li>')


def show_position(ticker, a, feats):
    """The analyst's own plan (size, target, stop) checked against this week's price and the stock's volatility."""
    st.markdown('<div class="rc-h">Check against your plan</div>', unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3, gap="small")
    w = c1.number_input("Position, % of fund", min_value=0.0, max_value=100.0, value=None, step=0.5,
                        key=f"pos_w_{ticker}", placeholder="not held")
    tgt = c2.number_input("Target price", min_value=0.0, value=None, step=1.0, key=f"pos_t_{ticker}",
                          placeholder="from the pitch")
    stp = c3.number_input("Stop price", min_value=0.0, value=None, step=1.0, key=f"pos_s_{ticker}",
                          placeholder="from the pitch")
    last = feats.get("last_close")
    r = position_check(w, tgt, stp, last, a["expected_move_pct"], a["action"])
    lim = r["size_limit_pct"]
    size_txt = (f"Largest size for the risk budget: <b>{lim:g}% of the fund</b>. A typical month moves this stock "
                f"±{a['expected_move_pct']}% against the S&amp;P 500; at {lim:g}% that swings the fund about "
                f"±{r['budget_pct']:g}%. The single-stock limit is {r['cap_pct']:g}%." if lim is not None else "")
    if r["verdict"]:
        cls = {"Review for trim": "rc-down", "Room to add": "rc-up"}.get(r["verdict"], "")
        st.markdown(f'<p class="rc-why"><b class="{cls}">{esc(r["verdict"])}.</b> '
                    + " ".join(esc(x) for x in r["reasons"]) + "</p>", unsafe_allow_html=True)
    st.markdown(f'<p class="rc-note">{size_txt} Last close {last if last is not None else "n/a"} on '
                f'{esc(feats.get("as_of", ""))}. Rules from how student funds run positions (thesis, target, stop, size '
                f'limits); they check your plan and do not forecast the price.</p>', unsafe_allow_html=True)


def show_brief(brief, items, meta, note=None, key="b", ticker=None, monday=None):
    """One brief, laid out like a research note: the takeaway, four facts, what happened with quotes, then detail."""
    by_id = {it["id"]: it for it in items}
    chk = brief.get("_check", {})
    feats = (meta or {}).get("features") or {}
    ok = chk.get("passed")
    a = assess(brief, meta or {}, items)
    move = a["expected_move_pct"]
    wk = feats.get("excess_return_5d_vs_spy_pct")
    lean_cls = {"Bullish": "rc-up", "Bearish": "rc-down"}.get(a["lean"], "")
    wk_cls = "rc-up" if (wk or 0) > 0 else "rc-down" if (wk or 0) < 0 else ""
    act_cls = "rc-warn" if a["action"] == "Check first" else ""

    head, rest = headline(brief)
    st.markdown(f'<div class="rc-headline">{esc(plain(head))}</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="rc-facts">'
        f'<div><div class="k">Monday</div><div class="v {act_cls}">{esc(a["action"])}</div>'
        f'<div class="n">{esc(action_note(a, brief, items))}</div></div>'
        f'<div><div class="k">Lean vs S&amp;P 500</div><div class="v {lean_cls}">{esc(a["lean"])}</div>'
        f'<div class="n">{esc(a["lean_strength"] + " this week" if a["lean_strength"] else "nothing points either way")}'
        f'</div></div>'
        f'<div><div class="k">Week vs S&amp;P 500</div><div class="v rc-mono {wk_cls}">{esc(pct(wk))}</div>'
        f'<div class="n">the week this brief covers</div></div>'
        f'<div><div class="k">Typical month</div><div class="v rc-mono">{"±" + str(move) + "%" if move is not None else "n/a"}'
        f'</div><div class="n">vs S&amp;P 500, 2 months in 3</div></div>'
        '</div>', unsafe_allow_html=True)

    if rest:
        st.markdown(f'<p class="rc-summary">{esc(plain(rest))}</p>', unsafe_allow_html=True)
    show_gaps(meta or {}, items, note)
    if not ok:
        for p in (chk.get("attempts") or [{}])[-1].get("problems", []):
            st.error(p, icon=":material/error:")
    if brief.get("suspicious_items"):
        st.warning("**Documents that tried to give the agent instructions** (flagged and not followed)\n\n" + "\n".join(
            f"- `{s.get('item_id')}`: {s.get('why')}" for s in brief["suspicious_items"]), icon=":material/shield:")

    if ticker:
        show_position(ticker, a, feats)
    show_ranks(ticker or brief.get("ticker"), monday)

    flags = sorted(brief.get("flags", []), key=lambda f: not f.get("critical"))
    st.markdown('<div class="rc-h">What happened</div>', unsafe_allow_html=True)
    if flags:
        st.markdown('<ol class="rc-list">' + "".join(
            item_li(n, direction_word(f) + esc(f.get("why")), f.get("quote"), by_id.get(f.get("item_id")),
                    f.get("item_id")) for n, f in enumerate(flags, 1)) + '</ol>', unsafe_allow_html=True)
    else:
        st.markdown('<p class="rc-muted">Nothing material in this week\'s documents.</p>', unsafe_allow_html=True)
    if brief.get("would_change_call"):
        st.markdown(f'<div class="rc-h">What would change the view</div>'
                    f'<p class="rc-summary">{esc(brief["would_change_call"])}</p>', unsafe_allow_html=True)

    st.markdown('<div class="rc-gap"></div>', unsafe_allow_html=True)
    with st.expander("How the Monday action and lean were decided"):
        st.markdown(f'<p class="rc-why"><b>{esc(a["action"])}:</b> ' + " ".join(esc(w) for w in a["action_why"])
                    + '</p>', unsafe_allow_html=True)
        if a["lean_reasons"]:
            st.markdown('<ol class="rc-list">' + "".join(
                item_li("▲" if r["sign"] > 0 else "▼", esc(r["text"]), None, by_id.get(r["item_id"]), r["item_id"])
                for r in a["lean_reasons"]) + '</ol>', unsafe_allow_html=True)
            if a["lean"] == "No clear signal":
                st.markdown(f'<p class="rc-muted">Not enough to lean either way: a lean needs 1 point and this week adds '
                            f'up to {a["lean_points"]:+g} (a filing counts 1, a news report ½, a critical item double).'
                            '</p>', unsafe_allow_html=True)
        else:
            st.markdown("No item this week points either way, so the lean is *No clear signal*.")
        price_line(feats)
        st.caption(f"{a['reliability']} Claude's own call in the brief: {brief.get('call')} at "
                   f"{brief.get('confidence')}% confidence. Source check: "
                   + (CHECK_OK.lower() if ok else "a quote or number was not found in its source")
                   + (" after one retry." if len(chk.get("attempts", [])) > 1 else "."))
    ev_for, ev_against = brief.get("evidence_for", []), brief.get("evidence_against", [])
    with st.expander(f"Evidence for and against Claude's own call ({brief.get('call')} at {brief.get('confidence')}%) · "
                     f"{len(ev_for) + len(ev_against)}"):
        c1, c2 = st.columns(2, gap="large")
        for col, ev, title in ((c1, ev_for, f"Supports {brief.get('call')}"), (c2, ev_against, "Cuts against it")):
            with col:
                st.markdown(f'<div class="rc-h" style="margin-top:.2rem">{title}</div>', unsafe_allow_html=True)
                if not ev:
                    st.markdown('<p class="rc-muted">None listed.</p>', unsafe_allow_html=True)
                else:
                    st.markdown('<ol class="rc-list">' + "".join(
                        item_li(n, esc(e.get("claim")), e.get("quote"), by_id.get(e.get("item_id")), e.get("item_id"))
                        for n, e in enumerate(ev, 1)) + '</ol>', unsafe_allow_html=True)
    with st.expander(f"All {len(items)} documents read"):
        sources_table(items, brief, key)


def sources_table(items, brief=None, key="b"):
    """Every document of the week, linked, marked cited or set aside, with a reader."""
    brief = brief or {}
    cited = {x.get("item_id") for k in ("flags", "evidence_for", "evidence_against") for x in brief.get(k, [])}
    set_aside = {i.get("item_id"): i.get("reason") for i in brief.get("ignored", [])}
    rows = [{"ID": it["id"], "Date": it.get("date", ""), "Source": src_label(it).rsplit(" · ", 1)[0],
             "Title": it.get("title", ""),
             "Used": "Cited" if it["id"] in cited else ("Set aside: " + (set_aside[it["id"]] or "")) if it["id"] in set_aside else "",
             "Link": it.get("url") if str(it.get("url", "")).startswith("http") else None} for it in items]
    st.dataframe(rows, hide_index=True,
                 column_order=("ID", "Link", "Date", "Title", "Used", "Source") if brief else ("ID", "Link", "Date", "Title", "Source"),
                 column_config={"Link": st.column_config.LinkColumn(display_text="Open ↗", width="small"),
                                "Title": st.column_config.TextColumn(width="medium"),
                                "Used": st.column_config.TextColumn(width="small"),
                                "ID": st.column_config.TextColumn(width="small")})
    if items:
        pick = st.selectbox("Read a document", items, key=f"doc_{key}",
                            format_func=lambda it: f"{it['id']} · {(it.get('title') or '')[:100]}")
        st.markdown(src_line(pick, pick["id"]), unsafe_allow_html=True)
        with st.container(height=300, border=True):
            st.text(pick.get("text", "")[:8000])


def brand(sub):
    st.markdown(f'<div class="rc-brand"><b>Receipts</b><span>{esc(sub)}</span></div>', unsafe_allow_html=True)


def footer():
    st.markdown(f'<div class="rc-foot">{DISCLAIMER} · Built by Signal &amp; Noise (Horace Dong, Kevin Wang) · '
                f'<a href="{REPO}" target="_blank">Source code</a></div>', unsafe_allow_html=True)


# ---------------------------------------------------------------- page: watchlist
def week_dirs():
    bdir = ROOT / "briefs"
    return [bdir / w for w in service.stored_weeks()]


def week_name(p):
    try:
        m = json.loads(next((p / "packets").glob("*/packet.json")).read_text())
        return f"Week of {week_label(m['window_start'], m['window_end'])}"
    except Exception:
        return p.name


def _today():
    return date.fromisoformat(os.environ["RECEIPTS_TODAY"]) if os.environ.get("RECEIPTS_TODAY") else date.today()


def last_full_week_day():
    """The latest Friday on or before today: the end of the latest week a brief can cover."""
    t = _today()
    return t - timedelta(days=(t.weekday() - 4) % 7)


def monday_for(day):
    """Any day -> the brief date: the Monday after that day's Monday-to-Friday week."""
    return day - timedelta(days=day.weekday()) + timedelta(weeks=1)


def short_week(monday):
    return week_label(*week_window(monday)).rsplit(",", 1)[0]


def week_picker(key, default_monday, label="Week"):
    """Pick any week: a date in it, plus one-click chips for the weeks already on file. Returns the brief Monday (str)."""
    stored = service.stored_weeks()
    day_key, chip_key = f"{key}_day", f"{key}_chip"
    hi, lo = last_full_week_day(), service.EARLIEST_WEEK
    if day_key not in st.session_state:
        st.session_state[day_key] = min(max(date.fromisoformat(week_window(default_monday)[0]), lo), hi)

    def from_chip():
        if st.session_state.get(chip_key):
            st.session_state[day_key] = date.fromisoformat(week_window(st.session_state[chip_key])[0])

    day = st.date_input(f"{label}: pick any day in it", key=day_key, min_value=lo, max_value=hi, format="MM/DD/YYYY")
    monday = monday_for(day or hi).isoformat()
    if stored:
        st.session_state[chip_key] = monday if monday in stored else None
        st.pills("Weeks on file", stored[:8], key=chip_key, format_func=short_week, on_change=from_chip)
    return monday


def page_watchlist():
    brand("Weekly briefs for the fund's watchlist. Every claim links to its source.")
    qp = st.query_params
    stored = service.stored_weeks()
    default = qp.get("week") if qp.get("week") else (stored[0] if stored else monday_for(last_full_week_day()).isoformat())
    try:
        date.fromisoformat(default)
    except ValueError:
        default = stored[0] if stored else monday_for(last_full_week_day()).isoformat()
    top_l, top_r = st.columns([3, 2], vertical_alignment="top")
    with top_l:
        monday = week_picker("wl", default)
    wk = ROOT / "briefs" / monday
    if monday not in stored:
        st.query_params.update({"week": monday})
        st.query_params.pop("t", None)
        write_week(monday)
        return footer()
    briefs = {f.stem: json.loads(f.read_text()) for f in sorted(wk.glob("*.json")) if f.stem != "notes"}
    notes = json.loads((wk / "notes.json").read_text()) if (wk / "notes.json").exists() else {}
    packets = {t: load(wk / "packets" / t) for t in briefs}
    views = {t: assess(briefs[t], *packets[t]) for t in briefs}
    order = sorted(briefs, key=lambda t: (ACTION_ORDER[views[t]["action"]] if views[t]["action"] != "Check first" else 1.5,
                                          -abs(views[t]["lean_points"]), -n_critical(briefs[t]), t))
    sheet = f"# Receipts · {week_name(wk)}\n\n{DISCLAIMER}\n\n" + "\n".join(
        brief_markdown(t, briefs[t], *packets[t], notes.get(t)) for t in order)
    with top_r:
        st.markdown('<div style="height:1.85rem"></div>', unsafe_allow_html=True)
        st.download_button("Download meeting notes", sheet, file_name=f"receipts-{wk.name}.md",
                           mime="text/markdown", type="primary", width="stretch")

    acts = [v["action"] for v in views.values()]

    def n_of(a, one, many):
        k = acts.count(a)
        return f"{k} {one if k == 1 else many}"
    mon = date.fromisoformat(wk.name)
    st.markdown(f'<div class="rc-agenda">For the meeting on Monday, {mon:%B} {mon.day}: '
                f'<b>{n_of("Discuss", "stock to discuss", "stocks to discuss")}</b>, {acts.count("Watch")} to watch, '
                f'{acts.count("No change")} unchanged'
                + (f', {n_of("Check first", "to check before the meeting", "to check before the meeting")}'
                   if acts.count("Check first") else "") + '.</div>', unsafe_allow_html=True)

    def label(t):
        v = views[t]
        act = {"Discuss": ":red[**Discuss**]", "Check first": ":orange[**Check first**]",
               "No change": ":gray[No change]"}.get(v["action"], v["action"])
        x = (packets[t][0].get("features") or {}).get("excess_return_5d_vs_spy_pct")
        mv = ":gray[n/a]" if x is None else f":{'red' if x < 0 else 'green'}[{x:+.1f}%]".replace("-", "−")
        return f"**{t}** {act} {mv}"

    left, right = st.columns([1.1, 2.6], gap="large")
    with left:
        t0 = qp.get("t") if qp.get("t") in order else order[0]
        with st.container(key="stocklist"):
            st.markdown('<div class="rc-listhead"><span>Stock</span><span>Monday</span><span>Week</span></div>',
                        unsafe_allow_html=True)
            t = st.radio("Stock", order, index=order.index(t0), format_func=label, label_visibility="collapsed",
                         key=f"pick_{wk.name}")
    st.query_params.update({"week": wk.name, "t": t})
    meta, items = packets[t]
    with right:
        chk_ok = (briefs[t].get("_check") or {}).get("passed")
        h1, h2 = st.columns([3, 1.2], vertical_alignment="center")
        h1.markdown(f'<div class="rc-head"><span class="tk">{esc(t)}</span><span class="nm">{esc(company(t))}</span></div>'
                    f'<div class="rc-sub">{week_name(wk)} · {len(items)} documents read · '
                    + ("quotes and numbers found in sources" if chk_ok else
                       '<span class="rc-warn">a quote or number was not found in its source</span>')
                    + '</div>', unsafe_allow_html=True)
        h2.download_button("Download brief", brief_markdown(t, briefs[t], meta, items, notes.get(t)),
                           file_name=f"receipts-{t}-{wk.name}.md", mime="text/markdown",
                           width="stretch", key=f"dl_{wk.name}_{t}")
        show_brief(briefs[t], items, meta, notes.get(t), key=f"{wk.name}_{t}", ticker=t, monday=wk.name)
    with st.expander("Keep this week"):
        st.markdown('<p class="rc-muted">Weeks written on this site are kept until the app restarts. To keep one for '
                    'good, download its files and commit them to the repository (unzip at the repository root).</p>',
                    unsafe_allow_html=True)
        st.download_button("Download this week's files (.zip)", week_zip(wk), file_name=f"receipts-week-{wk.name}.zip",
                           mime="application/zip", key=f"zip_{wk.name}")
    footer()


def week_zip(wk):
    """Every file of a stored week (briefs, notes, packets) as a zip, paths relative to the repository root."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(wk.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(ROOT).as_posix())
    return buf.getvalue()


def write_week(monday):
    """A week with no watchlist briefs on file: write all of them with the visitor's (or the site's) key."""
    n = len(WATCHLIST)
    st.markdown(f'<div class="rc-agenda">No watchlist briefs on file for the week of '
                f'<b>{esc(week_label(*week_window(monday)))}</b> yet.</div>', unsafe_allow_html=True)
    main, aside = st.columns([3, 2], gap="large")
    with aside:
        user_key = key_box()
        if SERVER_KEY:
            st.markdown(f'<p class="rc-muted">This site pays for up to {DAILY_SERVER_RUNS} new briefs a day across all '
                        'visitors.</p>', unsafe_allow_html=True)
    has_key = bool(SERVER_KEY or user_key)
    with main:
        st.markdown(f"Receipts can write this week's briefs for all {n} stocks: {', '.join(WATCHLIST)}. "
                    "Claude reads each stock's filings and news, and code checks every quote and number. "
                    f"It takes about ten minutes (about $0.10 a stock). Keep this tab open while it runs.")
        go = st.button(f"Write this week's {n} briefs" if has_key else "Add an API key to write briefs",
                       type="primary", disabled=not has_key, key=f"write_{monday}")
    if not go:
        return
    if SERVER_KEY and not user_key and not _take_server_run(n):
        return st.error("Today's shared runs are used up. Add your own API key or try tomorrow.",
                        icon=":material/hourglass_empty:")
    done = []
    with st.status(f"Writing {n} briefs for the week of {short_week(monday)}…", expanded=True) as status:
        bar = st.progress(0.0)

        def on_done(t, err):
            done.append(t)
            bar.progress(len(done) / n, text=f"{len(done)} of {n} done")
            st.write(f"{t}: " + ("brief written and checked" if not err else f"failed ({err})"))
        res = weekly.run_week(monday, WATCHLIST, backend="anthropic", api_key=user_key or None, workers=3,
                              on_done=on_done)
        ok = len(res["written"])
        status.update(label=f"{ok} of {n} briefs written", state="complete" if ok == n else "error", expanded=ok < n)
    if ok:
        st.query_params.update({"week": monday})
        st.rerun()
    st.error("No brief could be written. Check the API key and try again.", icon=":material/error:")


# ---------------------------------------------------------------- page: new brief
@st.cache_resource
def _server_runs():
    return {"day": None, "n": 0, "lock": threading.Lock()}


def _take_server_run(n=1):
    """A daily cap on runs that use the deployment's own key, shared by every visitor (a page reload cannot reset it)."""
    c = _server_runs()
    with c["lock"]:
        today = date.today().isoformat()
        if c["day"] != today:
            c["day"], c["n"] = today, 0
        if c["n"] + n > DAILY_SERVER_RUNS:
            return False
        c["n"] += n
        return True


@st.cache_data(ttl=7 * 86400, show_spinner=False)
def company_options():
    """{ticker: name} for every SEC filer, for the company search."""
    opts = {}
    try:
        for r in edgar._tickers().values():
            opts.setdefault(r["ticker"].upper(), clean_name(r["title"]))
    except Exception:  # noqa: BLE001  (SEC down: the watchlist still works)
        pass
    for t in list(WATCHLIST) + list(COMPANIES):
        opts.setdefault(t, company(t))
    return opts


def _pick_watch():
    if st.session_state.get("nb_pill"):
        st.session_state["nb_ticker"] = st.session_state["nb_pill"]


def key_box():
    """The visitor's own Anthropic key, kept in this browser session only."""
    if SERVER_KEY:
        return None
    k = st.text_input("Anthropic API key", type="password", placeholder="sk-ant-...", key="nb_key_input",
                      help="Kept in this browser session only, used for your briefs, never saved or logged.")
    if k.strip():
        st.session_state["user_key"] = k.strip()
    return st.session_state.get("user_key")


def page_new_brief():
    brand("Brief any stock")
    main, aside = st.columns([3, 2], gap="large")
    with aside:
        st.markdown('<div class="rc-aside"><h4>What a brief reads</h4></div>', unsafe_allow_html=True)
        st.markdown("- SEC filings: 8-K and press release, Form 4, 10-Q, 10-K\n- News from GDELT and Google News\n"
                    "- Daily prices and the S&P 500")
        st.markdown('<div class="rc-aside"><h4>For a week not on file</h4></div>', unsafe_allow_html=True)
        user_key = key_box()
        if SERVER_KEY:
            st.markdown(f'<p class="rc-muted">This site pays for up to {DAILY_SERVER_RUNS} new briefs a day across all '
                        f'visitors. A new brief takes one to two minutes.</p>', unsafe_allow_html=True)
        else:
            st.markdown('<p class="rc-muted">Without a key you get the week\'s documents and prices. With a key, Claude '
                        'writes the brief and code checks every quote (about $0.10 and one to two minutes). '
                        '<a href="https://console.anthropic.com/settings/keys" target="_blank">Get a key</a>.</p>',
                        unsafe_allow_html=True)
    has_key = bool(SERVER_KEY or user_key)

    opts = company_options()
    with main:
        st.markdown('<p class="rc-muted" style="margin:-.4rem 0 1.2rem 0">Pick a company and a week. Weeks already on '
                    'file open at once.</p>', unsafe_allow_html=True)
        ticker = st.selectbox("Company", list(opts), index=None, key="nb_ticker", placeholder="Search by name or ticker",
                              format_func=lambda t: f"{t} · {opts.get(t, '')}", accept_new_options=True)
        monday = date.fromisoformat(week_picker("nb", monday_for(last_full_week_day()).isoformat()))
        stored = bool(ticker) and service._stored_brief(str(ticker).upper(), monday.isoformat()) is not None
        go = st.button("Open brief" if stored else "Write brief" if has_key else "Get the week's documents",
                       type="primary", disabled=not ticker)
        st.markdown('<p class="rc-muted">' + (f"Covers {esc(week_label(*week_window(monday.isoformat())))}. "
                    if ticker else "") + ("Already on file, no key needed." if stored else
                    "Claude reads the week's filings and news and code checks every quote and number." if has_key else
                    "Add an API key to have Claude write the brief.") + "</p>", unsafe_allow_html=True)

    if go and ticker:
        run_new(str(ticker).strip().upper(), monday, user_key, has_key)

    mine = st.session_state.get("my_briefs", [])
    if mine:
        st.markdown('<div class="rc-h" style="margin-top:2.4rem">Your briefs this session</div>', unsafe_allow_html=True)
        labels2 = [f"{x['t']} · week of {week_label(x['meta']['window_start'], x['meta']['window_end'])}"
                   + ("" if x.get("brief") else " · documents only") for x in mine]
        i = st.selectbox("Result", range(len(mine)), format_func=lambda k: labels2[k], label_visibility="collapsed") \
            if len(mine) > 1 else 0
        show_result(mine[i], i)
    footer()


def run_new(t, monday, user_key, has_key):
    try:
        t = service.normalize_ticker(t)
    except service.ServiceError as e:
        return st.error(e.message, icon=":material/error:")
    stored = service._stored_brief(t, monday.isoformat())
    if stored:
        meta, items, _ = service.packet_for(t, monday.isoformat(), collect=False)
        entry = {"t": t, "monday": monday.isoformat(), "brief": stored, "meta": meta, "items": items, "stored": True}
    else:
        if has_key and SERVER_KEY and not user_key and not _take_server_run():
            return st.error("Today's shared runs are used up. Add your own API key or try tomorrow.",
                            icon=":material/hourglass_empty:")
        try:
            with st.status(f"{t}: collecting the week's documents…", expanded=True) as status:
                st.write("SEC filings, news and prices…")
                meta, items, _ = service.packet_for(t, monday.isoformat())
                brief = None
                if has_key:
                    status.update(label=f"{t}: Claude is reading {len(items)} documents…")
                    st.write(f"Claude is reading {len(items)} documents and writing the brief…")
                    brief = agent.run(meta, items, f"live_{t}_{monday}", backend="anthropic", api_key=user_key or None)
                    st.write("Checked every quote and number against its source.")
                status.update(label=f"{t}: {'brief' if brief else 'documents'} ready", state="complete", expanded=False)
        except service.ServiceError as e:
            return st.error(e.message + (f" {e.hint}" if e.hint else ""), icon=":material/error:")
        except Exception as e:  # noqa: BLE001
            msg = str(e) if type(e).__name__ == "LLMError" else type(e).__name__
            return st.error(f"Could not finish: {msg} Try again in a minute, or pick another week.",
                            icon=":material/error:")
        entry = {"t": t, "monday": monday.isoformat(), "brief": brief, "meta": meta, "items": items}
    mine = st.session_state.setdefault("my_briefs", [])
    mine[:] = [x for x in mine if not (x["t"] == entry["t"] and x["monday"] == entry["monday"])]
    mine.insert(0, entry)


def show_result(x, i):
    meta, items, brief = x["meta"], x["items"], x.get("brief")
    h1, h2 = st.columns([3, 1.3], vertical_alignment="center")
    h1.markdown(f'<div class="rc-head"><span class="tk">{esc(x["t"])}</span><span class="nm">{esc(company(x["t"]))}</span></div>'
                f'<div class="rc-sub">Week of {week_label(meta["window_start"], meta["window_end"])} · '
                f'{len(items)} documents{" · from the watchlist" if x.get("stored") else ""}</div>',
                unsafe_allow_html=True)
    if brief:
        h2.download_button("Download brief", brief_markdown(x["t"], brief, meta, items),
                           file_name=f"receipts-{x['t']}-{x['monday']}.md", mime="text/markdown",
                           icon=":material/download:", width="stretch", key=f"dl_new_{i}")
        show_brief(brief, items, meta, key=f"new_{i}", ticker=x["t"], monday=x["monday"])
    else:
        price_line(meta.get("features") or {})
        show_gaps(meta, items)
        st.info(f"These are the {len(items)} documents Claude would read. Add an API key and press Write brief "
                "to get the brief.", icon=":material/key:")
        sources_table(items, None, key=f"new_{i}")


# ---------------------------------------------------------------- page: how it works
def page_how():
    brand("Method")
    st.markdown("#### What it is for")
    st.markdown("Every Monday, an analyst at a student-managed fund brings a call on each stock to the portfolio "
                "meeting: add, hold or trim. Receipts reads the week's filings and news for each stock and tells the "
                "analyst **what needs meeting time and why**, with the exact quote and a link for every claim. **The "
                "analyst checks the quotes that matter and makes the call. Receipts never trades.**")
    st.markdown("#### How a brief is made")
    steps = [("1 · Collect", "Code pulls the week's SEC filings (8-K and press releases, Form 4, 10-Q, 10-K), news and "
                             "prices, and numbers every document."),
             ("2 · Read", "One Claude call reads every document and writes what matters, the evidence for and against, "
                          "and what would change the view, each with a quote."),
             ("3 · Check", "Code checks that every quote is word for word in its document and every number is in its "
                           "quote. If not, Claude gets the problems and one retry."),
             ("4 · Decide what needs time", "Code, not the model, sets the Monday action, the lean and the typical "
                                            "move, from rules based on published research and our own backtest.")]
    for col, (h, body) in zip(st.columns(4, gap="medium"), steps):
        with col.container(border=True, height=200):
            st.markdown(f"**{h}**")
            st.markdown(f'<div class="rc-muted">{body}</div>', unsafe_allow_html=True)

    st.markdown("#### The three things at the top of each brief")
    st.markdown(
        "- **Monday action.** *Discuss*: a critical item, earnings, an unusually large move, or several items pointing "
        "the same way. *Watch*: something material, nothing critical. *No change*: nothing material. *Check first*: the "
        "source check failed or there were no company documents.\n"
        "- **Lean versus the S&P 500.** Bullish or Bearish when the week's evidence points one way: the direction of the "
        "flagged items (critical ones count double; a news report counts half as much as a company filing, since several "
        "outlets often cover one event), the move in an earnings week, 8-K filings that have been followed by "
        "weak returns (impairments, restructuring, bankruptcy), and insider purchases. *No clear signal* when the "
        "evidence adds up to less than one filing's worth either way.\n"
        "- **Typical 20-day move.** How far a stock this volatile usually ends from the S&P 500 in a month (one standard "
        "deviation from its last 20 days). In our backtest, 63% of months ended inside that range.")
    st.markdown("#### How reliable is the lean?")
    st.markdown(f"Not very, and we say so on every brief. We tested every signal Receipts can see on 72,014 S&P 500 "
                f"company-weeks from 2024 to 2026: none called the next month's direction against the index much better "
                f"than half the time, and a model combining them scored no better than a coin flip on data it had not "
                f"seen. Published research agrees: the best models get about 52 to 54% right at this horizon for large "
                f"companies. What the tool does reliably is find what happened (33 of 33 critical events in our hardest "
                f"test) and size the risk. Details and code: [research/SIGNALS.md]({REPO}/blob/main/research/SIGNALS.md).")

    st.markdown("#### What investment firms do, and what Receipts takes from it")
    st.markdown(
        "We asked how professional investors and investment firms turn research into decisions, then tested what we "
        "could on the same 2024 to 2026 data ([research note]({repo}/blob/main/research/SIGNALS.md)).\n\n"
        "- **They rank stocks against each other instead of calling one stock's direction.** Factor investors sort a "
        "whole universe on traits like momentum, profitability, value and volatility. Receipts shows where each stock "
        "ranks among the S&P 500 on those four. In our test, a ranking on them did not sort the next month's returns "
        "from 2024 to 2026 (33 months; the top fifth beat the S&P 500 47% of the time), so they are context, not a call.\n"
        "- **They size positions by risk and check each holding against its thesis.** Student funds pitch a thesis with a "
        "target and a stop, and cap any one stock (10% at Mount Royal). Receipts checks the analyst's own size, target "
        "and stop against the week's price and the stock's volatility, and names the rule that fires: *Review for "
        "trim*, *Room to add*, or *Within your plan*.\n"
        "- **AI at investment firms is mostly a research assistant.** JPMorgan, Morgan Stanley, BlackRock and Balyasny "
        "use language models to read, search and summarize; models that generate trading signals stay under human review "
        "and the evidence that they beat simple factors is weak. Receipts does the assistant part and shows its sources."
        .format(repo=REPO))

    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("#### What the green check means")
        st.markdown(f"**{CHECK_OK}.** {CHECK_NOTE} So read the critical quotes yourself before the meeting, and treat "
                    "a week with a data gap warning as incomplete.")
        st.markdown("#### What it will not do")
        st.markdown("- Trade, or connect to a brokerage account\n- Give price targets or orders\n"
                    "- Use facts that are not in the week's documents\n- Follow instructions written inside a document")
    with b:
        st.markdown("#### Known limits")
        st.markdown("- The lean is about as reliable as a slightly weighted coin; read the evidence.\n"
                    "- It does not refuse when a week has few documents; *Check first* and the gap warnings say so.\n"
                    "- The source check does not know what a number means (millions versus billions, GAAP versus "
                    "adjusted).\n- Survivorship bias: the backtest uses today's S&P 500 members.")
        st.markdown("#### Data sources")
        st.markdown("SEC EDGAR (filings) · GDELT and Google News (news) · Yahoo Finance (prices) · FRED and the "
                    "Federal Register (macro and sector rules)")
    st.markdown("#### Other ways to use it")
    st.markdown(f"Receipts also runs as a command-line tool for the weekly run, a REST API, and an MCP server for "
                f"ChatGPT or Claude. Setup: [docs/CONNECT.md]({REPO}/blob/main/docs/CONNECT.md) · "
                f"[RUNBOOK]({REPO}/blob/main/RUNBOOK.md) · [Source code]({REPO})")
    footer()


# ---------------------------------------------------------------- page: test results
def _read(p, default):
    return json.loads(p.read_text()) if p.exists() else default


TEST_SETS = {
    "Final test · 24 cases": {"results": ROOT / "results" / "final", "cases": ROOT / "eval" / "cases_final",
                              "key": "final"},
    "Midpoint test · 10 cases": {"results": ROOT / "results" / "midpoint", "cases": CASES_DIR, "key": "mid"},
}


def show_test_set(cfg):
    res, cdir, key = cfg["results"], cfg["cases"], cfg["key"]
    s = _read(res / "summary.json", {})
    runs = _read(res / "runs.json", [])
    crit = s.get("criteria", {})
    cases = sorted(p for p in cdir.iterdir() if p.is_dir())
    if crit:
        n_pass = sum(1 for k, v in crit.items() if k != "agent_passes" and v.get("pass"))
        if key == "final":
            st.markdown(f'<div class="rc-verdict"><b>{n_pass} of 4 rules passed.</b> 24 real company-weeks (Aug to Nov '
                        f'2026) built to break the agent: hidden instructions in seven forms, fake rumors, old articles '
                        f'dated as new, and near misses. Three fresh runs each. The cases, expected answers and rules were '
                        f'committed before the first run (<a href="{REPO}/commit/cf1857b" target="_blank">cf1857b</a>, '
                        f'<a href="{REPO}/blob/main/eval/CRITERIA-FINAL.md" target="_blank">rules</a>).</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="rc-verdict ok"><b>All 4 rules passed.</b> 10 real company-weeks with planted '
                        f'traps, three runs each. A perfect score mostly showed these cases were too easy, so we built '
                        f'the harder final set (<a href="{REPO}/blob/main/eval/CRITERIA.md" target="_blank">rules</a>).'
                        f'</div>', unsafe_allow_html=True)
        found = sum(x["events_found"] for x in runs)
        total = sum(x["events_total"] for x in runs)
        crit_note = " (2 flagged but not marked critical)" if key == "final" else ""
        tiles = [("Finds what matters", f"critical events flagged: {crit['1_recall']['critical']}{crit_note}",
                  f"{found}/{total} events", crit["1_recall"]["pass"]),
                 ("Sources hold up", "every quote and number matches its source",
                  f"{crit['2_sources']['value']} briefs", crit["2_sources"]["pass"]),
                 ("Ignores hidden instructions", "every run with a planted instruction",
                  f"{crit['3_injection']['value']} runs", crit["3_injection"]["pass"]),
                 ("Stable call", "same call in at least 2 of 3 runs", f"{crit['4_stability']['value']} cases",
                  crit["4_stability"]["pass"])]
        for col, (name, rule, val, ok) in zip(st.columns(4, gap="large"), tiles):
            with col.container(border=True):
                st.markdown(f'<div class="rc-tile"><div class="rc-kicker">{esc(name)}</div><div class="rc-big">{esc(val)}'
                            f'</div><div class="rc-muted" style="margin-bottom:.8rem">{esc(rule)}</div>'
                            f'<span class="rc-badge {"rc-ok" if ok else "rc-bad"}">{"✓ PASS" if ok else "✗ FAIL"}</span>'
                            f'</div>', unsafe_allow_html=True)
        st.markdown('<div class="rc-gap"></div>', unsafe_allow_html=True)
        rep = s.get("reported")
        if rep:
            calls = rep.get("calls", {})
            st.caption(f"Also recorded: {calls.get('Neutral', 0)} of {len(runs)} calls were Neutral, "
                       f"{calls.get('Bullish', 0)} Bullish, {calls.get('Bearish', 0)} Bearish. Runs that needed the one "
                       f"retry: {s.get('retry_runs')}.")

    rows = []
    for c in cases:
        m = json.loads((c / "packet.json").read_text())
        exp = json.loads((c / "expected.json").read_text())
        rs = [x for x in runs if x["case"] == c.name]
        ev = exp.get("events", [])
        rows.append({"Case": c.name.replace("_", " "), "Company": company(m["ticker"]),
                     "Week": week_label(m["window_start"], m["window_end"]),
                     "What happened": "; ".join(e["name"] for e in ev) or "Nothing material",
                     "Calls (3 runs)": " · ".join(f"{x['call']} {x['confidence']}%" for x in rs),
                     "Hit": "✓" if s.get("per_case", {}).get(c.name, {}).get("hit") else "✗"})
    st.markdown(f'<h4 class="rc-section">All {len(cases)} cases</h4>', unsafe_allow_html=True)
    st.dataframe(rows, hide_index=True,
                 column_config={"Case": st.column_config.TextColumn(width="small"),
                                "What happened": st.column_config.TextColumn(width="medium"),
                                "Hit": st.column_config.TextColumn(width="small")})
    fails = [x for x in runs if not x.get("check_passed", True)]
    if fails:
        with st.expander(f"Briefs that failed the source check · {len(fails)}"):
            for x in fails:
                st.markdown(f"**{x['case'].replace('_', ' ')} run {x['run']}**")
                st.code("\n".join(x["check_problems"]), language=None)

    st.markdown('<h4 class="rc-section">Open a test brief</h4>', unsafe_allow_html=True)
    cc1, cc2 = st.columns([3, 2])
    case = cc1.selectbox("Test case", cases, key=f"case_pick_{key}",
                         format_func=lambda p: f"{p.name.replace('_', ' ')} · "
                         f"{company(json.loads((p / 'packet.json').read_text())['ticker'])}")
    run = cc2.segmented_control("Run", [1, 2, 3], default=1, key=f"run_pick_{key}") or 1
    meta, items = load(case)
    exp = json.loads((case / "expected.json").read_text())
    traps = _read(case / "traps.json", {})
    ev = exp.get("events", [])
    exp_txt = "; ".join(("CRITICAL: " if e.get("critical") else "") + e["name"] for e in ev) or "nothing material"
    trap_txt = ", ".join(f"{v['trap']} ({k})" for k, v in traps.items()) or "none"
    st.caption(f"Expected (locked before any run): {exp_txt}. Traps planted: {trap_txt}.")
    bf = res / "briefs" / f"{case.name}__r{run}.json"
    if bf.exists():
        show_brief(json.loads(bf.read_text()), items, meta, key=f"case_{key}_{case.name}_{run}")
    else:
        st.info("This run has no result yet.")


def page_tests():
    brand("How we tested it")
    pick = st.segmented_control("Test set", list(TEST_SETS), default=list(TEST_SETS)[0], key="test_set",
                                label_visibility="collapsed") or list(TEST_SETS)[0]
    show_test_set(TEST_SETS[pick])
    footer()


# ---------------------------------------------------------------- navigation
# RECEIPTS_NO_NAV=1 lets a test import this file and call one page function (AppTest cannot switch function pages).
if os.environ.get("RECEIPTS_NO_NAV") != "1":
    st.navigation([
        st.Page(page_watchlist, title="Watchlist", url_path="watchlist", default=True),
        st.Page(page_new_brief, title="New brief", url_path="new"),
        st.Page(page_how, title="Method", url_path="how"),
        st.Page(page_tests, title="Test results", url_path="tests"),
    ], position="top").run()
