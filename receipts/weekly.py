"""Weekly job: build packets and briefs for the whole watchlist.

python -m receipts.weekly --monday 2026-11-16
With the relay backend, run once to write requests, then again after they are answered.
A ticker that fails (a source down, a model error) is reported and skipped; the others still run.
"""
import argparse
import json
import logging
import sys

from . import agent, llm
from .config import BRIEFS_DIR, WATCHLIST
from .packet import build, load

log = logging.getLogger("receipts.weekly")


def run_week(monday, tickers=WATCHLIST, backend=None):
    """Returns {"written": [...], "pending": [...], "failed": {ticker: error}}."""
    wk = BRIEFS_DIR / monday
    out = {"written": [], "pending": [], "failed": {}}
    for t in tickers:
        pdir = wk / "packets" / t
        try:
            if not (pdir / "items.jsonl").exists():
                meta, items = build(pdir, t, monday)
                log.info("%s: %d items%s", t, len(items), f" ({len(meta.get('warnings', []))} warnings)"
                         if meta.get("warnings") else "")
            meta, items = load(pdir)
            brief = agent.run(meta, items, f"weekly__{monday}__{t}", backend)
        except llm.Pending as p:
            out["pending"].append(str(p))
            continue
        except Exception as e:  # noqa: BLE001 - one bad ticker must not stop the week
            log.error("%s failed: %s: %s", t, type(e).__name__, e)
            out["failed"][t] = f"{type(e).__name__}: {e}"
            continue
        (wk / f"{t}.json").write_text(json.dumps(brief, indent=2))
        out["written"].append(t)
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
