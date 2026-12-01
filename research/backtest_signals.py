"""Which signals that Receipts can see predict a stock's return vs the S&P 500 over the next 20 trading days?

Model-free backtest on current S&P 500 members (so survivorship-biased; see research/SIGNALS.md), weekly from
2024-01 to 2026-10. For each company-week (Monday to Friday, as the weekly brief sees it) it records:

  wk_ex   the stock's excess return vs SPY over the week (Friday close vs previous Friday close)
  r21_ex  excess return over the last 21 trading days
  mom     12-1 month momentum (return from t-252 to t-21)
  vol20   20-day annualized volatility
  earn    an 8-K with Item 2.02 (results) was filed in the week
  exec    an 8-K with Item 5.02 (officer or director change) was filed in the week
  fwd     excess return vs SPY over the next 20 trading days, from the next close (the outcome)

  python -m research.backtest_signals collect      # writes research/data/panel.csv (network: Wikipedia, SEC, Yahoo)
  python -m research.backtest_signals report       # prints and writes research/data/report.json
  python -m research.backtest_signals oos          # fit on 2024-01..2025-06, test on 2025-07..2026-10 (needs pandas)
"""
import csv
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from receipts.collect import edgar
from receipts.collect.prices import daily_closes
from receipts.http import get

OUT = Path(__file__).resolve().parent / "data"
START, END = "2023-01-01", "2026-11-30"
FIRST_MONDAY, LAST_MONDAY = date(2024, 1, 8), date(2026, 10, 26)


def sp500():
    page = get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", ttl=7 * 86400)
    table = page.split('id="constituents"', 1)[1].split("</table>", 1)[0]
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S)
    out = []
    for r in rows[1:]:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)
        if cells:
            t = re.sub(r"<[^>]+>", "", cells[0]).strip()
            out.append(t.replace(".", "-"))
    return out


def _idx(series, day):
    """Index of the last trading day on or before `day`."""
    lo, hi = 0, len(series) - 1
    if not series or series[0][0] > day:
        return None
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if series[mid][0] <= day:
            lo = mid
        else:
            hi = mid - 1
    return lo


def _r(series, i, back):
    return series[i][1] / series[i - back][1] - 1 if i is not None and i - back >= 0 else None


def events(ticker):
    """{date: set(items)} for 8-Ks, from EDGAR's submissions index (recent block plus older files)."""
    cik, _ = edgar.cik_for(ticker)
    sub = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json", sec=True, as_json=True, ttl=7 * 86400)
    blocks = [sub["filings"]["recent"]]
    for f in sub["filings"].get("files", []):
        if f.get("filingTo", "") >= START:
            blocks.append(get(f"https://data.sec.gov/submissions/{f['name']}", sec=True, as_json=True))
    out = {}
    for b in blocks:
        for form, d, items in zip(b["form"], b["filingDate"], b["items"]):
            if form in ("8-K", "8-K/A") and START <= d <= END:
                out.setdefault(d, set()).update(c for c in items.split(",") if c)
    return out


