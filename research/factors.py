"""Rank stocks the way factor investors do, and test whether the ranking helped in 2024-2026.

The professor's suggestion (Dec 1 check-in) was to look at what investors and investment firms use. Professional
equity investors rarely call one stock's direction; they rank a universe on a few well-documented characteristics
and hold more of the top and less of the bottom. This script builds four of the best-documented ones for current S&P
500 members and checks, month by month, whether the ranking sorted next month's returns against the S&P 500.

  momentum       return from 12 months to 1 month ago (Jegadeesh & Titman 1993; Asness, Moskowitz & Pedersen 2013)
  profitability  gross profit / total assets, last fiscal year (Novy-Marx 2013); operating income / assets when a
                 company reports no gross profit; banks and insurers get none
  value          earnings yield: diluted EPS, last fiscal year / price (Basu 1977; Fama & French 1992)
  low_vol        minus the stock's 60-day volatility (Ang, Hodrick, Xing & Zhang 2006; Frazzini & Pedersen 2014)

Fundamentals come from SEC XBRL "frames" (one value per company per calendar year). A year's numbers are used only
from April 1 of the next year, so the test never uses a number before it was filed. Prices are Yahoo adjusted closes.
Same caveat as backtest_signals: today's members only (survivorship bias).

  python -m research.factors collect   # writes research/data/fundamentals.json (network: SEC)
  python -m research.factors test      # writes research/data/factors_report.json
"""
import json
import math
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from receipts.collect.prices import daily_closes
from receipts.http import cache_path, get

from .backtest_signals import END, START, sp500

OUT = Path(__file__).resolve().parent / "data"
YEARS = (2022, 2023, 2024, 2025)
FLOW = {"gp": ("us-gaap", "GrossProfit", "USD"), "oi": ("us-gaap", "OperatingIncomeLoss", "USD"),
        "eps": ("us-gaap", "EarningsPerShareDiluted", "USD-per-shares")}
STOCK = {"assets": ("us-gaap", "Assets", "USD")}
FACTORS = ("momentum", "profitability", "value", "low_vol")


def _frame(tax, concept, unit, period):
    url = f"https://data.sec.gov/api/xbrl/frames/{tax}/{concept}/{unit}/{period}.json"
    try:
        data = get(url, sec=True, as_json=True)
    except Exception as e:  # a frame that does not exist yet
        print("  missing", url, e, file=sys.stderr)
        return {}
    return {int(r["cik"]): r["val"] for r in data.get("data", [])}


def collect():
    tick = get("https://www.sec.gov/files/company_tickers.json", sec=True, as_json=True, ttl=7 * 86400)
    cik_of = {v["ticker"].upper().replace(".", "-"): int(v["cik_str"]) for v in tick.values()}
    members = [t for t in sp500() if t in cik_of]
    frames = {}
    for y in YEARS:
        for key, (tax, c, u) in FLOW.items():
            frames[f"{key}{y}"] = _frame(tax, c, u, f"CY{y}")
        for key, (tax, c, u) in STOCK.items():
            frames[f"{key}{y}"] = _frame(tax, c, u, f"CY{y}Q4I")
        print(y, {k: len(v) for k, v in frames.items() if k.endswith(str(y))})
    out = {}
    for t in members:
        cik = cik_of[t]
        out[t] = {k: v.get(cik) for k, v in frames.items()}
    OUT.mkdir(exist_ok=True)
    (OUT / "fundamentals.json").write_text(json.dumps(out))
    print(len(out), "companies")


