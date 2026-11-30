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
