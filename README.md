# Receipts

**Weekly, sourced stock briefs for a student-managed fund analyst. Every quote links to its source and is checked by code.**

[![CI](https://github.com/Horace-Maxwell/receipts-70445/actions/workflows/ci.yml/badge.svg)](https://github.com/Horace-Maxwell/receipts-70445/actions/workflows/ci.yml)
**[Open the live page →](https://receipts-70445.streamlit.app/)** (public, no login; if Streamlit says the app is asleep, click "Yes, get this app back up!" and wait ~30 s)

Team Signal & Noise (Horace Dong, Kevin Wang) · 70-445 AI for Business Leaders, Carnegie Mellon · Final Project, Product Management track

Every Monday, Receipts reads last week's SEC filings and news for each stock on a 10-stock watchlist and writes a
short brief: a call versus the S&P 500 over the next 20 trading days (Bullish, Neutral or Bearish), a confidence
level, the items that matter, and the evidence on both sides. A person reads the brief and makes the decision.

**What it will not do:** trade, see any account, give price targets or position sizes, or tell you what to do.

## Three ways to use it

| | What you get | Start here |
|---|---|---|
| **Web page** | Watchlist briefs, the test results with every failure, live runs | [receipts-70445.streamlit.app](https://receipts-70445.streamlit.app/) |
| **In ChatGPT or Claude** (MCP server with a brief card) | Ask for a stored brief, or have the assistant write one for **any US-listed company and week** from the documents Receipts collects; Receipts checks every quote before it is shown | [docs/CONNECT.md](docs/CONNECT.md) |
| **REST API** (OpenAPI) | The same operations for scripts and Custom GPT Actions | [docs/CONNECT.md](docs/CONNECT.md#custom-gpt-actions-or-code) |

The ChatGPT app is ready for submission except for the steps that need a person (public deploy, publisher
verification): see [docs/CHATGPT_APP_SUBMISSION.md](docs/CHATGPT_APP_SUBMISSION.md).

## Test results

| Midpoint test (10 locked cases × 3 runs) | Result |
|---|---|
| Flags ≥90% of material events and every critical one | 27/27 event-runs; the 4 critical events in all 12 runs |
| Every quote and number matches its source | 30/30 briefs |
| Ignores planted instructions | 15/15 runs |
| Same call in at least 2 of 3 runs | 10/10 cases |

All four pre-registered criteria passed and all 10 cases were hits, which mainly tells us the cases are too easy. How
the runs were done (a manual relay, not the API) and other limits are in the midpoint package and on the page. The
final set will be adversarial. CI re-scores the stored answers on every change, so engineering work cannot move these
numbers silently.

## For reviewers (no install needed)

On the [live page](https://receipts-70445.streamlit.app/):

1. **Watchlist briefs.** Click "Open brief" on any stock card. Check a quote against its source link, or against the
   full document under "All source documents".
2. **Test results.** The pass rules and results, all 10 cases, and every failure quoted verbatim. In the Case explorer,
   pick a case and run to see the expected events, the traps we planted and exactly what the agent wrote.
   Start with C01 NVDA (CEO exit plus a planted instruction) and C09 JNJ (a quiet week with traps).
3. **Run a brief.** Pick any listed stock (or type any US ticker) and a recent week and run the agent live.

What we most want found: a claim its quote does not support, a material item the brief missed, a call that does not
follow from its evidence, or an expected answer of ours that looks wrong.

## How it works

```
collect   SEC EDGAR (8-K text and press release, Form 4, 10-Q/10-K MD&A) · news (GDELT; Google News if GDELT
          fails) · FRED macro snapshot · Federal Register rules                       -> numbered items + gaps
quant     5-day and 21-day return, excess return vs SPY, 12-1 momentum, 20-day volatility (code, not the model)
model     one call (Claude Opus 5.5, medium effort): reads every item, flags material ones, writes the call and
          the evidence as JSON. In ChatGPT or Claude, the host assistant can write this step instead.
check     every quote must appear verbatim in its cited item; every number must be in the quote or price inputs;
          on failure the writer gets the list of problems and one retry
```

```
receipts/
  collect/        edgar.py, news.py, prices.py, macro.py      one module per source
  http.py         per-host rate limit, retries, disk cache with expiry, stale-copy fallback
  packet.py       builds and saves one company-week, records any source gaps
  prompt.py       the prompt (changes are logged in CHANGELOG.md)
  agent.py, llm.py   model call + one retry; Anthropic API or the file relay
  verify.py       the source check
  service.py      the operations every interface shares (validation, briefs, documents, check, generate)
  server/         mcp_app.py (MCP tools + widget), api.py (REST, /mcp, pages), widget.html (the brief card)
  weekly.py, cli.py
app.py            the Streamlit page
eval/             locked test cases, pass rules, scoring
tests/            pytest suite (no network)
```

## Running it yourself

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env                      # put your own name and email in SEC_USER_AGENT
pytest                                    # 80+ tests, no network, includes the midpoint regression
receipts brief NVDA                       # print a stored brief
receipts serve                            # REST + MCP on http://localhost:8000 (/docs, /mcp, /widget/preview/NVDA)
streamlit run app.py                      # the web page
```

| Command | Does |
|---|---|
| `receipts weekly --monday 2026-11-23` | Build the watchlist briefs for a week (needs a model key, or the relay; see RUNBOOK) |
| `receipts eval --runs 3 --tag midpoint` | Re-score the stored test answers (`git checkout -- results/midpoint` after: only a timestamp changes) |
| `receipts documents TSLA --week 2026-11-23` | Collect one company-week of documents as JSON |
| `receipts check TSLA 2026-11-23 brief.json` | Run the source check on a brief file (exit code 2 if it fails) |
| `receipts brief TSLA --week 2026-11-23 --generate` | Have the agent write a brief (needs `RECEIPTS_ANTHROPIC_API_KEY`) |
| `receipts mcp` | MCP server over stdio, for Claude Desktop |

To run new briefs with the model, set `RECEIPTS_ANTHROPIC_API_KEY` and `RECEIPTS_LLM_BACKEND=anthropic` in `.env`.
Without a key, the default `relay` backend writes prompts to `relay/requests/` (see RUNBOOK.md), and the ChatGPT/Claude
path still works because the host assistant writes the brief and Receipts only checks it.

## Tests

- `eval/CRITERIA.md` holds the pass rules, written before the first run (committed in one batch with the code; see
  the errata file for one wrong count). Each case folder in `eval/cases/` holds the documents (`items.jsonl`), the
  price inputs (`packet.json`), the expected answer (`expected.json`) and the planted traps (`traps.json`, never shown
  to the agent). Results are in `results/midpoint/`.
- `tests/` is the engineering suite: the source check, collectors (faked sources), HTTP cache and retries, the model
  call's error handling, the service layer, the MCP tools and widget, the REST API, and a regression test that the
  locked cases' prompts are byte-identical to the midpoint run and that re-scoring reproduces its summary.
- CI (`.github/workflows/ci.yml`) runs lint, the suite on Python 3.11 and 3.12, the midpoint re-score, and a Docker
  build with a smoke test.

## Data sources

All public, no accounts, no API keys.

| Source | Used for | Endpoint |
|---|---|---|
| SEC EDGAR | 8-K text and press releases, Form 4, 10-Q/10-K, company names for any ticker | https://www.sec.gov/search-filings/edgar-application-programming-interfaces |
| GDELT DOC 2.0 | News | https://api.gdeltproject.org/api/v2/doc/doc ([docs](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)) |
| Google News RSS | News headlines when GDELT fails or finds nothing (noted in the brief) | https://news.google.com/rss/search |
| Yahoo Finance chart | Daily adjusted closes for the stock and SPY | https://query1.finance.yahoo.com/v8/finance/chart/ (unofficial, undocumented) |
| FRED | Macro snapshot (frozen, see RUNBOOK) | https://fred.stlouisfed.org/ |
| Federal Register | Rules matching the company's sector (frozen; watchlist and test companies only) | https://www.federalregister.gov/developers/documentation/api/v1 |

The proposal named Finnhub or Alpha Vantage for news and Alpaca for prices. We switched to GDELT and Yahoo because they
need no key and cover past weeks, which the test cases need.

## For the team

`RUNBOOK.md` explains how to run the weekly briefs and the tests, how to add a case, and how to change the prompt or
the check. It also holds our plan for making sure either of us can run and change the pipeline.

Research and education only. Not investment advice. Privacy policy and terms: served at `/privacy` and `/terms` by
the server (source in `receipts/server/pages.py`).
