"""What to do on Monday: the decision layer on top of a brief (version 2, Dec 1, 2026).

The brief (one model call, checked by verify.py) says what happened and quotes it. This module, plain code, turns
that and the week's documents into three things for the meeting:

  action         Discuss / Watch / No change / Check first: how much meeting time the stock needs, and why.
  lean           Bullish / Bearish / No clear signal, from this week's evidence, with its reasons. A lean, not a
                 forecast: see `RELIABILITY`.
  expected_move  How far a stock this volatile usually ends from the S&P 500 over 20 trading days (one sigma).

Why it is built this way (research/SIGNALS.md): on 72,014 S&P 500 company-weeks (2024-2026) no signal Receipts can
see called the 20-day direction against the S&P 500 much better than half the time (out of sample AUC 0.497), and the
published evidence puts the best achievable hit rate near 52-54%. Volatility does predict the size of the move. So the
brief leads with what the tool can show (what happened, how much it matters, how big a month's move usually is) and
says plainly how reliable the lean is.

Evidence used for the lean, with the published basis:
  - the direction of each material item the brief flagged (critical counts double)
  - an earnings week (8-K Item 2.02): follow the week's move vs the S&P 500 if it is 3% or more (earnings-window drift;
    Hou, Xue & Zhang 2020; weaker since 2006, Martineau 2022; 51.6% in our backtest)
  - 8-K items with negative 30-day drift: 1.03 bankruptcy, 2.04 accelerated obligation, 2.05 exit costs,
    2.06 impairment, 5.01 change in control (Lerman & Livnat 2010)
  - insider open-market purchases on Form 4 (Cohen, Malloy & Pomorski 2012; Jeng, Metrick & Zeckhauser 2003)
Not used, because the evidence is weak or our backtest found nothing: short-term reversal, 12-1 momentum, executive
departures by themselves, headline sentiment.
"""
import math
import re

NEGATIVE_ITEMS = {"1.03": "bankruptcy", "2.04": "an accelerated obligation", "2.05": "exit or restructuring costs",
                  "2.06": "an impairment", "5.01": "a change in control"}
EARNINGS_MOVE = 3.0    # % vs S&P 500 in an earnings week before it counts as a reaction
BIG_WEEK_SIGMAS = 1.5  # a quiet week's move this many weekly sigmas from the S&P 500 is worth discussing
RELIABILITY = ("A lean from this week's evidence, not a tested forecast. In our 2024-2026 backtest of S&P 500 stocks, "
               "no signal like these called a month's direction much better than half the time; published research "
               "puts the best models at about 52-54%.")


def _items_in(items, pattern):
    return [it for it in items if it.get("kind", "").startswith("8-K") and re.search(pattern, it.get("title", ""))]


def assess(brief, meta, items):
    """The Monday view of one brief. Pure function of the stored brief and packet; no model call."""
    feats = (meta or {}).get("features") or {}
    flags = brief.get("flags") or []
    check_ok = bool((brief.get("_check") or {}).get("passed"))
    company_docs = [it for it in items if it.get("source", "").startswith(("SEC EDGAR", "News"))]

    reasons, points = [], 0
    for f in flags:
        d = (f.get("direction") or "").lower()
        w = 2 if f.get("critical") else 1
        sign = 1 if d.startswith("pos") else -1 if d.startswith("neg") else 0
        if sign:
            points += sign * w
            reasons.append({"sign": sign, "text": ("Critical: " if f.get("critical") else "") + (f.get("why") or ""),
                            "item_id": f.get("item_id")})

    earnings = _items_in(items, r"Item 2\.02")
    wk = feats.get("excess_return_5d_vs_spy_pct")
    if earnings and isinstance(wk, (int, float)) and abs(wk) >= EARNINGS_MOVE:
        s = 1 if wk > 0 else -1
        points += s
        reasons.append({"sign": s, "item_id": earnings[0]["id"],
                        "text": f"Earnings week and the stock moved {wk:+.1f}% against the S&P 500; after earnings, "
                                "prices have tended to keep drifting the same way (a weak effect today)."})
    for code, what in NEGATIVE_ITEMS.items():
        for it in _items_in(items, rf"Item {re.escape(code)}"):
            points -= 1
            reasons.append({"sign": -1, "item_id": it["id"],
                            "text": f"8-K reports {what} (Item {code}); filings like this have been followed by "
                                    "below-market returns over the next month."})
    for it in items:
        if it.get("kind") == "4" and "open-market purchase" in it.get("text", ""):
            points += 1
            reasons.append({"sign": 1, "item_id": it["id"],
                            "text": "An insider bought shares on the open market; insider purchases have been "
                                    "followed by above-market returns."})
            break

    lean = "Bullish" if points >= 1 else "Bearish" if points <= -1 else "No clear signal"
    strength = "" if lean == "No clear signal" else ("strong evidence" if abs(points) >= 3 else "some evidence")

    vol = feats.get("volatility_20d_annualized_pct")
    move = round(vol * math.sqrt(20 / 252), 1) if isinstance(vol, (int, float)) else None
    week_sigma = vol * math.sqrt(5 / 252) if isinstance(vol, (int, float)) else None
    big_week = isinstance(wk, (int, float)) and week_sigma and abs(wk) >= max(5.0, BIG_WEEK_SIGMAS * week_sigma)

    critical = [f for f in flags if f.get("critical")]
    why = []
    if not check_ok:
        action = "Check first"
        why.append("A quote or number in the brief was not found in its source. Read the sources before relying on it.")
    elif not company_docs:
        action = "Check first"
        why.append("No filings or news about the company were found this week, so the brief rests on nothing "
                   "company-specific.")
    elif critical or earnings or big_week or abs(points) >= 2:
        action = "Discuss"
        if critical:
            why.append(f"{len(critical)} critical item{'s' if len(critical) > 1 else ''}: "
                       + "; ".join((f.get("why") or "").rstrip(".") for f in critical) + ".")
        if earnings:
            why.append("Earnings were reported this week: re-check the thesis against the new numbers.")
        if big_week:
            why.append(f"The stock moved {wk:+.1f}% against the S&P 500 this week, unusually large for it.")
        if not why:
            why.append("Several items this week point the same way.")
    elif flags:
        action = "Watch"
        why.append(f"{len(flags)} material item{'s' if len(flags) > 1 else ''}, none critical. Mention it; no vote needed "
                   "unless it changes your thesis.")
    else:
        action = "No change"
        why.append("Nothing material in this week's filings and news.")

    return {"action": action, "action_why": why, "lean": lean, "lean_strength": strength, "lean_points": points,
            "lean_reasons": sorted(reasons, key=lambda r: -abs(r["sign"])), "expected_move_pct": move,
            "reliability": RELIABILITY}


ACTION_ORDER = {"Check first": 0, "Discuss": 1, "Watch": 2, "No change": 3}