def _prices(t):
    """Adjusted closes from the cache the signals backtest filled; fetch only when missing."""
    p1 = int(datetime.fromisoformat(START).replace(tzinfo=timezone.utc).timestamp())
    p2 = int((datetime.fromisoformat(END) + timedelta(days=1)).replace(tzinfo=timezone.utc).timestamp())
    path = cache_path(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}",
                      {"period1": p1, "period2": p2, "interval": "1d", "events": "div,splits"})
    if not path.exists():
        return daily_closes(t, START, END)
    res = json.loads(path.read_text())["chart"]["result"][0]
    adj = res["indicators"].get("adjclose", [{}])[0].get("adjclose") or res["indicators"]["quote"][0]["close"]
    return [(datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d"), float(c))
            for ts, c in zip(res.get("timestamp", []), adj) if c is not None]


def _fiscal_year_known(d):
    """Latest fiscal year whose annual numbers were filed by date d (April 1 rule)."""
    y = d.year - 1 if d >= date(d.year, 4, 1) else d.year - 2
    return y


def characteristics(fund, px, i, d):
    """The four raw characteristics for one stock on trading day index i (date d). None when not available."""
    c = {k: None for k in FACTORS}
    if i >= 252:
        c["momentum"] = px[i - 21][1] / px[i - 252][1] - 1
    if i >= 61:
        r = [px[j][1] / px[j - 1][1] - 1 for j in range(i - 59, i + 1)]
        m = sum(r) / len(r)
        c["low_vol"] = -math.sqrt(sum((x - m) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(252)
    y = _fiscal_year_known(d)
    f = fund or {}
    assets = f.get(f"assets{y}")
    num = f.get(f"gp{y}") if f.get(f"gp{y}") is not None else f.get(f"oi{y}")
    if assets and num is not None and assets > 0:
        c["profitability"] = num / assets
    eps = f.get(f"eps{y}")
    if eps is not None and px[i][1] > 0:
        c["value"] = eps / px[i][1]
    return c


def percentiles(values):
    """{ticker: x} -> {ticker: 0..100 percentile rank}, ignoring None."""
    have = sorted((v, t) for t, v in values.items() if v is not None)
    n = len(have)
    return {t: (100.0 * k / (n - 1) if n > 1 else 50.0) for k, (_, t) in enumerate(have)}


def composite(pcts):
    """Average of the available factor percentiles; needs at least three of four."""
    vals = [p for p in pcts if p is not None]
    return sum(vals) / len(vals) if len(vals) >= 3 else None


def _spearman(a, b):
    n = len(a)
    ra = {k: r for r, k in enumerate(sorted(range(n), key=lambda k: a[k]))}
    rb = {k: r for r, k in enumerate(sorted(range(n), key=lambda k: b[k]))}
    d2 = sum((ra[k] - rb[k]) ** 2 for k in range(n))
    return 1 - 6 * d2 / (n * (n * n - 1))


def _t(xs):
    n = len(xs)
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return m, (m / (sd / math.sqrt(n)) if sd else 0.0)


def test():
    fund = json.loads((OUT / "fundamentals.json").read_text())
    spy = _prices("SPY")
    sdates = [p[0] for p in spy]
    # first trading day of each month, Feb 2024 to Oct 2026, 20-day outcome after it
    starts, seen = [], set()
    for k, ds in enumerate(sdates):
        ym = ds[:7]
        if ym not in seen and "2024-02" <= ym <= "2026-10" and k + 20 < len(sdates):
            seen.add(ym)
            starts.append(k)
    series = {}
    for t in fund:
        try:
            series[t] = _prices(t)
        except Exception as e:
            print("  no prices", t, e, file=sys.stderr)
    months = []
    for k in starts:
        d0, d1 = sdates[k], sdates[k + 20]
        spy_ret = spy[k + 20][1] / spy[k][1] - 1
        raw, fwd = {f: {} for f in FACTORS}, {}
        for t, px in series.items():
            idx = {p[0]: n for n, p in enumerate(px)}
            if d0 not in idx or d1 not in idx:
                continue
            i = idx[d0]
            c = characteristics(fund.get(t), px, i, date.fromisoformat(d0))
            for f in FACTORS:
                raw[f][t] = c[f]
            fwd[t] = px[idx[d1]][1] / px[i][1] - 1 - spy_ret
        pct = {f: percentiles(raw[f]) for f in FACTORS}
        comp = {t: composite([pct[f].get(t) for f in FACTORS]) for t in fwd}
        row = {"date": d0, "n": 0}
        for name, score in [("composite", comp)] + [(f, pct[f]) for f in FACTORS]:
            ts = [t for t in fwd if score.get(t) is not None]
            if len(ts) < 50:
                continue
            ts.sort(key=lambda t: score[t])
            q = len(ts) // 5
            bottom, top = ts[:q], ts[-q:]
            mean = lambda xs: sum(fwd[t] for t in xs) / len(xs)  # noqa: E731
            row[name] = {"ic": _spearman([score[t] for t in ts], [fwd[t] for t in ts]),
                         "top": mean(top), "bottom": mean(bottom), "spread": mean(top) - mean(bottom),
                         "top_beat": sum(fwd[t] > 0 for t in top) / len(top),
                         "bottom_beat": sum(fwd[t] > 0 for t in bottom) / len(bottom), "n": len(ts)}
        months.append(row)
        print(d0, {k: round(v["spread"] * 100, 2) for k, v in row.items() if isinstance(v, dict)})
    summary = {}
    for name in ("composite",) + FACTORS:
        ms = [m[name] for m in months if name in m]
        ic, ic_t = _t([m["ic"] for m in ms])
        sp, sp_t = _t([m["spread"] for m in ms])
        summary[name] = {"months": len(ms), "mean_ic": round(ic, 4), "ic_t": round(ic_t, 2),
                         "mean_spread_pct": round(sp * 100, 2), "spread_t": round(sp_t, 2),
                         "spread_positive_months": sum(m["spread"] > 0 for m in ms),
                         "top_quintile_beat_rate": round(sum(m["top_beat"] for m in ms) / len(ms), 3),
                         "bottom_quintile_beat_rate": round(sum(m["bottom_beat"] for m in ms) / len(ms), 3),
                         "avg_stocks": round(sum(m["n"] for m in ms) / len(ms))}
    (OUT / "factors_report.json").write_text(json.dumps({"summary": summary, "months": months}, indent=1))
    print(json.dumps(summary, indent=1))



def sizing():
    """Does sizing positions by volatility (risk budgeting) make a portfolio's monthly result steadier?

    Each month, for every set of 10 stocks drawn at random from the members (a watchlist the size of ours), compare
    equal weights with weights proportional to 1 / 60-day volatility. Report the spread of next-month results vs SPY.
    """
    import random
    rnd = random.Random(7)
    spy = _prices("SPY")
    sdates = [p[0] for p in spy]
    starts, seen = [], set()
    for k, ds in enumerate(sdates):
        if ds[:7] not in seen and "2024-02" <= ds[:7] <= "2026-10" and k + 20 < len(sdates):
            seen.add(ds[:7])
            starts.append(k)
    fund = json.loads((OUT / "fundamentals.json").read_text())
    series = {t: _prices(t) for t in fund}
    ew, iv, ew_max, iv_max = [], [], [], []
    for k in starts:
        d0, d1 = sdates[k], sdates[k + 20]
        spy_ret = spy[k + 20][1] / spy[k][1] - 1
        info = {}
        for t, px in series.items():
            idx = {p[0]: n for n, p in enumerate(px)}
            if d0 in idx and d1 in idx and idx[d0] >= 61:
                c = characteristics(None, px, idx[d0], date.fromisoformat(d0))
                info[t] = (-c["low_vol"], px[idx[d1]][1] / px[idx[d0]][1] - 1 - spy_ret)
        names = list(info)
        for _ in range(200):
            pick = rnd.sample(names, 10)
            vols = [info[t][0] for t in pick]
            rets = [info[t][1] for t in pick]
            w = [1 / v for v in vols]
            s = sum(w)
            w = [x / s for x in w]
            ew.append(sum(rets) / 10)
            iv.append(sum(a * b for a, b in zip(w, rets)))
            ew_max.append(max(abs(r) * 0.1 for r in rets))
            iv_max.append(max(abs(r) * a for r, a in zip(rets, w)))
    sd = lambda xs: math.sqrt(sum((x - sum(xs) / len(xs)) ** 2 for x in xs) / (len(xs) - 1))  # noqa: E731
    q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]  # noqa: E731
    res = {"portfolios": len(ew),
           "equal_weight": {"mean_pct": round(100 * sum(ew) / len(ew), 2), "sd_pct": round(100 * sd(ew), 2),
                            "worst_5pct": round(100 * q(ew, 0.05), 2),
                            "largest_single_stock_hit_median_pct": round(100 * q(ew_max, 0.5), 2)},
           "inverse_vol": {"mean_pct": round(100 * sum(iv) / len(iv), 2), "sd_pct": round(100 * sd(iv), 2),
                           "worst_5pct": round(100 * q(iv, 0.05), 2),
                           "largest_single_stock_hit_median_pct": round(100 * q(iv_max, 0.5), 2)}}
    rep = json.loads((OUT / "factors_report.json").read_text())
    rep["sizing"] = res
    (OUT / "factors_report.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(res, indent=1))


def ranks(*mondays):
    """Percentile ranks among S&P 500 members as of the last close before each Monday, for the web app.

    Writes research/data/ranks/<monday>.json: {ticker: {factor: percentile 0-100 or null, ...}}. Volatility is ranked
    so that a higher percentile means a more volatile stock (the opposite of the low_vol factor).
    """
    fund = json.loads((OUT / "fundamentals.json").read_text())
    series = {t: _prices(t) for t in fund}
    (OUT / "ranks").mkdir(exist_ok=True)
    for m in mondays:
        raw = {f: {} for f in FACTORS}
        as_of = None
        for t, px in series.items():
            i = max((n for n, p in enumerate(px) if p[0] < m), default=None)
            if i is None:
                continue
            as_of = max(as_of or "", px[i][0])
            c = characteristics(fund.get(t), px, i, date.fromisoformat(px[i][0]))
            for f in FACTORS:
                raw[f][t] = c[f]
        pct = {f: percentiles(raw[f]) for f in FACTORS}
        out = {"as_of": as_of, "fiscal_year": _fiscal_year_known(date.fromisoformat(as_of)), "n": len(series),
               "ranks": {t: {"momentum": pct["momentum"].get(t), "profitability": pct["profitability"].get(t),
                             "value": pct["value"].get(t),
                             "volatility": (100 - pct["low_vol"][t]) if t in pct["low_vol"] else None}
                         for t in series}}
        (OUT / "ranks" / f"{m}.json").write_text(json.dumps(out))
        print(m, as_of, {t: out["ranks"][t] for t in ("NVDA", "AAPL", "JPM")})


if __name__ == "__main__":
    cmd = {"collect": collect, "test": test, "sizing": sizing, "ranks": ranks}[sys.argv[1]]
    cmd(*sys.argv[2:])
