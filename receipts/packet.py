"""Build a packet: every item for one company-week, plus quant inputs."""
import json
import logging
from datetime import date, timedelta

from .collect import edgar, macro, news, prices

log = logging.getLogger("receipts.packet")


def week_window(monday):
    """Brief date (a Monday) -> the previous Monday..Friday window."""
    m = date.fromisoformat(monday)
    start = m - timedelta(days=7)
    return start.isoformat(), (start + timedelta(days=4)).isoformat()


def collect(ticker, start, end, live_news=False):
    """Items for one company-week (the v0.1 interface; see collect_report for the warnings)."""
    if live_news:
        items = edgar.filings(ticker, start, end) + news.yahoo_latest(ticker)
        fred = macro.fred_snapshot(end)
        return items + ([fred] if fred else []) + macro.federal_register(ticker, start, end)
    return collect_report(ticker, start, end)[0]


def collect_report(ticker, start, end, news_attempts=5):
    """(items, warnings) for one company-week.

    Same items, in the same order, as v0.1 collect(). The difference: a source that fails or comes back empty is
    written down in `warnings`, so the brief and the reader know the packet has a gap (midpoint weakness 3:
    four of ten watchlist stocks silently had no news). If GDELT fails or finds nothing, Google News headlines
    for the window are used instead (then Yahoo Finance headlines for recent weeks), and that is noted too.
    SEC EDGAR is the core source: if it fails, this raises.
    """
    warnings = []
    items = list(edgar.filings(ticker, start, end))
    if not items:
        warnings.append("SEC EDGAR: no filings by this company in the window.")
    try:
        got = news.gdelt(ticker, start, end, attempts=news_attempts, strict=True)
        gap = None if got else "GDELT found no articles for this company in the window"
    except news.NewsUnavailable as e:
        got, gap = [], str(e)
    if gap:  # fallbacks, in order: Google News search (any past week), Yahoo Finance headlines (recent weeks only)
        used = None
        try:
            got, used = news.google_news(ticker, start, end), "Google News headlines"
        except Exception as ge:  # noqa: BLE001 - any failure here just means no fallback
            log.info("Google News fallback failed for %s: %s", ticker, ge)
        if not got and date.fromisoformat(end) >= date.today() - timedelta(days=10):
            try:
                got, used = news.yahoo_latest(ticker, start=start, end=end), "Yahoo Finance headlines"
            except Exception as ye:  # noqa: BLE001
                log.info("Yahoo RSS fallback failed for %s: %s", ticker, ye)
        warnings.append(f"News: {gap}; " + (f"used {len(got)} {used} dated in the window instead (headlines only)."
                                            if got else "no news was collected for this week."))
    items += got
    fred = macro.fred_snapshot(end)
    if fred:
        items.append(fred)
    else:
        warnings.append("FRED: macro snapshot unavailable (FRED did not answer); brief made without it.")
    items += macro.federal_register(ticker, start, end)
    return items, warnings


def features_safe(ticker, end):
    """Price inputs, or ({}, warning) if Yahoo Finance fails. The brief can still be written without them."""
    try:
        feats = prices.features(ticker, end)
        return feats, ([] if feats else ["Prices: fewer than 30 trading days of history; no price inputs."])
    except Exception as e:  # noqa: BLE001
        log.warning("price inputs failed for %s: %s", ticker, e)
        return {}, [f"Prices: Yahoo Finance did not answer ({type(e).__name__}); brief made without price inputs."]


def number(items, prefix):
    for i, it in enumerate(items, 1):
        it["id"] = f"{prefix}-{i:02d}"
    return items


def save(path, ticker, start, end, items, feats, warnings=None):
    path.mkdir(parents=True, exist_ok=True)
    with open(path / "items.jsonl", "w") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")
    meta = {"ticker": ticker, "window_start": start, "window_end": end, "features": feats}
    if warnings:
        meta["warnings"] = warnings
    (path / "packet.json").write_text(json.dumps(meta, indent=2))


def build(path, ticker, monday, news_attempts=5):
    """Collect, number and save the packet for `ticker` and the brief date `monday`. Returns (meta, items)."""
    start, end = week_window(monday)
    items, warnings = collect_report(ticker, start, end, news_attempts=news_attempts)
    items = number(items, ticker)
    feats, w2 = features_safe(ticker, end)
    save(path, ticker, start, end, items, feats, warnings + w2)
    return load(path)


def load(path):
    with open(path / "items.jsonl") as f:
        items = [json.loads(line) for line in f if line.strip()]
    meta = json.loads((path / "packet.json").read_text())
    return meta, items