def collect():
    OUT.mkdir(parents=True, exist_ok=True)
    spy = daily_closes("SPY", START, END)
    tickers = sp500()
    print(len(tickers), "tickers", file=sys.stderr)
    fields = ["ticker", "monday", "wk_ex", "r21_ex", "mom", "vol20", "earn", "exec", "fwd"]
    n = 0
    with open(OUT / "panel.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for k, t in enumerate(tickers):
            try:
                px = daily_closes(t, START, END)
                ev = events(t)
            except Exception as e:  # noqa: BLE001
                print("skip", t, type(e).__name__, file=sys.stderr)
                continue
            if len(px) < 300:
                continue
            m = FIRST_MONDAY
            while m <= LAST_MONDAY:
                fri = (m - timedelta(days=3)).isoformat()
                mon_prev = (m - timedelta(days=7)).isoformat()
                i, j = _idx(px, fri), _idx(spy, fri)
                if i is None or j is None or px[i][0] != spy[j][0] or i + 21 >= len(px) or i < 260:
                    m += timedelta(weeks=1)
                    continue
                wk = [d for d in ev if mon_prev <= d <= fri]
                items = set().union(*(ev[d] for d in wk)) if wk else set()
                rets = [px[x][1] / px[x - 1][1] - 1 for x in range(i - 19, i + 1)]
                mu = sum(rets) / 20
                vol = math.sqrt(sum((r - mu) ** 2 for r in rets) / 19) * math.sqrt(252)
                fwd = (px[i + 21][1] / px[i + 1][1] - 1) - (spy[j + 21][1] / spy[j + 1][1] - 1) \
                    if j + 21 < len(spy) else None
                if fwd is None:
                    break
                w.writerow({"ticker": t, "monday": m.isoformat(),
                            "wk_ex": round(_r(px, i, 5) - _r(spy, j, 5), 5),
                            "r21_ex": round(_r(px, i, 21) - _r(spy, j, 21), 5),
                            "mom": round(px[i - 21][1] / px[i - 252][1] - 1, 5),
                            "vol20": round(vol, 4), "earn": int("2.02" in items), "exec": int("5.02" in items),
                            "fwd": round(fwd, 5)})
                n += 1
                m += timedelta(weeks=1)
            if k % 25 == 0:
                print(k, t, n, file=sys.stderr)
    print("rows", n, file=sys.stderr)


def _stats(rows, pred):
    """pred(row) -> +1, -1 or 0. Hit rate and mean signed forward excess return where pred != 0."""
    xs = [(pred(r), r["fwd"]) for r in rows]
    xs = [(p, f) for p, f in xs if p]
    if not xs:
        return {"n": 0}
    hits = sum(1 for p, f in xs if p * f > 0)
    signed = [p * f for p, f in xs]
    mu = sum(signed) / len(signed)
    sd = math.sqrt(sum((s - mu) ** 2 for s in signed) / max(len(signed) - 1, 1))
    # weeks are cross-correlated, so the naive t is too high; report it per distinct week as a rough check
    weeks = {}
    for r, (p, f) in zip([r for r in rows if pred(r)], xs):
        weeks.setdefault(r["monday"], []).append(p * f)
    wm = [sum(v) / len(v) for v in weeks.values()]
    wmu = sum(wm) / len(wm)
    wsd = math.sqrt(sum((x - wmu) ** 2 for x in wm) / max(len(wm) - 1, 1))
    return {"n": len(xs), "hit": round(hits / len(xs), 4), "mean_signed_fwd_pct": round(100 * mu, 3),
            "sd_pct": round(100 * sd, 2), "weeks": len(wm),
            "t_by_week": round(wmu / (wsd / math.sqrt(len(wm))), 2) if wsd else None}


def _sign(x, cut=0.0):
    return 1 if x > cut else -1 if x < -cut else 0


def report():
    rows = []
    with open(OUT / "panel.csv") as fh:
        for r in csv.DictReader(fh):
            rows.append({k: (r[k] if k in ("ticker", "monday") else float(r[k])) for k in r})
    earn = [r for r in rows if r["earn"]]
    quiet = [r for r in rows if not r["earn"]]
    out = {
        "rows": len(rows), "tickers": len({r["ticker"] for r in rows}),
        "share_abs_fwd_over_5pct": round(sum(abs(r["fwd"]) > .05 for r in rows) / len(rows), 3),
        "median_abs_fwd_pct": round(100 * sorted(abs(r["fwd"]) for r in rows)[len(rows) // 2], 2),
        "earnings_drift_follow_week_move": _stats(earn, lambda r: _sign(r["wk_ex"])),
        "earnings_drift_big_moves_over_5pct": _stats(earn, lambda r: _sign(r["wk_ex"], .05)),
        "earnings_drift_big_moves_over_10pct": _stats(earn, lambda r: _sign(r["wk_ex"], .10)),
        "reversal_week_no_earnings": _stats(quiet, lambda r: -_sign(r["wk_ex"])),
        "reversal_week_no_earnings_over_5pct": _stats(quiet, lambda r: -_sign(r["wk_ex"], .05)),
        "reversal_month_no_earnings_over_10pct": _stats(quiet, lambda r: -_sign(r["r21_ex"], .10)),
        "momentum_12_1": _stats(rows, lambda r: _sign(r["mom"])),
        "momentum_12_1_strong_over_30pct": _stats(rows, lambda r: _sign(r["mom"], .30)),
        "exec_change_week_bearish": _stats([r for r in rows if r["exec"]], lambda r: -1),
        "exec_change_no_earnings_bearish": _stats([r for r in rows if r["exec"] and not r["earn"]], lambda r: -1),
        "baseline_all_bearish": _stats(rows, lambda r: -1),
    }
    (OUT / "report.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def oos():
    """All signals together in one logistic model, fit on the first half and scored on the second (out of sample)."""
    import numpy as np
    import pandas as pd
    d = pd.read_csv(OUT / "panel.csv")
    d["earn_move"], d["quiet_move"] = d.wk_ex * d.earn, d.wk_ex * (1 - d.earn)
    d["mom_c"], d["y"] = d.mom.clip(-1, 2), (d.fwd > 0).astype(float)
    cols = ["earn_move", "quiet_move", "r21_ex", "mom_c", "vol20", "exec", "earn"]
    tr, te = d[d.monday < "2025-07-01"], d[d.monday >= "2025-07-01"].copy()
    mu, sd = tr[cols].mean(), tr[cols].std()

    def X(df):
        return np.c_[np.ones(len(df)), ((df[cols] - mu) / sd).values]
    w = np.zeros(len(cols) + 1)
    reg = np.diag(np.r_[0, np.ones(len(cols))])
    for _ in range(50):  # Newton steps, light L2
        p = 1 / (1 + np.exp(-X(tr) @ w))
        w -= np.linalg.solve((X(tr) * (p * (1 - p))[:, None]).T @ X(tr) + reg, X(tr).T @ (p - tr.y.values) + reg @ w)
    te["p"] = 1 / (1 + np.exp(-X(te) @ w))
    y, s = te.y.values, te.p.values
    r = np.empty(len(s))
    r[np.argsort(s)] = np.arange(len(s))
    n1 = y.sum()
    auc = (r[y == 1].sum() - n1 * (n1 - 1) / 2) / (n1 * (len(y) - n1))
    te["dec"] = te.groupby("monday").p.transform(lambda v: pd.qcut(v.rank(method="first"), 10, labels=False))
    spread = te[te.dec == 9].groupby("monday").fwd.mean() - te[te.dec == 0].groupby("monday").fwd.mean()
    sig = te.vol20 * np.sqrt(20 / 252)
    out = {"coef": dict(zip(["const"] + cols, np.round(w, 3).tolist())), "test_rows": len(te),
           "test_base_rate_outperform": round(float(y.mean()), 3), "auc": round(float(auc), 4),
           "top_decile_hit": round(float(te[te.dec == 9].y.mean()), 3),
           "top_minus_bottom_decile_pct": round(float(100 * spread.mean()), 2),
           "top_minus_bottom_t": round(float(spread.mean() / (spread.std() / np.sqrt(len(spread)))), 2),
           "corr_vol_implied_vs_abs_fwd": round(float(np.corrcoef(sig, te.fwd.abs())[0, 1]), 3),
           "share_within_1_sigma": round(float((te.fwd.abs() < sig).mean()), 3)}
    (OUT / "oos.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"collect": collect, "report": report, "oos": oos}[sys.argv[1]]()
