"""Weekly job: build packets and briefs for the whole watchlist.

python -m receipts.weekly --monday 2026-11-16
With the relay backend, run once to write requests, then again after they are answered.
A ticker that fails (a source down, a model error) is reported and skipped; the others still run.
"""
import argparse
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import agent, llm
from .config import BRIEFS_DIR, WATCHLIST
from .packet import build, load

log = logging.getLogger("receipts.weekly")


def write_one(monday, t, backend=None, api_key=None):
    """Build (or reuse) one ticker's packet and write its brief into briefs/<monday>/. Returns the ticker.

    Any SEC-listed ticker works; the week's folder then holds it beside the watchlist stocks.
    """
    wk = BRIEFS_DIR / monday
    pdir = wk / "packets" / t
    if not (pdir / "items.jsonl").exists():
        meta, items = build(pdir, t, monday)
        log.info("%s: %d items%s", t, len(items), f" ({len(meta.get('warnings', []))} warnings)"
                 if meta.get("warnings") else "")
    meta, items = load(pdir)
    brief = agent.run(meta, items, f"weekly__{monday}__{t}", backend, api_key=api_key)
    (wk / f"{t}.json").write_text(json.dumps(brief, indent=2))
    return t


def run_week(monday, tickers=WATCHLIST, backend=None, api_key=None, workers=1, on_done=None):
    """Returns {"written": [...], "pending": [...], "failed": {ticker: error}}.

    workers > 1 runs tickers in parallel (requests to each host are still spaced by receipts.http).
    on_done(ticker, error_or_None) is called from the calling thread as each ticker finishes.
    """
    out = {"written": [], "pending": [], "failed": {}}

    def record(t, fut):
        try:
            out["written"].append(fut.result())
            err = None
        except llm.Pending as p:
            out["pending"].append(str(p))
            err = "waiting for the relay"
        except Exception as e:  # noqa: BLE001 - one bad ticker must not stop the week
            log.error("%s failed: %s: %s", t, type(e).__name__, e)
            err = out["failed"][t] = f"{type(e).__name__}: {e}"
        if on_done:
            on_done(t, err)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = {pool.submit(write_one, monday, t, backend, api_key): t for t in tickers}
        for fut in as_completed(futs):
            record(futs[fut], fut)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the watchlist briefs for one Monday.")
    ap.add_argument("--monday", required=True, help="brief date, YYYY-MM-DD (covers the previous Mon-Fri)")
    ap.add_argument("--backend", default=None, help="anthropic or relay (default: RECEIPTS_LLM_BACKEND)")
    ap.add_argument("--tickers", nargs="*", default=WATCHLIST)
    a = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    res = run_week(a.monday, [t.upper() for t in a.tickers], a.backend)
    print(f"{len(res['written'])} briefs written to briefs/{a.monday}/")
    if res["pending"]:
        print(f"{len(res['pending'])} requests waiting in relay/requests/")
    for t, err in res["failed"].items():
        print(f"FAILED {t}: {err}")
    return 1 if res["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
