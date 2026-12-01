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
from receipts.assess import ACTION_ORDER, assess  # noqa: E402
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
.rc-stats {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: .75rem; margin-bottom: .8rem;}
.rc-stats.four {grid-template-columns: repeat(4, minmax(0, 1fr));}
@media (max-width: 1100px) {.rc-stats.four {grid-template-columns: repeat(2, minmax(0, 1fr));}}
@media (max-width: 760px) {.rc-stats, .rc-stats.four {grid-template-columns: 1fr;}}
.rc-why {border-left: 3px solid #14213D; padding: .35rem .8rem; margin: 0 0 .8rem 0; color: #1B2430; font-size: .95rem;
         line-height: 1.55;}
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
.rc-section {margin: 2rem 0 .75rem 0; font-size: 1.1rem;}
.rc-gap {height: 1rem;}
.rc-muted {color: #667085; font-size: .86rem; line-height: 1.55;}
.rc-price {color: #475467; font-size: .85rem; margin: -.2rem 0 1rem 0; line-height: 1.7;}
.rc-price b {color: #1B2430;}
.rc-foot {color: #98A2B3; font-size: .78rem; margin-top: 2.5rem; border-top: 1px solid #EAECF0; padding-top: .8rem;}
.rc-tile {display: flex; flex-direction: column; min-height: 10.5rem; padding: .35rem .25rem .3rem .25rem;}
.rc-tile .rc-badge {align-self: flex-start; margin-top: auto;}
.rc-kicker {font-size: .74rem; text-transform: uppercase; letter-spacing: .07em; color: #667085; font-weight: 600;
            margin-bottom: .4rem;}
.rc-big {font-size: 1.55rem; font-weight: 700; line-height: 1.2; margin-bottom: .35rem;}
.rc-verdict {border: 1px solid #FECDCA; background: #FFFBFA; border-radius: 10px; padding: .9rem 1.1rem;
             margin: .4rem 0 1.6rem 0; line-height: 1.65;}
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
/* newer Streamlit (Cloud): each option is label[data-testid=stRadioOption] inside a div, circle in a nested div */
.st-key-stocklist [data-testid="stElementContainer"], .st-key-stocklist .stRadio,
.st-key-stocklist [role="radiogroup"] > div {width: 100% !important;}
.st-key-stocklist [data-testid="stRadioOption"] {width: 100%; margin: 0; padding: .55rem .75rem; border: 1px solid #E4E7EC;
                                                 border-radius: 9px; background: #fff; cursor: pointer; box-sizing: border-box;}
.st-key-stocklist [data-testid="stRadioOption"]:hover {border-color: #98A2B3;}
.st-key-stocklist [data-testid="stRadioOption"][data-selected="true"] {border-color: #1F3A5F; background: #F3F6FA;
                                                                       box-shadow: inset 3px 0 0 #1F3A5F;}
.st-key-stocklist [data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) {display: none;}
.st-key-stocklist [data-testid="stRadioOption"] p {font-size: .92rem; line-height: 1.45;}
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
    a = assess(brief, meta, items)
    move = f"±{a['expected_move_pct']}%" if a["expected_move_pct"] is not None else "n/a"
    L = [f"## {t} · {company(t)}: {a['action']}",
         f"Week of {week_label(meta['window_start'], meta['window_end'])} · {len(items)} documents read",
         "",
         f"**Monday action:** {a['action']}. {' '.join(a['action_why'])}  ",
         f"**Lean vs. S&P 500:** {a['lean']}" + (f" ({a['lean_strength']})" if a["lean_strength"] else "")
         + f" · typical 20-day move {move}  ",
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
        L += ["", f"**What would change the view:** {brief['would_change_call']}"]
    L += ["", f"_{a['reliability']} Claude's own call: {brief.get('call')} at {brief.get('confidence')}%._"]
    return "\n".join(L) + "\n"


def price_line(feats):
    if feats:
        st.markdown(f'<div class="rc-price">Price context (computed by code, as of {esc(feats.get("as_of", ""))}): '
                    f'5-day vs S&P 500 <b>{pct(feats.get("excess_return_5d_vs_spy_pct"))}</b> · '
                    f'21-day return <b>{pct(feats.get("return_21d_pct"))}</b> · '
                    f'12-1 momentum <b>{pct(feats.get("momentum_12_1_pct"))}</b> · '
                    f'20-day volatility <b>{feats.get("volatility_20d_annualized_pct", "n/a")}%</b></div>',
                    unsafe_allow_html=True)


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
    a = assess(brief, meta or {}, items)
    move = a["expected_move_pct"]
    st.markdown('<div class="rc-stats four">'
                + stat("Monday action", action_badge(a["action"]), "how much meeting time it needs")
                + stat("Lean vs. S&P 500", lean_badge(a["lean"]),
                       (a["lean_strength"] + " this week" if a["lean_strength"] else "no directional evidence this week"))
                + stat("Typical 20-day move", f"±{move}%" if move is not None else "n/a",
                       "vs. the S&P 500, in about 2 of 3 months")
                + stat("Source check", check_v, check_n)
                + "</div>", unsafe_allow_html=True)
    st.markdown('<div class="rc-why"><b>Why ' + esc(a["action"].lower()) + ":</b> " + " ".join(esc(w) for w in a["action_why"])
                + "</div>", unsafe_allow_html=True)
    price_line(feats)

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
    with st.expander(f"How the lean was reached · {a['lean']}", icon=":material/balance:"):
        if a["lean_reasons"]:
            for rsn in a["lean_reasons"]:
                arrow = '<span style="color:#1A7F37">▲</span>' if rsn["sign"] > 0 else '<span style="color:#B42318">▼</span>'
                st.markdown(f'{arrow} {esc(rsn["text"])} {src_line(by_id.get(rsn["item_id"]), rsn["item_id"])}',
                            unsafe_allow_html=True)
        else:
            st.markdown("No item this week points either way.")
        st.caption(f"{a['reliability']} Claude's own call in the brief: {brief.get('call')} at "
                   f"{brief.get('confidence')}% confidence.")
    if brief.get("would_change_call"):
        st.info(f"**What would change the view:** {brief['would_change_call']}", icon=":material/swap_horiz:")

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
    packets = {t: load(wk / "packets" / t) for t in briefs}
    views = {t: assess(briefs[t], *packets[t]) for t in briefs}
    order = sorted(briefs, key=lambda t: (ACTION_ORDER[views[t]["action"]] if views[t]["action"] != "Check first" else 1.5,
                                          -abs(views[t]["lean_points"]), -n_critical(briefs[t]), t))
    sheet = f"# Receipts · {week_name(wk)}\n\n{DISCLAIMER}\n\n" + "\n".join(
        brief_markdown(t, briefs[t], *packets[t], notes.get(t)) for t in order)
    top_r.download_button("Download meeting notes (.md)", sheet, file_name=f"receipts-{wk.name}.md",
                          mime="text/markdown", icon=":material/download:", width="stretch")

    acts = [v["action"] for v in views.values()]
    leans = [v["lean"] for v in views.values()]
    st.markdown(f'<div class="rc-muted" style="margin:.2rem 0 1rem 0">{len(briefs)} stocks · '
                f'<b style="color:#B42318">{acts.count("Discuss")} to discuss</b> · {acts.count("Watch")} to watch · '
                f'{acts.count("No change")} no change · {acts.count("Check first")} to check first · '
                f'leans: {leans.count("Bearish")} Bearish, {leans.count("Bullish")} Bullish, '
                f'{leans.count("No clear signal")} no clear signal</div>', unsafe_allow_html=True)

    def label(t):
        v = views[t]
        acol = {"Discuss": "red", "Check first": "orange", "Watch": "blue"}.get(v["action"], "gray")
        lean = {"Bullish": " :green[▲ Bullish]", "Bearish": " :red[▼ Bearish]"}.get(v["lean"], "")
        return f"**{t}** :{acol}-badge[{v['action']}]{lean}"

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


def recent_mondays(n=4):
    """The Mondays after the last n complete Monday-to-Friday weeks (a brief is dated the Monday after its week)."""
    today = date.fromisoformat(os.environ["RECEIPTS_TODAY"]) if os.environ.get("RECEIPTS_TODAY") else date.today()
    this_monday = today - timedelta(days=today.weekday())
    return [this_monday - timedelta(weeks=k) for k in range(n)]


def _pick_watch():
    if st.session_state.get("nb_pill"):
        st.session_state["nb_ticker"] = st.session_state["nb_pill"]


def key_box():
    """The visitor's own Anthropic key, kept in this browser session only."""
    if SERVER_KEY:
        return None
    have = bool(st.session_state.get("user_key"))
    with st.popover("API key added" if have else "Add your API key", icon=":material/key:",
                    width="stretch"):
        st.markdown("Receipts uses Claude to write the brief. Paste your Anthropic API key "
                    "([get one](https://console.anthropic.com/settings/keys)). It is kept only in this browser session, "
                    "used for your briefs, and never saved or logged.")
        k = st.text_input("Anthropic API key", type="password", placeholder="sk-ant-...", key="nb_key_input")
        c1, c2 = st.columns(2)
        if c1.button("Use this key", type="primary", width="stretch", disabled=not k.strip()):
            st.session_state["user_key"] = k.strip()
            st.rerun()
        if have and c2.button("Forget key", width="stretch"):
            st.session_state.pop("user_key", None)
            st.rerun()
    return st.session_state.get("user_key")


def page_new_brief():
    head_l, head_r = st.columns([3, 1.1], vertical_alignment="bottom")
    with head_l:
        brand("A brief for any SEC-listed company and week")
    with head_r:
        user_key = key_box()
    has_key = bool(SERVER_KEY or user_key)

    opts = company_options()
    with st.container(border=True):
        st.pills("Watchlist", WATCHLIST, selection_mode="single", key="nb_pill", on_change=_pick_watch)
        c1, c2 = st.columns([1.4, 1], gap="medium")
        ticker = c1.selectbox("Company", list(opts), index=None, key="nb_ticker", placeholder="Search by name or ticker",
                              format_func=lambda t: f"{t} · {opts.get(t, '')}", accept_new_options=True)
        mondays = recent_mondays()
        labels = {m: week_label(*week_window(m.isoformat())) for m in mondays}
        EARLIER = "Earlier…"
        with c2:
            wk = st.segmented_control("Week", list(mondays) + [EARLIER], default=mondays[0], key="nb_week",
                                      format_func=lambda m: m if m == EARLIER else labels[m].rsplit(",", 1)[0])
            if wk == EARLIER:
                day = st.date_input("Any day in that week", value=mondays[0] - timedelta(weeks=4),
                                    max_value=mondays[0] - timedelta(days=3), min_value=date(2020, 1, 1))
                wk = day - timedelta(days=day.weekday()) + timedelta(weeks=1)
            monday = wk or mondays[0]
        stored = bool(ticker) and service._stored_brief(str(ticker).upper(), monday.isoformat()) is not None
        go = st.button("Open brief" if stored else "Write brief" if has_key else "Get the week's documents",
                       type="primary", disabled=not ticker,
                       icon=":material/article:" if stored else ":material/edit_note:" if has_key else ":material/folder_open:")
        st.caption((f"Covers {labels.get(monday) or week_label(*week_window(monday.isoformat()))}. " if ticker else "")
                   + ("This brief is already on the watchlist." if stored else"Claude reads the week's SEC filings and news, writes the brief, and code checks every quote and "
                      "number. About one to two minutes." if has_key else
                      "Without an API key you get the week's documents and price context for free. Add a key (top "
                      "right) to have Claude write the brief."))
    if SERVER_KEY:
        st.caption(f"This deployment pays for model calls: {DAILY_SERVER_RUNS} new briefs a day across all visitors.")

    if go and ticker:
        run_new(str(ticker).strip().upper(), monday, user_key, has_key)

    mine = st.session_state.get("my_briefs", [])
    if mine:
        st.markdown('<h4 class="rc-section">Your results this session</h4>', unsafe_allow_html=True)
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
    h1.markdown(f'<div class="rc-head"><span class="tk">{esc(x["t"])}</span><span>{esc(company(x["t"]))}</span></div>'
                f'<div class="rc-sub">Week of {week_label(meta["window_start"], meta["window_end"])} · '
                f'{len(items)} documents{" · from the watchlist" if x.get("stored") else ""}</div>',
                unsafe_allow_html=True)
    if brief:
        h2.download_button("Download brief", brief_markdown(x["t"], brief, meta, items),
                           file_name=f"receipts-{x['t']}-{x['monday']}.md", mime="text/markdown",
                           icon=":material/download:", width="stretch", key=f"dl_new_{i}")
        show_brief(brief, items, meta, key=f"new_{i}")
    else:
        price_line(meta.get("features") or {})
        for g in gaps_for(meta, items):
            st.warning(g, icon=":material/report:")
        st.info(f"These are the {len(items)} documents Claude would read. Add your API key (top right) and press "
                "Write brief to get the brief.", icon=":material/key:")
        sources_table(items, None, key=f"new_{i}")


# ---------------------------------------------------------------- page: how it works
def page_how():
    brand("How it works")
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
        "flagged items (critical ones count double), the move in an earnings week, 8-K filings that have been followed by "
        "weak returns (impairments, restructuring, bankruptcy), and insider purchases. *No clear signal* when nothing "
        "points either way.\n"
        "- **Typical 20-day move.** How far a stock this volatile usually ends from the S&P 500 in a month (one standard "
        "deviation from its last 20 days). In our backtest, 63% of months ended inside that range.")
    st.markdown("#### How reliable is the lean?")
    st.markdown(f"Not very, and we say so on every brief. We tested every signal Receipts can see on 72,014 S&P 500 "
                f"company-weeks from 2024 to 2026: none called the next month's direction against the index much better "
                f"than half the time, and a model combining them scored no better than a coin flip on data it had not "
                f"seen. Published research agrees: the best models get about 52 to 54% right at this horizon for large "
                f"companies. What the tool does reliably is find what happened (33 of 33 critical events in our hardest "
                f"test) and size the risk. Details and code: [research/SIGNALS.md]({REPO}/blob/main/research/SIGNALS.md).")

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
        st.Page(page_watchlist, title="Watchlist", icon=":material/view_list:", url_path="watchlist", default=True),
        st.Page(page_new_brief, title="New brief", icon=":material/edit_note:", url_path="new"),
        st.Page(page_how, title="How it works", icon=":material/info:", url_path="how"),
        st.Page(page_tests, title="Test results", icon=":material/fact_check:", url_path="tests"),
    ], position="top").run()
