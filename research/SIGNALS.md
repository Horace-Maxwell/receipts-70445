# Can the call be better than "Neutral"? (research, Dec 1, 2026)

**Question.** In the final test, 70 of 72 calls were Neutral. On the 16 test weeks old enough to score, the stocks then
moved 6 to 18% against the S&P 500. Is there a signal Receipts can see (the week's filings and news, and prices) that
predicts which way a large-cap stock moves against the S&P 500 over the next 20 trading days?

**Data.** `research/backtest_signals.py`. Current S&P 500 members (499 with enough history), every week from January
2024 to October 2026: 72,014 company-weeks. Outcome: the stock's return minus SPY's over the 20 trading days after the
Monday close. Survivorship bias: today's members only, which flatters stocks that did well. Prices are Yahoo adjusted
closes; filing items come from SEC EDGAR. No model is used, so every number here can be rerun.

## Results

One signal at a time (`report`, all 72,014 rows; "right" = the predicted sign matched the outcome):

| Signal | Company-weeks | Right | Mean signed 20-day excess |
|---|---|---|---|
| Follow the earnings-week move (8-K Item 2.02 that week) | 5,790 | 51.6% | +0.22% |
| ... only moves over 5% | 2,588 | 51.6% | +0.29% (t = 1.9) |
| Reverse a quiet week's move over 5% | 10,888 | 48.1% | −0.39% |
| 12-1 month momentum | 72,013 | 48.5% | +0.06% |
| Executive change (Item 5.02) means Bearish | 3,371 | 52.5% | −0.02% |
| Always Bearish (the typical stock trails the cap-weighted index) | 72,014 | 52.6% | −0.11% |

All signals in one model (`oos`): fit on January 2024 to June 2025, scored on July 2025 to October 2026 (34,396
company-weeks it never saw). **AUC 0.497**, a coin flip. The top decile beat the index 51.4% of the time; its higher
mean return (+2.5% versus the bottom decile, t = 1.9) comes from a few large moves in volatile stocks.

What does work is the **size** of the move. The stock's own 20-day volatility, scaled to 20 trading days, correlates
0.26 with the size of the next month's move against the index, and 63.5% of moves fell within that one-sigma range.
Half of all company-weeks (51.3%) moved more than 5% against the index.

## What this means for Receipts

1. A Bullish or Bearish label more often than today would not be better advice. Nothing we can measure gets the
   direction right much more than half the time, so a bolder call would only sound more certain.
2. The tool is good at two things we can show: finding what happened (33 of 33 critical events in the final test) and
   saying how much a stock tends to move (volatility). Version 2 of the brief leads with those: what to do at the
   meeting, which way this week's news points, and how big a month's move usually is.
3. The headline lean comes from plain rules on the week's evidence, labeled as a lean, not a tested forecast. Claude's
   own call stays visible under "How the lean was reached".

Literature: see the notes at the end of this file.

## Literature (summary of the review done for this note)

- Earnings-window drift: top minus bottom decile 0.74% a month, value-weighted, 1972-2014 (Hou, Xue & Zhang, RFS
  2020). Analyst-surprise drift is "non-existent since 2006" above the 20th size percentile (Martineau, CFR 2022).
- Short-term reversal in large caps: −0.26% a month, t = −1.31 (Hou, Xue & Zhang); about 90% of large-cap idiosyncratic
  price shocks are permanent (Collin-Dufresne & Daniel 2014).
- 12-1 momentum: 1.19% a month, 1967-2014, with crashes of −40% or worse in single months (Daniel & Moskowitz, JFE 2016).
- Insider open-market purchases (opportunistic): 82 bp a month value-weighted, 1986-2007 (Cohen, Malloy & Pomorski,
  JF 2012); sales carry no signal.
- 8-K items with negative 30-day drift: impairments −1.23%, exit costs −1.11%, accelerated obligations −1.53%, change
  in control −2.06%, bankruptcy −14.7% (Lerman & Livnat, RAST 2010). Executive changes: −0.28%.
- News sentiment from a language model predicts one to two days, mostly in small stocks, and has weakened
  (Lopez-Lira & Tang 2023/2025). No evidence at 20 days.
- Published predictors earn 58% less after publication (McLean & Pontiff, JF 2016). The best machine-learning model on
  about 900 predictors has a monthly out-of-sample R² of 0.70% for the top 1,000 stocks (Gu, Kelly & Xiu, RFS 2020),
  which corresponds to calling direction right about 52.7% of the time.

Version 2 (`receipts/assess.py`) uses the flagged items' direction, the earnings-week move, the negative 8-K items and
insider purchases for the lean, and leaves out reversal, momentum, executive changes alone and headline sentiment.
On the 16 final test cases that can already be scored, its lean was Bullish or Bearish in 6 and right in 4; we had
seen those outcomes before writing the rules, so this is not evidence of skill.

Dec 1 update: after the first live week, a flagged news report counts half as much as a company filing (Boeing's lean
was "strong" from four order headlines). On the final cases (run 1) the lean is now Bullish or Bearish in 8 of 24;
4 can be scored and 2 were right. The two leans that dropped out (Adobe, Align) both had matched the next month, so
on these few cases the change did not help; it was made for the headline problem, not for the hit rate.
`python -m research.final_case_leans` prints the table.

## Follow-up after the professor check-in: what investors and investment firms use (Dec 1, 2026)

The professor suggested asking what algorithms investors and AI at investment firms use. The review is in
`research/INVESTOR_PRACTICE.md` (sources listed there). In short: professionals rank many stocks against each other
on a few traits instead of calling one stock's direction, size positions by risk, and track each holding against its
thesis, target and stop. AI at firms is mostly a research assistant; signal-generating models stay under human review.

We tested the two parts that our data allows (`research/factors.py`, fundamentals from SEC XBRL frames, used only from
April 1 after each fiscal year; same price data and survivorship caveat as above).

**Factor ranking.** Each month from February 2024 to October 2026 (33 months, about 490 stocks), stocks were ranked
on momentum (12-1), profitability (gross profit / assets), value (earnings / price) and low volatility, and on the
average of the four. Outcome: return vs SPY over the next 20 trading days.

| Ranking | Top fifth minus bottom fifth, per month | t | Top fifth beat the S&P 500 |
|---|---|---|---|
| Composite of the four | −0.74% | −1.31 | 46.7% |
| Momentum | +1.05% | 1.06 | 48.5% |
| Profitability | −0.09% | −0.21 | 47.5% |
| Value | −0.61% | −0.74 | 49.0% |
| Low volatility | −2.50% | −2.15 | 43.5% |

None of them helped over these 33 months; low volatility hurt, as expected in a rising market led by volatile large
caps. Factor premia are measured over decades, so 33 months says little either way, but it rules out using them as a
short-term call.

**Sizing by volatility.** For 6,600 random 10-stock lists (200 per month), weights proportional to 1 / volatility
versus equal weights: the spread of monthly results against the S&P 500 was 3.62% versus 3.68%, and the largest
single-stock hit to the portfolio fell from 1.57% to 1.40% (median). Risk-based sizing limits how much one stock can
swing the fund; it does not add return.

**What changed in the app.** The brief now shows (1) where the stock ranks among the S&P 500 on the four traits,
labeled as context, and (2) a check of the analyst's own position size, target and stop: the largest size that keeps
a typical month's move within 0.5% of the fund (capped at 10%), and which rule fires (*Review for trim*, *Room to add*,
*Within your plan*). Neither is a forecast.
