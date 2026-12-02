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
  - the direction of each material item the brief flagged (critical counts double; a news report counts half as much
    as a company filing, since it is secondhand and several outlets often cover one event)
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

    by_id = {it.get("id"): it for it in items}
    reasons, points = [], 0
    for f in flags:
        d = (f.get("direction") or "").lower()
        news = by_id.get(f.get("item_id"), {}).get("source", "").startswith("News")
        w = (2 if f.get("critical") else 1) / (2 if news else 1)
        sign = 1 if d.startswith("pos") else -1 if d.startswith("neg") else 0
        if sign:
            points += sign * w
            reasons.append({"sign": sign, "item_id": f.get("item_id"),
                            "text": ("Critical: " if f.get("critical") else "") + (f.get("why") or "")
                                    + (" (A news report: counts half as much as a filing.)" if news else "")})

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
    strength = "" if lean == "No clear signal" else ("strong evidence" if abs(points) >= 2.5 else "some evidence")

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

    points = round(points, 1)
    return {"action": action, "action_why": why, "lean": lean, "lean_strength": strength, "lean_points": points,
            "lean_reasons": sorted(reasons, key=lambda r: -abs(r["sign"])), "expected_move_pct": move,
            "reliability": RELIABILITY}


ACTION_ORDER = {"Check first": 0, "Discuss": 1, "Watch": 2, "No change": 3}


# ---------------------------------------------------------------- position check (Dec 1, after the professor check-in)
# How student funds manage a holding (research note, Working Files): a pitched thesis with a target price and a
# stop-loss, a vote, and position limits (NYU Michael Price fund; Mount Royal caps a single stock at 10% of the fund).
# Professionals size by risk rather than by conviction about direction (volatility targeting, Harvey et al. 2018;
# it controls risk and does not add return, Cederburg et al. 2020). So the check compares the analyst's own plan with
# the data and names the rule that fires. It never predicts direction.
POSITION_CAP_PCT = 10.0     # largest single position, % of the fund
RISK_BUDGET_PCT = 0.5       # how much a typical month's move in one position may swing the fund vs the S&P 500


def position_check(weight_pct=None, target=None, stop=None, last_close=None, move_pct=None, action=None,
                   cap_pct=POSITION_CAP_PCT, budget_pct=RISK_BUDGET_PCT):
    """Rules against the analyst's plan. Returns the suggested largest weight, the fund swing, a verdict and reasons.

    weight_pct  the position today, % of the fund (None: not held or not given)
    target/stop the thesis price target and stop-loss from the pitch (None: not set)
    move_pct    typical 20-day move vs the S&P 500 (assess()["expected_move_pct"])
    """
    size_limit = None
    if isinstance(move_pct, (int, float)) and move_pct > 0:
        size_limit = round(min(cap_pct, 100 * budget_pct / move_pct), 1)
    swing = round(weight_pct * move_pct / 100, 2) if weight_pct is not None and move_pct else None
    trim, notes = [], []
    if last_close is not None and stop and last_close <= stop:
        trim.append(f"The price ({last_close:,.2f}) is at or below your stop ({stop:,.2f}).")
    if last_close is not None and target and last_close >= target:
        trim.append(f"The price ({last_close:,.2f}) has reached your target ({target:,.2f}): has the thesis played out?")
    if weight_pct is not None and weight_pct > cap_pct:
        trim.append(f"The position ({weight_pct:g}%) is over the fund's {cap_pct:g}% single-stock limit.")
    elif weight_pct is not None and size_limit is not None and weight_pct > size_limit:
        trim.append(f"At {weight_pct:g}% of the fund, a typical month moves the fund ±{swing:g}% against the S&P 500, "
                    f"more than the {budget_pct:g}% risk budget. A position of {size_limit:g}% or less fits it.")
    if trim:
        verdict = "Review for trim"
    elif weight_pct is not None and size_limit is not None and weight_pct < size_limit / 2 and action != "Check first" \
            and (last_close is None or not target or last_close < target):
        verdict = "Room to add"
        notes.append(f"The position is under half the size its risk allows ({size_limit:g}%), and no rule fired.")
    elif weight_pct is None and target is None and stop is None:
        verdict = None
    else:
        verdict = "Within your plan"
        notes.append("No rule fired: the price is between the stop and the target, and the size fits the risk budget.")
    if action == "Discuss" and verdict:
        notes.append("This week has something to discuss: re-read the thesis against it before voting.")
    return {"size_limit_pct": size_limit, "fund_swing_pct": swing, "verdict": verdict, "reasons": trim + notes,
            "cap_pct": cap_pct, "budget_pct": budget_pct}
