# Runbook: how to run and change Receipts

This file exists so that either of us can run, fix and change the pipeline without the other. It answers
the professor's proposal feedback: "Consider a plan for sharing pipeline knowledge so either of you can run
and change it." If a step here is wrong or missing, fix this file in the same commit as the fix.

## 0. One-time setup (about 10 minutes)

```bash
git clone https://github.com/Horace-Maxwell/receipts-70445.git
cd receipts-70445
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"     # the package, the server, Streamlit and the test tools; adds the `receipts` command
cp .env.example .env        # set SEC_USER_AGENT to your own name and Andrew email (SEC requires one)
```

Leave `RECEIPTS_LLM_BACKEND=relay` until we have an API key. With a key, set `RECEIPTS_LLM_BACKEND=anthropic`
and `RECEIPTS_ANTHROPIC_API_KEY=...`. Never commit `.env`.

Smoke test, no network or model needed. `pytest` runs the whole suite (it includes re-scoring the stored midpoint
answers in memory). The eval command re-scores them on disk and must print `"agent_passes": true`:

```bash
pytest
receipts eval --runs 3 --tag midpoint
git checkout -- results/midpoint     # the rerun only changes the timestamp; throw that away
```

## 1. The pipeline in one screen

| Step | File | What it does | Owner / second owner |
|---|---|---|---|
| Collect | `receipts/collect/edgar.py` | 8-Ks, press releases, Form 4, 10-Q/10-K text from SEC EDGAR; merges repeated routine filings | Horace / Kevin |
| Collect | `receipts/collect/news.py` | GDELT news (1 request per ~5 s); a Yahoo RSS function exists but is not called | Horace / Kevin |
| Collect | `receipts/collect/prices.py` | Yahoo Finance daily closes; 5-day and 21-day return, excess vs SPY, 12-1 momentum, 20-day vol | Horace / Kevin |
| Collect | `receipts/collect/macro.py` | FRED snapshot, Federal Register rules (frozen, see section 5) | Horace |
| Packet | `receipts/packet.py` | Numbers every item (`NVDA-07`), saves `items.jsonl` + `packet.json` | Horace / Kevin |
| Model | `receipts/prompt.py`, `receipts/agent.py`, `receipts/llm.py` | One model call writes the brief as JSON; on a failed check, one retry with the list of problems | Horace / Kevin |
| Check | `receipts/verify.py` | Every quote verbatim in its cited item; every number in the quote or the price inputs | Horace / Kevin |
| Tests | `eval/build_cases.py`, `eval/run.py`, `eval/CRITERIA.md` | Builds the locked cases with planted traps; runs and scores them | Kevin / Horace |
| Page | `app.py` | Streamlit page: watchlist briefs, test cases, run a brief | Horace / Kevin |
| Service | `receipts/service.py`, `receipts/companies.py` | Input checks, stored briefs, packets on demand, the check for briefs written elsewhere | Horace / Kevin |
| Server | `receipts/server/` | MCP tools + brief card (ChatGPT / Claude), REST API, privacy and terms pages | Horace / Kevin |
| Tests | `tests/` | pytest suite, no network; CI in `.github/workflows/ci.yml` | Horace / Kevin |

"Second owner" is the person who must be able to change that file alone by the final (see section 6). Most of the code
was drafted with Claude Code and reviewed by Horace; the owner is the person responsible for it, not its typist.

## 2. Weekly briefs (every Monday)

```bash
receipts weekly --monday 2026-11-23        # same as: python3 -m receipts.weekly --monday 2026-11-23
```

A ticker that fails (a source down, a model error) is printed as FAILED and skipped; re-run with `--tickers XOM`.

