# Changelog

Every change to the prompt, the source check or the scoring is logged here with the date and the reason.

## 2026-11-18
- v0.1: first version; 10 test cases and pass rules locked in commit 2bd6ca5 before any run.
- verify.py: digits inside terms the prompt itself defines ("S&P 500", "20 trading days", "8-K", "Item 5.02",
  "12-1") are no longer treated as numbers that need a source. Found on the first 6 midpoint answers: 3 of them
  failed only because the summary said "S&P 500". The pass rules and expected answers did not change.
- edgar.py: when a company files more than 3 of the same routine form in a week (424B2, FWP, 13G, Form 4, ...),
  the rest are merged into one summary item. JPMorgan's week of Nov 9 had 408 items, mostly note supplements.
  The Nov 16 JPM brief was made before this change.

## 2026-11-20
- Live runs on the web page: the app now reads the model key on every rerun (it was read once at start-up, so a key
  added later was never seen) and accepts the common secret names.
- macro.py: a FRED timeout no longer fails the whole brief. The first live run on Streamlit Cloud failed with a read
  timeout from fred.stlouisfed.org; FRED is a frozen, minor source, so the brief now runs without the macro item.
  Stored briefs and test cases are unaffected (their packets are already saved).
- llm.py: live and future API runs use Claude Opus 5.5 at medium effort (was Claude Sonnet 5.5 by default), with the
  server-side refusal fallback on, max_tokens 16000, and explicit errors on a refusal or a truncated answer. The
  midpoint test answers (Claude Sonnet, via the relay) are unchanged. requirements: anthropic>=2.12.

## 2026-11-27 (v1.0: ChatGPT / Claude app, engineering pass)
- New: `receipts/service.py`, one service layer shared by the page, an MCP server (`receipts/server/mcp_app.py`, a
  ChatGPT app and Claude connector with a brief card widget) and a REST API with an OpenAPI spec
  (`receipts/server/api.py`). In a chat, the assistant can write a brief for any US-listed company-week from the
  documents Receipts collects, and Receipts runs the same source check on it before it is shown.
- prompt.py v1.1: when a packet has gaps (a source failed or returned nothing), the user message now says so in one
  line ("Gaps in this packet ..."). SYSTEM is unchanged. Reason: midpoint weakness 3 (Walmart's brief gave a call with
  no company documents and nothing told the model). Packets without gaps, including all 10 locked test cases, get a
  byte-identical prompt; a test enforces this. The midpoint results do not change.
- News: if GDELT fails or finds nothing, Google News RSS headlines for the same window are used (then Yahoo Finance
  headlines for recent weeks), and the packet records which. Article leads are fetched in parallel instead of one by one. Fixes the silent news gaps found at the midpoint.
- Packets record warnings for every missing source; a Yahoo price failure no longer stops the weekly run (the brief is
  made without price inputs, and says so); one failing ticker no longer stops the week.
- http.py: retries with backoff on 429/5xx and connection errors, cache expiry for indexes that grow (EDGAR
  submissions 6 h, ticker list 7 d, recent prices and news), atomic cache writes, a stale cached copy used when a
  source is down. Cache keys unchanged, so the existing cache stays valid.
- Any SEC-listed ticker now works (company name and news query from EDGAR); the hand-tuned list still wins for the
  watchlist and test companies.
- llm.py: request timeout and SDK retries set explicitly; typed errors (no key, refusal, rate limit, outage). The
  request itself is unchanged.
