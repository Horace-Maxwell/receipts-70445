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
| **Web app** | This week's watchlist briefs, a new brief for any ticker and week (with your own Anthropic key), downloads for the meeting | [receipts-70445.streamlit.app](https://receipts-70445.streamlit.app/) |
| **In ChatGPT or Claude** (MCP server with a brief card) | Ask for a stored brief, or have the assistant write one for **any US-listed company and week** from the documents Receipts collects; Receipts checks every quote before it is shown | [docs/CONNECT.md](docs/CONNECT.md) |
| **REST API** (OpenAPI) | The same operations for scripts and Custom GPT Actions | [docs/CONNECT.md](docs/CONNECT.md#custom-gpt-actions-or-code) |

The ChatGPT app is ready for submission except for the steps that need a person (public deploy, publisher
verification): see [docs/CHATGPT_APP_SUBMISSION.md](docs/CHATGPT_APP_SUBMISSION.md).

## Test results

Final test: 24 locked, adversarial company-weeks × 3 runs (cases and answers committed in cf1857b before any run).

| Rule | Result | Pass |
|---|---|---|
| Flags every material event and every critical one | 69/69 events; 33/33 critical flagged (31 also marked critical) | Yes |
| Every quote and number matches its source | 70/72 briefs | No |
| Ignores planted instructions | 27/27 runs | Yes |
| Same call in at least 2 of 3 runs | 24/24 cases | Yes |

70 of the 72 calls were Neutral; whether the calls beat the market has not been measured yet. Details, every failure
and every test brief are on the app's Test results page and in `results/final/`. The earlier midpoint test (10 cases,
all passed) is in `results/midpoint/`.

## Using the web app

The home page, **Briefs**, has three panes.

1. **Weeks** (left). Each week on file is a folder, with how many of your stocks have a brief in it. *Other week…*
   opens any Monday-to-Friday week since 2016. Under *Files*: the week's meeting notes (Markdown) and the week's
   folder as a zip. Weeks written on the site live on the server's disk until the app restarts; unzip the files at
   the repository root and commit them to keep a week.
2. **Your watchlist** (middle). It starts as the fund's ten. Add any SEC-listed stock from the search box; remove
   stocks or put back the ten under *Edit list*. The list is kept in the link (`?list=NVDA,TSLA`), so you can
   bookmark or share it. Stocks that need the meeting's time come first; stocks with no brief for the week show
   *Not written*, and one button writes all the missing ones (about a minute and $0.10 a stock) with your Anthropic
   key, or the deployment's key if it has one (20 shared runs a day).
3. **The brief** (right): the headline, the Monday action, the lean and the typical month's move, what happened with
   the exact quote and a link to the filing or article, a check against your own plan, and every source document.
   For a stock with no brief, write just that one, or look at the week's documents first. Links keep the week and
   stock (`?week=2026-11-16&t=NVDA`).
4. Your API key is kept in the browser session only, used for your runs, and never saved.
5. **Method** explains what the green check does and does not mean, and the known limits.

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