Without a key on your machine, use the web app instead: on the Briefs page open *Other week…*, pick a day in the week,
and press *Write the 10 missing briefs* under the list (it uses the deployment's key, or one you paste). Then download
*This week (.zip)* under *Files*, unzip it at the repository root, and commit `briefs/<monday>/`. The Nov 23-27 week (`briefs/2026-11-30/`)
was made this way.

- With `anthropic`: one pass. Briefs land in `briefs/2026-11-23/<TICKER>.json`.
- With `relay`: the first run collects the packets and writes one prompt per stock to `relay/requests/`.
  Each prompt is answered in a fresh model session and saved as `relay/responses/<same name>.json`.
  Then run the same command again; it reads the answers, runs the check and writes the briefs.
  A retry shows up as a new request ending in `__a2`; answer it and run once more.
- Then: `streamlit run app.py`, open the new week, skim every brief, commit
  `briefs/<monday>/` and `relay/` with the message "Watchlist briefs for week of <monday>".

## 3. Test cases

- Re-score stored answers: `python3 -m eval.run --runs 3 --tag midpoint`. The tag must match the stored
  answers in `relay/responses/`; a new tag writes new requests instead of scoring.
- New run of the test set (for example the final): `python3 -m eval.run --runs 3 --tag final`.
- **Adding a case** (the final set): add a row to `CASES` in `eval/build_cases.py`, run
  `python3 -m eval.build_cases`, then write `eval/cases/<case>/expected.json` by hand from the filings.
  Commit the case folder **before** any model sees it, and put the commit hash in the results write-up.
- Never edit `eval/CRITERIA.md` or an `expected.json` after results exist. Add a dated file instead
  (see `eval/ERRATA-2026-11-20.md`).

## 4. Changing the prompt, the check or the scoring

1. Make the change on a branch and open a pull request; the other person reviews it before merge. CI must be green.
2. Add a dated line to `CHANGELOG.md`: what changed, why, and which result made us change it.
3. Re-run the smoke test in section 0. If the change touches `verify.py` or `prompt.py`, say in the PR
   whether the stored midpoint results would change.

## 5. Known traps

- **GDELT rate limit.** About one request every five seconds; above that it returns 429 or a text notice.
  `news.py` waits 6 seconds between calls and retries. If GDELT still fails or finds nothing, the packet uses Google
  News headlines for the window instead and writes a line in `packet.json` `warnings` (shown on the page and told to
  the model). Headlines only: if a week matters, delete the packet folder and re-run that ticker alone later.
- **Cache.** Every HTTP response is cached in `data/cache/` (not in git). Indexes that grow (EDGAR submissions, this
  week's news and prices) expire after hours; archived documents never do. Delete a file there to force a refetch.
  If a source is down, an expired copy is used rather than failing.
- **SEC.** EDGAR blocks requests without a real `SEC_USER_AGENT`.
- **Yahoo Finance** endpoints are unofficial and undocumented. If prices fail, the brief is made without price inputs
  and the packet says so. To retry, delete that ticker's packet folder and re-run it.
- **Frozen sources.** FRED and Federal Register stay as they are: we do not fix or extend them before the
  final. In 40 briefs (30 test runs, 10 watchlist briefs) they produced 2 of 46 flags. If either breaks, remove it from `packet.py` and log it.

## 5b. The server (ChatGPT / Claude / REST)

- Local: `receipts serve`, then open http://localhost:8000 (landing), `/docs` (API), `/widget/preview/NVDA` (the card).
- Claude Desktop without deploying: `receipts mcp` over stdio (config in `docs/CONNECT.md`).
- Deploy: `render.yaml` (Docker). Set `RECEIPTS_PUBLIC_URL` and `SEC_USER_AGENT`; a model key is optional.
- Adding or changing a tool: edit `receipts/server/mcp_app.py`, keep the annotations true to what it does, update the
  table in `docs/CONNECT.md` and `docs/CHATGPT_APP_SUBMISSION.md`, and add a test in `tests/test_interfaces.py`.
  Changing the card: bump the `ui://receipts/brief-vN.html` version, because hosts cache it.

## 6. Knowledge-sharing plan (team charter addendum, Nov 20)

| What | Who | By when |
|---|---|---|
| Kevin is a collaborator on the GitHub repo and has run the smoke test from a clean clone | Kevin | Sat Nov 21 |
| 30-minute walkthrough of one pipeline file at the start of each Monday and Thursday meeting, led by the file's second owner, not its author | both | each meeting |
| Kevin runs the Nov 23 weekly briefs alone from this runbook; Horace only answers questions in writing, and any gap becomes a fix to this file | Kevin | Mon Nov 23 |
| Kevin makes the first real pipeline change: tighten the summary-number check in `verify.py` (known weakness 4), by pull request reviewed by Horace | Kevin | Sat Nov 28 |
| Horace builds and labels two of the final test cases, so he knows the case side too | Horace | Sat Nov 28 |
| Check: each of us, alone, runs the final test set from a clean clone and gets the same summary | both | Wed Dec 2 |
