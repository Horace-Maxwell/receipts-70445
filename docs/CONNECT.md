# Connect Receipts to ChatGPT, Claude or your own code

Receipts runs as one server with three doors:

| Door | Address | For |
|---|---|---|
| MCP (streamable HTTP) | `https://<your-host>/mcp` | ChatGPT apps, Claude custom connectors, any MCP client |
| MCP (stdio) | `receipts mcp` | Claude Desktop and other local MCP clients |
| REST + OpenAPI | `https://<your-host>/api/v1/...`, spec at `/openapi.json`, docs at `/docs` | Custom GPT Actions, scripts, other apps |

Until the server is deployed (see [Deploy](#deploy)), use `http://localhost:8000` after `receipts serve`.

## Tools

| Tool | What it does | Annotations | Widget |
|---|---|---|---|
| `list_watchlist(week?)` | The 10-stock watchlist with each stored brief's call, confidence and number of material items | read-only, closed world | no |
| `get_brief(ticker, week?)` | A stored, source-checked brief: call vs. S&P 500, confidence, material items with verbatim quotes and source links, evidence for and against | read-only, closed world | brief card |
| `get_week_documents(ticker, week?)` | One company-week of numbered SEC filings and news, price inputs and the brief rules, for **any** US-listed company | read-only, open world (fetches SEC EDGAR, GDELT, Google News, Yahoo Finance, FRED, Federal Register) | no |
| `check_brief(ticker, week, brief)` | Runs the Receipts source check on a brief written by anyone (usually the assistant itself) and shows it with every quote linked | read-only, open world | brief card |
| `get_source_document(ticker, week, item_id)` | Full text of one cited document | read-only, closed world | no |
| `get_test_results()` | The pre-registered pass rules and test results | read-only, closed world | no |
| `generate_brief(ticker, week?)` | The Receipts agent (Claude Opus 5.5) writes and checks a brief. **Only listed when the server has a model key** | read-only, open world | brief card |

None of the tools changes anything a user owns, so all are `readOnlyHint: true`, `destructiveHint: false`.
`week` is any date; it maps to the Monday on or before it, and a brief dated Monday M covers the trading week M-7 to M-3.

The two ways a brief reaches a chat:

1. **Stored brief.** `get_brief NVDA` shows the brief made by the weekly job, already checked.
2. **Assistant-written, Receipts-checked.** `get_week_documents TSLA` → the assistant writes the brief from those
   documents, following the returned rules → `check_brief` → the assistant shows the checked card. If the check
   fails, it lists each problem (for example `flags[0]: quote not found verbatim in TSLA-07`) and the assistant fixes
   them and checks once more. No model key is needed on the server for this path.

## ChatGPT

1. In ChatGPT, turn on developer mode (Settings → Apps & Connectors → Advanced settings → Developer mode).
2. Settings → Apps & Connectors → Create. Name: Receipts. MCP server URL: `https://<your-host>/mcp`.
   Authentication: none.
3. In a new chat, pick Receipts from the + menu and try the prompts in
   [CHATGPT_APP_SUBMISSION.md](CHATGPT_APP_SUBMISSION.md#test-prompts).

ChatGPT needs a public HTTPS URL. For a quick private test before deploying, tunnel the local server
(for example `ngrok http 8000`) and use the tunnel's URL; a tunnel is not acceptable for a public submission.

## Claude

- **claude.ai / Claude Desktop, remote:** Settings → Connectors → Add custom connector → URL `https://<your-host>/mcp`.
- **Claude Desktop, local (no deploy needed):** add this to `claude_desktop_config.json`, then restart Claude Desktop:

```json
{
  "mcpServers": {
    "receipts": {
      "command": "/absolute/path/to/receipts-70445/.venv/bin/receipts",
      "args": ["mcp"],
      "env": { "SEC_USER_AGENT": "Receipts student project your.name@example.com" }
    }
  }
}
```

- **Claude Code:** `claude mcp add --transport http receipts https://<your-host>/mcp`

## Custom GPT (Actions) or code

Import `https://<your-host>/openapi.json` as the Action schema (no auth). Operation ids: `listWatchlist`, `getBrief`,
`getWeekDocuments`, `getSourceDocument`, `checkBrief`, `generateBrief`, `getTestResults`.

```bash
curl -s https://<your-host>/api/v1/briefs/NVDA?week=2026-11-16
curl -s https://<your-host>/api/v1/documents/TSLA?week=2026-11-23
curl -s -X POST https://<your-host>/api/v1/check -H 'content-type: application/json' \
     -d '{"ticker": "TSLA", "week": "2026-11-23", "brief": {...}}'
```

Errors are JSON `{"error": <code>, "message": ..., "hint": ...}` with codes `bad_ticker`, `bad_week` (422),
`unknown_ticker`, `no_stored_brief`, `no_document` (404), `rate_limited` (429), `source_unavailable` (502),
`live_runs_off` (503).

## Deploy

The repo has a `Dockerfile` and a Render blueprint (`render.yaml`). On Render: New → Blueprint → this repo, then set
`RECEIPTS_PUBLIC_URL` (the service's own URL) and `SEC_USER_AGENT`. Optional: `RECEIPTS_ANTHROPIC_API_KEY` turns on
`generate_brief`. Any host that runs a container works the same way (Fly.io, Railway, Cloud Run): it needs port
`$PORT`, a health check on `/healthz`, and optionally a volume at `/data` to keep collected documents between restarts.

| Variable | Default | Meaning |
|---|---|---|
| `RECEIPTS_PUBLIC_URL` | `http://localhost:8000` | Base URL in the OpenAPI spec and on the landing page |
| `SEC_USER_AGENT` | a placeholder | Name and email SEC EDGAR requires on every request |
| `RECEIPTS_ANTHROPIC_API_KEY` | empty | Enables `generate_brief` |
| `RECEIPTS_ALLOWED_HOSTS` | empty | Comma-separated hostnames for DNS-rebinding protection on `/mcp` |
| `RECEIPTS_RATE_LIMIT` | 20 | Requests per minute per client on the routes that fetch from sources |
| `RECEIPTS_GENERATE_PER_HOUR` | 6 | Generated briefs per hour per client (REST) |
| `RECEIPTS_GENERATE_GLOBAL_PER_HOUR` | 30 | Generated briefs per hour for the whole server (cost cap, all doors) |
| `RECEIPTS_DATA_DIR` | `./data` (`/data` in Docker) | HTTP cache, collected packets, generated briefs |
