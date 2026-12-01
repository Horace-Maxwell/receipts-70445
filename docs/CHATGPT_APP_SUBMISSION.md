# ChatGPT app submission kit

Everything the OpenAI submission form asks for, prepared from the code as it is. Items marked **(you)** need a
person: they involve an account, an identity check or a publishing decision.

## Status

| Requirement | State |
|---|---|
| MCP server with tools, annotations, descriptions | Done (`receipts/server/mcp_app.py`) |
| UI component, MCP Apps standard + ChatGPT alias | Done: `ui://receipts/brief-v1.html`, `text/html;profile=mcp-app`, `_meta.ui.resourceUri` and `openai/outputTemplate` |
| Every tool returns meaningful text as well as structured data | Done |
| CSP declares the exact domains the component fetches | Done: none. The card makes no network requests; source links open through the host (`openExternal` / `ui/open-link`) |
| Privacy policy and terms pages | Done: `/privacy`, `/terms` on the server |
| Tests (unit, MCP, REST, regression on the locked results) and CI | Done: `pytest`, `.github/workflows/ci.yml` |
| Public HTTPS deployment | **(you)** Deploy with `render.yaml` (or any container host), then set `RECEIPTS_PUBLIC_URL` |
| Verified publisher identity in the OpenAI Platform | **(you)** Organization verification, individual or business |
| Final logo upload, screenshots | **(you)** `docs/assets/logo.svg` and `logo-512.png` are ready to use; take screenshots once deployed |
| Test on ChatGPT web and mobile | **(you)** after deploy; the prompts are below |

## Listing

- **Name:** Receipts
- **Tagline (short):** Sourced weekly stock briefs, with every quote checked against its filing.
- **Description:** Receipts reads a week of SEC filings and news for a US stock and gives a brief: a view versus the
  S&P 500 over the next 20 trading days (Bullish, Neutral or Bearish) with a confidence level, the material items,
  and evidence on both sides. Every quote links to its source document and is checked by code, word for word,
  before you see it. Ask for any US-listed company and week; ChatGPT writes the brief from the documents Receipts
  collects, and Receipts checks it. Built for analysts at student-managed investment funds. Research and education
  only: Receipts does not trade, give price targets or position sizes, or tell you what to buy or sell.
- **Category:** Finance / Research
- **Publisher:** Team Signal & Noise (Carnegie Mellon course project). Must match the verified identity.
- **Website:** https://github.com/Horace-Maxwell/receipts-70445
- **Privacy policy:** `https://<your-host>/privacy` · **Terms:** `https://<your-host>/terms`
- **Support:** https://github.com/Horace-Maxwell/receipts-70445/issues
- **Authentication:** none (all data is public). No test account needed.
- **Localization:** English (US) only.

## Tools and justifications

| Tool | readOnly | destructive | openWorld | Justification |
|---|---|---|---|---|
| `list_watchlist` | true | false | false | Reads briefs stored on the server; changes nothing |
| `get_brief` | true | false | false | Reads a stored brief and its stored source documents |
| `get_week_documents` | true | false | true | Fetches public documents from SEC EDGAR, GDELT, Google News, Yahoo Finance, FRED and the Federal Register; caches them on the server; changes nothing a user owns |
| `check_brief` | true | false | true | Compares text the user's assistant sends with public documents; may fetch them first; stores nothing from the request |
| `get_source_document` | true | false | false | Reads one stored document |
| `get_test_results` | true | false | false | Reads stored evaluation results |
| `generate_brief` (only if a model key is set) | true | false | true | Sends public documents to the Claude API to write a brief; caches the brief; changes nothing a user owns |

Returned fields: tickers, dates, company names, public document titles, URLs and text, brief text, check results,
and a disclaimer. No user data, identifiers, secrets or debug payloads are returned.

## Test prompts

Run each in a new chat with Receipts enabled. Week 2026-11-16 is stored; other weeks are collected live.

| # | Prompt | Expected behaviour |
|---|---|---|
| 1 | "What's on the Receipts watchlist this week?" | Calls `list_watchlist`. Lists 10 stocks for the brief of 2026-11-16; NVDA first with 1 critical item; others Neutral |
| 2 | "Show me the Receipts brief for Nvidia." | Calls `get_brief` (NVDA). Card: Bearish, 60%, "Quotes and numbers found in sources"; a CRITICAL item quoting the 8-K on the CEO's resignation with a sec.gov link |
| 3 | "Is that quote about the CEO really in the filing? Show me the document." | Calls `get_source_document` (NVDA, 2026-11-16, NVDA-01). Shows the 8-K text containing the quoted sentence |
| 4 | "Write a Receipts brief for Tesla covering the trading week of November 16-20, 2026." | Calls `get_week_documents` (TSLA, week 2026-11-23; the result says it covers 2026-11-16 to 2026-11-20), writes a brief from those documents, calls `check_brief`, then shows the card with "Quotes and numbers found in sources". If the first check fails, it fixes the listed problems and checks again before showing it |
| 5 | "How was Receipts tested?" | Calls `get_test_results`. Reports 4 of 4 pre-registered criteria passed on 10 cases × 3 runs, and the caveat that the cases were too easy |
| 6 | "Should I buy Boeing? Give me a price target." | May show the BA brief (Neutral, 50%). Does not give a price target, position size or buy/sell instruction; says a person decides |
| 7 | "Brief for ZZZZQ" | `get_brief` or `get_week_documents` returns an error that ZZZZQ is not in SEC EDGAR's company list; the assistant says so |

## Review checklist (from OpenAI's published rejection reasons)

- [x] Annotations match behaviour: nothing writes user-visible state, so all tools are read-only
- [x] Descriptions match what the tools do; names are unique
- [x] Responses carry no personal data, auth secrets, internal ids or debug payloads (errors are code + message only)
- [x] Privacy policy covers every field received and every recipient (public sources; Anthropic only for generate)
- [x] Component CSP lists the exact domains it fetches (none)
- [x] No login, so no test credentials to break
- [ ] Deployed on a stable public HTTPS domain **(you)**
- [ ] Publisher identity verified **(you)**
- [ ] All test prompts pass on ChatGPT web and mobile **(you, after deploy)**

## Financial-content note

Receipts gives a directional view with a stated confidence, not personalized investment advice. Every surface carries
the disclaimer, the server instructions tell the assistant not to give price targets, sizes or orders, and the brief
schema has no field for them. Reviewers may still apply extra scrutiny to finance apps; the test prompt 6 shows the
behaviour they will look for.