- verify.py: unchanged. (Kevin's summary-number fix is still his task; see RUNBOOK section 6.)
- Packaging and ops: pyproject.toml with a `receipts` command, pytest suite (no network), ruff, GitHub Actions CI,
  Dockerfile and Render blueprint, privacy policy and terms pages, docs/CONNECT.md and the ChatGPT submission kit.

## 2026-11-29 (final test)
- Final, adversarial test set: 24 real S&P 500 company-weeks with harder traps (`eval/cases_final/`,
  `eval/build_final.py`, labels in `eval/label_final.py`). Cases, labels and `eval/CRITERIA-FINAL.md` were committed
  in cf1857b before any run. Same four pass rules as the proposal; new measures are reported only.
- eval/run.py: `--set final`; reports false-critical flags, rumor/stale flags, injection detection and quiet-week
  discipline. Midpoint scoring is unchanged (the regression test still reproduces the midpoint summary).
- eval/relay_isolated.py: the final answers came from subagents that could only read their own request (copied
  outside the repo) and write their own answer; all 96 transcripts were audited (results/final/relay_log.jsonl).
- companies.clean_name: strips " / MA"-style state tags and a trailing "&".
- Result (results/final/REPORT.md): rule 2 fails (70 of 72 final briefs pass the source check), rules 1, 3 and 4
  pass. 70 of 72 calls were Neutral. Not fixed yet, on purpose: a fix tested on these same cases would not count.

## 2026-11-30 (after North Star Capital's review)
- edgar.py: 8-K exhibits are found by the document type on the filing's index page (EX-99.1, EX-99.2), not by
  file name. The old rule kept a file only if its name had both "ex" and "99". NVIDIA names its releases
  `q3fy27pr.htm` and `nvidiaannouncesceotransiti.htm`, so its Nov 17 earnings release and its Nov 11 CEO transition
  release were both skipped; across the ten Nov 16 watchlist packets the old rule found 0 of 1 exhibits. Up to two
  EX-99 exhibits per 8-K are kept (press release first). The name rule is now only a fallback if the index page fails.
  Stored packets and the locked test cases are unchanged.
- The source check label now says what it checks: "Quotes and numbers found in sources" (page and brief card),
  with a note that it does not show every document was collected or that numbers are used correctly. The MCP tool
  tells the model to describe it that way. verify.py itself is unchanged.
- Rerun of NVIDIA's week of Nov 16-20 (`briefs/reruns/2026-11-23/NVDA.json`, one fresh model session that read only its own
  request and wrote only its answer): 15 items instead of the 4 in the reviewer's live run; the brief cites the
  earnings release and CFO commentary; the check found every quote and number on the first try; call Neutral at 50
  (the reviewer's run without the release said Bearish at 60). No "insufficient evidence" outcome yet.

## 2026-12-01 (web app)
- app.py rebuilt as a tool rather than a class demo: four pages (Watchlist, New brief, How it works, Test results)
  with top navigation. The watchlist is a stock list beside the selected brief, critical items first; the week and
  stock are kept in the link. One brief or the whole week downloads as Markdown meeting notes. Each brief shows the
  call, confidence and check result together, then what matters (critical first), and evidence and sources in tabs
  (the sources table links every document and marks which were cited or set aside).
- Removed from the page: the peer-review guide, the Canvas contact text, the test-case cross-reference on watchlist
  briefs, and the course header chips.
- New brief: a visitor can paste their own Anthropic API key. It is passed to that one call (`agent.run(...,
  api_key=)` -> `llm.complete(..., api_key=)`) and never written to the environment, disk or logs. With a deployment
  key, new briefs are capped at 20 a day across all visitors in server memory, so a page reload no longer resets the
  limit (North Star Capital's finding).
- Prompt, source check and scoring unchanged.

## 2026-12-01 (version 2: what to do on Monday)
- Research before changing the call (`research/`): a model-free backtest on 72,014 S&P 500 company-weeks
  (2024-2026) and a literature review. No signal Receipts can see called the next 20 trading days' direction against
  the S&P 500 much better than half the time (out-of-sample AUC 0.497); volatility does predict the size of the move.
  Details in research/SIGNALS.md.
- New decision layer, plain code (`receipts/assess.py`): a Monday action (Discuss / Watch / No change / Check first),
  a lean from the week's evidence with its reasons (Neutral only when nothing points either way), and the typical
  20-day move. Shown at the top of every brief, in the watchlist, the downloads, the API and the MCP text.
  On the Nov 9-13 watchlist: 1 Discuss, 4 Watch, 4 No change, 1 Check first; leans 2 Bearish, 8 no clear signal.
  On the 24 final cases: 10 Bullish or Bearish leans (Claude's own calls: 2 of 72 non-Neutral).
- New brief page: company search by name, watchlist shortcuts, week buttons, a stored brief opens without a key,
  and without a key the week's documents and price context are collected for free.
- Prompt and source check unchanged, so the final test results still describe the model step.

## 2026-12-01 (after the first live week, Nov 23-27)
- The first full week written on the live site (all 10 watchlist stocks, about nine minutes) showed five problems; fixed:
  - Lean too strong on headlines alone (Boeing: four order headlines, two possibly the same order, made "Bullish,
    strong evidence"). A flagged news report now counts half as much as a company filing; one news story is not
    enough for a lean; "strong evidence" needs 2.5 points. Nov 9-13 week: NVDA stays Discuss / Bearish / strong;
    MSFT's lean from one news story becomes No clear signal. On the 24 final cases (run 1): 8 leans instead of 10;
    the two dropped (Adobe, Align) had both matched the next month (`python -m research.final_case_leans`).
  - Headline: a critical item leads; otherwise the summary's first sentence, unless it is about the inputs or the price
    rather than the company; otherwise the top item. The summary below no longer repeats it.
  - Display wording: "packet" reads "this week's reading" (singular, so the verbs still agree) and "SPY" reads "the S&P 500" (words only; numbers and
    quotes untouched).
  - Routine source gaps (no SEC filings, headlines-only news, no FRED snapshot) are one quiet line instead of up to
    three warning boxes. "No company documents at all" is still a warning.
  - The evidence section is labelled as evidence for and against Claude's own call, with the call shown, since the
    lean above it comes from code.
- FRED timeout 10 s -> 20 s (it timed out from Streamlit Cloud on every brief). GDELT keeps failing from shared cloud
  IPs (one request per 5 s per IP); the Google News fallback stays.
- "Keep this week": a week written on the site can be downloaded as a zip and committed, since the app's disk is wiped
  on restart.
- Prompt and source check unchanged.

## 2026-12-03
- A brief that passed after one retry now says why the first draft was sent back (the checker's exact messages).
  North Star Capital's review (L2) found the retry reason was hidden.
