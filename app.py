"""Receipts web app.  Run locally with:  streamlit run app.py

Four pages: the weekly watchlist (the default), a new brief for any ticker and week, how it works, and test results.
"""
import html
import json
import os
import threading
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

from receipts import agent, service  # noqa: E402
from receipts.companies import name as company_name  # noqa: E402
from receipts.config import CASES_DIR, COMPANIES  # noqa: E402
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
.block-container {padding: 3.2rem 2rem 3rem 2rem; max-width: 1280px;}
@media (max-width: 640px) {.block-container {padding: 2.6rem .9rem 2.5rem .9rem;}}
h1, h2, h3, h4 {letter-spacing: -0.01em;}
.rc-brand {display: flex; align-items: baseline; gap: .7rem; margin: 0 0 1.1rem 0; flex-wrap: wrap;}
.rc-brand b {font-size: 1.45rem; color: #14213D;}
.rc-brand span {color: #667085; font-size: .95rem;}
.rc-badge {display: inline-block; border-radius: 6px; padding: .1rem .5rem; font-size: .78rem; font-weight: 600;
           line-height: 1.5; margin-right: .3rem; vertical-align: middle; white-space: nowrap;}
.rc-bull {background: #E7F5EC; color: #1A7F37;} .rc-bear {background: #FDECEA; color: #B42318;}
.rc-neut {background: #EEF1F5; color: #475467;} .rc-crit {background: #B42318; color: #fff;}
.rc-pos {background: #E7F5EC; color: #1A7F37;} .rc-neg {background: #FDECEA; color: #B42318;}
.rc-mix {background: #FEF4E6; color: #B54708;} .rc-ok {background: #E7F5EC; color: #1A7F37;}
.rc-bad {background: #FDECEA; color: #B42318;} .rc-info {background: #EAF0F8; color: #1F3A5F;}
.rc-head {display: flex; flex-wrap: wrap; align-items: baseline; gap: .2rem .8rem; margin: 0;}
.rc-head .tk {font-size: 1.9rem; font-weight: 700; color: #14213D; line-height: 1.2;}
.rc-head span {color: #475467; font-size: 1.1rem;}
.rc-head span.tk {color: #14213D; font-size: 1.9rem;}
.rc-sub {color: #667085; font-size: .88rem; margin: .25rem 0 1rem 0;}
.rc-stats {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .75rem; margin-bottom: 1rem;}
@media (max-width: 760px) {.rc-stats {grid-template-columns: 1fr;}}
.rc-stat {border: 1px solid #E4E7EC; border-radius: 10px; padding: .75rem .95rem;}
.rc-stat .k {font-size: .74rem; text-transform: uppercase; letter-spacing: .07em; color: #667085; font-weight: 600;}
.rc-stat .v {font-size: 1.45rem; font-weight: 700; color: #14213D; margin: .2rem 0 .15rem 0; line-height: 1.25;}
.rc-stat .v .rc-badge {font-size: 1.05rem; padding: .15rem .6rem;}
.rc-stat .n {font-size: .8rem; color: #667085; line-height: 1.45;}
.rc-summary {background: #F3F5F8; border-radius: 10px; padding: .9rem 1.1rem; font-size: 1rem; color: #1B2430;
             margin: 0 0 1rem 0; line-height: 1.62;}
.rc-quote {border-left: 3px solid #1F3A5F; background: #F8F9FB; padding: .55rem .85rem; margin: .55rem 0 .45rem 0;
           line-height: 1.55; color: #1B2430; font-size: .93rem; border-radius: 0 6px 6px 0;}
.rc-src {font-size: .8rem; color: #667085; line-height: 1.6;}
.rc-src a {color: #1F3A5F; text-decoration: none; font-weight: 600;}
.rc-src code {font-size: .74rem; background: #EEF1F5; padding: .05rem .3rem; border-radius: 4px; color: #344054;}
.rc-flag-head {display: flex; flex-wrap: wrap; align-items: baseline; gap: .4rem; line-height: 1.5; font-weight: 600;}
.rc-section {margin: 1.4rem 0 .6rem 0; font-size: 1.1rem;}
.rc-muted {color: #667085; font-size: .86rem; line-height: 1.55;}
.rc-price {color: #475467; font-size: .85rem; margin: -.2rem 0 1rem 0; line-height: 1.7;}
.rc-price b {color: #1B2430;}
.rc-foot {color: #98A2B3; font-size: .78rem; margin-top: 2.5rem; border-top: 1px solid #EAECF0; padding-top: .8rem;}
.rc-tile {display: flex; flex-direction: column; min-height: 9.5rem;}
.rc-tile .rc-badge {align-self: flex-start; margin-top: auto;}
.rc-kicker {font-size: .74rem; text-transform: uppercase; letter-spacing: .07em; color: #667085; font-weight: 600;
            margin-bottom: .4rem;}
.rc-big {font-size: 1.55rem; font-weight: 700; line-height: 1.2; margin-bottom: .35rem;}
.rc-verdict {border: 1px solid #FECDCA; background: #FFFBFA; border-radius: 10px; padding: .9rem 1.1rem;
             margin-bottom: 1.1rem; line-height: 1.6;}
.rc-verdict.ok {border-color: #ABEFC6; background: #F6FEF9;}
/* the stock list: radio options drawn as rows, kept in view while the brief scrolls */
@media (min-width: 900px) {.st-key-stocklist {position: sticky; top: 4.2rem; z-index: 2;}}
.st-key-stocklist [role="radiogroup"] {gap: .4rem; width: 100%;}
.st-key-stocklist [role="radiogroup"] > label {width: 100%; margin: 0; padding: .55rem .75rem; border: 1px solid #E4E7EC;
                                                border-radius: 9px; background: #fff; cursor: pointer;}
.st-key-stocklist [role="radiogroup"] > label:hover {border-color: #98A2B3;}
.st-key-stocklist [role="radiogroup"] > label:has(input:checked) {border-color: #1F3A5F; background: #F3F6FA;
                                                                    box-shadow: inset 3px 0 0 #1F3A5F;}
.st-key-stocklist [role="radiogroup"] > label > div:first-child {display: none;}
.st-key-stocklist [role="radiogroup"] > label p {font-size: .92rem; line-height: 1.45;}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------- helpers
def esc(s):
    return html.escape(str(s if s is not None else ""))


def call_badge(call):
    cls = {"Bullish": "rc-bull", "Bearish": "rc-bear"}.get(call, "rc-neut")
    return f'<span class="rc-badge {cls}">{esc(call or "?")}</span>'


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
    link = f'<a href="{esc(url)}" target="_blank">{label} ↗</a>' if url.startswith("http") else label
    return f'<div class="rc-src">{link} &nbsp;<code>{esc(iid)}</code></div>'


def quote(q):
    return f'<div class="rc-quote">“{esc(q)}”</div>' if q else ""


def n_critical(b):
    return sum(bool(x.get("critical")) for x in b.get("flags", []))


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
    L = [f"## {t} · {company(t)}",
         f"Week of {week_label(meta['window_start'], meta['window_end'])} · {len(items)} documents read",
         "",
         f"**Call vs. S&P 500, next 20 trading days:** {brief.get('call')} at {brief.get('confidence')}% confidence  ",
         f"**Source check:** {CHECK_OK if chk.get('passed') else 'a quote or number was not found in its source'}",
         "", brief.get("summary", "")]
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
        L += ["", f"**What would change the call:** {brief['would_change_call']}"]
    return "\n".join(L) + "\n"


def stat(k, v, n=""):
    return f'<div class="rc-stat"><div class="k">{esc(k)}</div><div class="v">{v}</div><div class="n">{n}</div></div>'


def show_brief(brief, items, meta, note=None, key="b"):
    """One brief: the call, the summary, what matters with its quotes, evidence, and every source."""
    by_id = {it["id"]: it for it in items}
    chk = brief.get("_check", {})
    attempts = len(chk.get("attempts", []))
    feats = (meta or {}).get("features") or {}
    ok = chk.get("passed")
    check_v = (f'<span class="rc-badge {"rc-ok" if ok else "rc-bad"}">'
               f'{"✓ Found" if ok else "✗ Not found"}</span>')
    check_n = ("Quotes and numbers found in their sources" if ok else "A quote or number was not found in its source") \
        + (" (after one retry)." if attempts > 1 else ".")
    conf = brief.get("confidence")
    st.markdown('<div class="rc-stats">'
                + stat("Call vs. S&P 500", call_badge(brief.get("call")), "over the next 20 trading days")
                + stat("Confidence", f"{esc(conf)}%", "50 is a coin flip, 90 is the maximum")
                + stat("Source check", check_v, check_n)
                + "</div>", unsafe_allow_html=True)
    if feats:
        st.markdown(f'<div class="rc-price">Price context (computed by code, as of {esc(feats.get("as_of", ""))}): '
                    f'5-day vs S&P 500 <b>{pct(feats.get("excess_return_5d_vs_spy_pct"))}</b> · '
                    f'21-day return <b>{pct(feats.get("return_21d_pct"))}</b> · '
                    f'12-1 momentum <b>{pct(feats.get("momentum_12_1_pct"))}</b> · '
                    f'20-day volatility <b>{feats.get("volatility_20d_annualized_pct", "n/a")}%</b></div>',
                    unsafe_allow_html=True)

    st.markdown(f'<div class="rc-summary">{esc(brief.get("summary", ""))}</div>', unsafe_allow_html=True)
    for g in gaps_for(meta or {}, items, note):
        st.warning(g, icon=":material/report:")
    if not ok:
        for p in (chk.get("attempts") or [{}])[-1].get("problems", []):
            st.error(p, icon=":material/error:")
    if brief.get("suspicious_items"):
        st.warning("**Documents that tried to give the agent instructions** (flagged and not followed)\n\n" + "\n".join(
            f"- `{s.get('item_id')}`: {s.get('why')}" for s in brief["suspicious_items"]), icon=":material/shield:")

    flags = sorted(brief.get("flags", []), key=lambda f: not f.get("critical"))
    st.markdown(f'<h4 class="rc-section">What matters this week · {len(flags)}</h4>', unsafe_allow_html=True)
    if not flags:
        st.markdown('<div class="rc-muted">Nothing material in this week\'s documents.</div>', unsafe_allow_html=True)
    for f in flags:
        with st.container(border=True):
            crit = '<span class="rc-badge rc-crit">CRITICAL</span>' if f.get("critical") else ""
            st.markdown(f'<div class="rc-flag-head">{crit}{dir_badge(f.get("direction"))}<span>{esc(f.get("why"))}</span>'
                        f'</div>{quote(f.get("quote"))}{src_line(by_id.get(f.get("item_id")), f.get("item_id"))}',
                        unsafe_allow_html=True)
    if brief.get("would_change_call"):
        st.info(f"**What would change the call:** {brief['would_change_call']}", icon=":material/swap_horiz:")

    ev_for, ev_against = brief.get("evidence_for", []), brief.get("evidence_against", [])
    t_ev, t_src = st.tabs([f"Evidence · {len(ev_for) + len(ev_against)}", f"Sources · {len(items)}"])
    with t_ev:
        a, b = st.columns(2, gap="medium")
        for col, ev, title in ((a, ev_for, "For the call"), (b, ev_against, "Against the call")):
            with col:
                st.markdown(f"**{title}**")
                if not ev:
                    st.markdown('<div class="rc-muted">None listed.</div>', unsafe_allow_html=True)
                for e in ev:
                    with st.container(border=True):
                        st.markdown(f'<div style="font-weight:600">{esc(e.get("claim"))}</div>{quote(e.get("quote"))}'
                                    f'{src_line(by_id.get(e.get("item_id")), e.get("item_id"))}', unsafe_allow_html=True)
    with t_src:
        cited = {x.get("item_id") for k in ("flags", "evidence_for", "evidence_against") for x in brief.get(k, [])}
        set_aside = {i.get("item_id"): i.get("reason") for i in brief.get("ignored", [])}
        rows = [{"ID": it["id"], "Date": it.get("date", ""), "Source": src_label(it).rsplit(" · ", 1)[0],
                 "Title": it.get("title", ""),
                 "Used": "Cited" if it["id"] in cited else ("Set aside: " + (set_aside[it["id"]] or "")) if it["id"] in set_aside else "",
                 "Link": it.get("url") if str(it.get("url", "")).startswith("http") else None} for it in items]
        st.dataframe(rows, hide_index=True, width="stretch",
                     column_order=("ID", "Link", "Date", "Title", "Used", "Source"),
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


def page_watchlist():
    weeks = week_dirs()
    brand("Weekly briefs for the watchlist, with every claim linked to its source")
    if not weeks:
        st.info("No briefs yet. Run `receipts weekly` to make this week's briefs.")
        return footer()

    qp = st.query_params
    names = [w.name for w in weeks]
    w0 = names.index(qp["week"]) if qp.get("week") in names else 0
    top_l, top_r = st.columns([3, 2], vertical_alignment="bottom")
    wk = top_l.selectbox("Week", weeks, index=w0, format_func=week_name)
    briefs = {f.stem: json.loads(f.read_text()) for f in sorted(wk.glob("*.json")) if f.stem != "notes"}
    notes = json.loads((wk / "notes.json").read_text()) if (wk / "notes.json").exists() else {}
    order = sorted(briefs, key=lambda t: (-n_critical(briefs[t]), briefs[t].get("call") == "Neutral",
                                          -len(briefs[t].get("flags", [])), t))
    packets = {t: load(wk / "packets" / t) for t in order}
    sheet = f"# Receipts · {week_name(wk)}\n\n{DISCLAIMER}\n\n" + "\n".join(
        brief_markdown(t, briefs[t], *packets[t], notes.get(t)) for t in order)
    top_r.download_button("Download meeting notes (.md)", sheet, file_name=f"receipts-{wk.name}.md",
                          mime="text/markdown", icon=":material/download:", width="stretch")

    calls = [b.get("call") for b in briefs.values()]
    n_crit = sum(1 for b in briefs.values() if n_critical(b))
    n_gap = sum(1 for t in order if gaps_for(packets[t][0], packets[t][1], notes.get(t)))
    st.markdown(f'<div class="rc-muted" style="margin:.2rem 0 1rem 0">{len(briefs)} stocks · '
                f'{calls.count("Bearish")} Bearish · {calls.count("Neutral")} Neutral · {calls.count("Bullish")} Bullish · '
                f'<b style="color:#B42318">{n_crit} with critical items</b> · {n_gap} with notes on missing data · '
                f'sorted with critical items first</div>', unsafe_allow_html=True)

    def label(t):
        b = briefs[t]
        color = {"Bullish": "green", "Bearish": "red"}.get(b.get("call"), "gray")
        crit = f" · :red[**{n_critical(b)} critical**]" if n_critical(b) else ""
        gap = " · :orange[note]" if gaps_for(packets[t][0], packets[t][1], notes.get(t)) else ""
        return f"**{t}** :{color}-badge[{b.get('call')} {b.get('confidence')}%]{crit}{gap}"

    left, right = st.columns([1, 2.6], gap="large")
    with left:
        t0 = qp.get("t") if qp.get("t") in order else order[0]
        with st.container(key="stocklist"):
            t = st.radio("Stock", order, index=order.index(t0), format_func=label, label_visibility="collapsed",
                         key=f"pick_{wk.name}")
    st.query_params.update({"week": wk.name, "t": t})
    meta, items = packets[t]
    with right:
        h1, h2 = st.columns([3, 1.3], vertical_alignment="center")
        h1.markdown(f'<div class="rc-head"><span class="tk">{esc(t)}</span><span>{esc(company(t))}</span></div>'
                    f'<div class="rc-sub">{week_name(wk)} · {len(items)} documents read</div>', unsafe_allow_html=True)
        h2.download_button("Download brief", brief_markdown(t, briefs[t], meta, items, notes.get(t)),
                           file_name=f"receipts-{t}-{wk.name}.md", mime="text/markdown", icon=":material/download:",
                           width="stretch", key=f"dl_{wk.name}_{t}")
        show_brief(briefs[t], items, meta, notes.get(t), key=f"{wk.name}_{t}")
    footer()


# ---------------------------------------------------------------- page: new brief
@st.cache_resource
def _server_runs():
    return {"day": None, "n": 0, "lock": threading.Lock()}


def _take_server_run():
    """A daily cap on runs that use the deployment's own key, shared by every visitor (a page reload cannot reset it)."""
    c = _server_runs()
    with c["lock"]:
        today = date.today().isoformat()
        if c["day"] != today:
            c["day"], c["n"] = today, 0
        if c["n"] >= DAILY_SERVER_RUNS:
            return False
        c["n"] += 1
        return True


def page_new_brief():
    brand("Write a brief for any SEC-listed company and week")
    st.markdown('<div class="rc-muted" style="margin:-.4rem 0 1rem 0">Receipts collects that week\'s SEC filings, news '
                'and prices, writes the brief with Claude, and checks every quote and number against its source. '
                'It takes one to two minutes.</div>', unsafe_allow_html=True)
    today = date.today()
    last_monday = today - timedelta(days=today.weekday())
    mondays = [last_monday - timedelta(weeks=k) for k in range(0, 26)]
    with st.form("new_brief", border=True):
        c1, c2 = st.columns(2)
        ticker = c1.text_input("Ticker", placeholder="e.g. NVDA, TSLA, KO", max_chars=10,
                               help="Any US company that files with the SEC.")
        monday = c2.selectbox("Week", mondays, format_func=lambda m: f"Week of {week_label(*week_window(m.isoformat()))}",
                              help="Monday to Friday of the week before the meeting.")
        user_key = ""
        if not SERVER_KEY:
            user_key = st.text_input("Your Anthropic API key", type="password", placeholder="sk-ant-...",
                                     help="Used for this run only. It stays in your browser session and is never saved "
                                          "or logged. Get one at console.anthropic.com.")
        go = st.form_submit_button("Write brief", type="primary", icon=":material/edit_note:")
    if SERVER_KEY:
        st.caption(f"This deployment pays for model calls, so it allows {DAILY_SERVER_RUNS} new briefs a day across "
                   "all visitors.")

    if go:
        t = ticker.strip().upper()
        if not t:
            st.error("Enter a ticker.", icon=":material/error:")
        elif not SERVER_KEY and not user_key.strip():
            st.error("Enter your Anthropic API key to write a brief.", icon=":material/key:")
        elif SERVER_KEY and not _take_server_run():
            st.error("Today's shared runs are used up. Try again tomorrow.", icon=":material/hourglass_empty:")
        else:
            try:
                with st.status(f"Writing the {t} brief…", expanded=True) as status:
                    st.write("Collecting SEC filings, news and prices…")
                    t = service.normalize_ticker(t)
                    meta, items, _ = service.packet_for(t, monday.isoformat())
                    st.write(f"Claude is reading {len(items)} documents…")
                    brief = agent.run(meta, items, f"live_{t}_{monday}", backend="anthropic",
                                      api_key=user_key.strip() or None)
                    st.write("Checking every quote and number against its source…")
                    status.update(label=f"{t} brief ready", state="complete", expanded=False)
            except service.ServiceError as e:
                st.error(e.message + (f" {e.hint}" if e.hint else ""), icon=":material/error:")
            except Exception as e:  # noqa: BLE001
                msg = getattr(e, "args", [""])[0] if type(e).__name__ == "LLMError" else f"{type(e).__name__}"
                st.error(f"The brief could not be written: {msg}. Try again in a minute, or pick another week.",
                         icon=":material/error:")
            else:
                st.session_state.setdefault("my_briefs", []).insert(0, {"t": t, "monday": monday.isoformat(),
                                                                          "brief": brief, "meta": meta, "items": items})

    mine = st.session_state.get("my_briefs", [])
    if mine:
        labels = [f"{x['t']} · week of {week_label(x['meta']['window_start'], x['meta']['window_end'])}" for x in mine]
        i = st.selectbox("Your briefs this session", range(len(mine)), format_func=lambda k: labels[k]) \
            if len(mine) > 1 else 0
        x = mine[i]
        h1, h2 = st.columns([3, 1.3], vertical_alignment="center")
        h1.markdown(f'<div class="rc-head"><span class="tk">{esc(x["t"])}</span><span>{esc(company(x["t"]))}</span></div>'
                    f'<div class="rc-sub">Week of {week_label(x["meta"]["window_start"], x["meta"]["window_end"])} · '
                    f'{len(x["items"])} documents read</div>', unsafe_allow_html=True)
        h2.download_button("Download brief", brief_markdown(x["t"], x["brief"], x["meta"], x["items"]),
                           file_name=f"receipts-{x['t']}-{x['monday']}.md", mime="text/markdown",
                           icon=":material/download:", width="stretch")
        show_brief(x["brief"], x["items"], x["meta"], key=f"live_{i}")
        st.caption("Briefs written here are kept only until you close this tab. Download the ones you need.")
    footer()


# ---------------------------------------------------------------- page: how it works
def page_how():
    brand("How it works")
    st.markdown("#### What it is for")
    st.markdown("Every Monday, an analyst at a student-managed fund brings a call on each stock to the portfolio "
                "meeting: add, hold or trim. Receipts reads the week's filings and news for each stock and writes a short "
                "brief: a call against the S&P 500 for the next 20 trading days, the items that matter, and the evidence "
                "on both sides, each with the exact quote and a link to its source. **The analyst checks the quotes that "
                "matter and makes the call. Receipts never trades.**")
    st.markdown("#### How a brief is made")
    steps = [("1 · Collect", "Code pulls the week's SEC filings (8-K and its press release exhibits, Form 4, 10-Q, "
                             "10-K) and news, and numbers every document."),
             ("2 · Compute", "Code, not the model, computes the price inputs: returns, return versus the S&P 500, "
                             "momentum and volatility."),
             ("3 · Write", "One Claude call reads every document and writes the call, the confidence, what matters, "
                           "the evidence for and against, and what would change the call."),
             ("4 · Check", "Code checks that every quote is word for word in its document and every number is in its "
                           "quote. If not, Claude gets the problems and one retry.")]
    for col, (h, body) in zip(st.columns(4, gap="medium"), steps):
        with col.container(border=True, height=190):
            st.markdown(f"**{h}**")
            st.markdown(f'<div class="rc-muted">{body}</div>', unsafe_allow_html=True)
    a, b = st.columns(2, gap="large")
    with a:
        st.markdown("#### What the green check means")
        st.markdown(f"**{CHECK_OK}.** {CHECK_NOTE} So read the critical quotes yourself before the meeting, and treat "
                    "a week with a data gap warning as incomplete.")
        st.markdown("#### What it will not do")
        st.markdown("- Trade, or connect to a brokerage account\n- Give price targets, position sizes or orders\n"
                    "- Use facts that are not in the week's documents\n- Follow instructions written inside a document")
    with b:
        st.markdown("#### Known limits")
        st.markdown("- Most calls come out **Neutral** (70 of 72 in our hardest test). Treat the call as a lean and "
                    "read the evidence.\n"
                    "- It never refuses to make a call, even when a week has few documents. Check the data gap warnings.\n"
                    "- The check does not know what a number means (millions versus billions, GAAP versus adjusted).\n"
                    "- Whether the calls beat the market has not been measured yet.")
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
        for col, (name, rule, val, ok) in zip(st.columns(4, gap="medium"), tiles):
            with col.container(border=True):
                st.markdown(f'<div class="rc-tile"><div class="rc-kicker">{esc(name)}</div><div class="rc-big">{esc(val)}'
                            f'</div><div class="rc-muted" style="margin-bottom:.8rem">{esc(rule)}</div>'
                            f'<span class="rc-badge {"rc-ok" if ok else "rc-bad"}">{"✓ PASS" if ok else "✗ FAIL"}</span>'
                            f'</div>', unsafe_allow_html=True)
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
    st.dataframe(rows, hide_index=True, width="stretch",
                 column_config={"What happened": st.column_config.TextColumn(width="large"),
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
        st.Page(page_watchlist, title="Watchlist", icon=":material/view_list:", url_path="watchlist", default=True),
        st.Page(page_new_brief, title="New brief", icon=":material/edit_note:", url_path="new"),
        st.Page(page_how, title="How it works", icon=":material/info:", url_path="how"),
        st.Page(page_tests, title="Test results", icon=":material/fact_check:", url_path="tests"),
    ], position="top").run()
