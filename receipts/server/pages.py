"""Static pages the hosted server serves: landing, privacy policy, terms of use. Plain HTML, no scripts."""
import html

REPO = "https://github.com/Horace-Maxwell/receipts-70445"
CONTACT = f"{REPO}/issues"
UPDATED = "November 27, 2026"

_STYLE = """body{font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Arial,sans-serif;color:#1b2430;
max-width:760px;margin:40px auto;padding:0 20px}h1{font-size:28px;margin-bottom:4px}h2{font-size:18px;margin-top:28px}
a{color:#1f3a5f}code{background:#eef1f5;border-radius:4px;padding:1px 5px;font-size:13px}.muted{color:#667085}
table{border-collapse:collapse;width:100%}td,th{border-top:1px solid #e4e7ec;padding:6px 8px;text-align:left;
vertical-align:top;font-size:14px}"""


def page(title, body):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>{_STYLE}</style>'
            f"</head><body>{body}</body></html>")


def landing(base_url, live):
    mcp = html.escape(base_url.rstrip("/") + "/mcp")
    return page("Receipts", f"""
<h1>Receipts</h1>
<p class="muted">Weekly, sourced stock briefs. Every quote is checked by code against its source.</p>
<p>Receipts reads a week of SEC filings and news for a US stock and writes a short brief: a call versus the S&amp;P 500
over the next 20 trading days (Bullish, Neutral or Bearish), a confidence level, the material items and the evidence
on both sides. A person reads the brief and makes the decision. It does not trade or give advice.</p>
<h2>Connect</h2>
<table>
<tr><th>MCP endpoint (ChatGPT apps, Claude connectors, any MCP client)</th><td><code>{mcp}</code></td></tr>
<tr><th>REST API and OpenAPI spec</th><td><a href="/docs">/docs</a> · <a href="/openapi.json">/openapi.json</a></td></tr>
<tr><th>Example brief card</th><td><a href="/widget/preview/NVDA">/widget/preview/NVDA</a></td></tr>
<tr><th>Live briefs written on this server</th><td>{"on" if live else "off (no model key); use get_week_documents + check_brief"}</td></tr>
<tr><th>Health</th><td><a href="/healthz">/healthz</a></td></tr>
</table>
<h2>About</h2>
<p>A Carnegie Mellon course project (70-445 AI for Business Leaders, Fall 2026) by Team Signal &amp; Noise. Code, test
results and the runbook: <a href="{REPO}">{REPO}</a>. <a href="/privacy">Privacy policy</a> ·
<a href="/terms">Terms of use</a>.</p>
<p class="muted">Research and education only. Not investment advice.</p>""")


PRIVACY = page("Receipts privacy policy", f"""
<h1>Privacy policy</h1>
<p class="muted">Receipts · last updated {UPDATED}</p>
<p>Receipts is a research tool that works only with public company documents. It has no accounts, does not ask
for personal information, sets no cookies and does not track you across sites.</p>
<h2>What we receive</h2>
<table>
<tr><th>Data</th><th>Why</th><th>Kept</th></tr>
<tr><td>Tool or API inputs: a stock ticker, a date, and for the source check the brief text you send</td>
<td>To answer the request</td><td>Briefs sent to the check are not stored. Collected public documents and briefs
generated on request are cached on the server, with no link to who asked.</td></tr>
<tr><td>Standard request logs: IP address, user agent, time, path, status</td><td>Security, rate limiting and
debugging</td><td>Up to 30 days, by our hosting provider</td></tr>
</table>
<p>Do not put personal information in a brief or a question you send to Receipts; it is not needed.</p>
<h2>Who else sees it</h2>
<ul>
<li><b>Public data sources.</b> To collect documents, the server sends the ticker and dates (never anything about
you) to SEC EDGAR, GDELT, Yahoo Finance, FRED and the Federal Register, and fetches the news pages GDELT lists.</li>
<li><b>Anthropic.</b> Only if you use "generate brief": the public documents and our fixed instructions are sent to
the Claude API to write the brief. Nothing about you is included.</li>
<li><b>Your assistant.</b> When you use Receipts from ChatGPT, Claude or another assistant, that service's own
privacy policy covers your conversation. Receipts only sees the tool calls it receives.</li>
</ul>
<p>We do not sell or share data for advertising, and we do not use it to build profiles.</p>
<h2>Your choices</h2>
<p>Because we store nothing that identifies you, there is nothing to export or delete; you can stop using Receipts
at any time. Questions or requests: <a href="{CONTACT}">{CONTACT}</a>.</p>
<h2>Changes</h2>
<p>We will update this page, with its date, before any change to what Receipts collects.</p>""")


TERMS = page("Receipts terms of use", f"""
<h1>Terms of use</h1>
<p class="muted">Receipts · last updated {UPDATED}</p>
<h2>Not investment advice</h2>
<p>Receipts is a student research and education project. Its briefs summarize public documents and give a
directional view versus the S&amp;P 500 with a stated confidence. They are not investment, legal, tax or accounting
advice, not a recommendation to buy, sell or hold any security, and not an offer of any service. Receipts does not
trade, connect to accounts, or give price targets or position sizes. Decide for yourself, and check the quotes that
matter against their sources.</p>
<h2>Accuracy</h2>
<p>Receipts checks by code that every quote appears verbatim in the document it cites and that numbers are backed by
a quote or computed price inputs. That check does not prove a brief is complete, that its reading of a document is
right, or that its call will be correct. Data sources can be late, incomplete or wrong; GDELT and Yahoo Finance are
free services with no guarantees. Known limits are listed in the project repository.</p>
<h2>Use</h2>
<p>Use Receipts lawfully and do not try to overload it, get around its rate limits, or use it to mislead others.
The service is provided as is, without warranty, and may change or stop at any time. To the extent the law allows,
the authors are not liable for losses from using it.</p>
<p>Contact: <a href="{CONTACT}">{CONTACT}</a></p>""")
