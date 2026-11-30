"""The hosted Receipts server: REST API (+ OpenAPI for GPT Actions), the MCP endpoint at /mcp, and static pages.

Run locally:  receipts serve            (or: uvicorn receipts.server.api:app --port 8000)
Environment:
  RECEIPTS_PUBLIC_URL      public base URL, e.g. https://receipts.example.com (OpenAPI `servers`, landing page)
  RECEIPTS_ALLOWED_HOSTS   comma-separated Host values accepted by /mcp (DNS-rebinding protection), optional
  RECEIPTS_ANTHROPIC_API_KEY  enables generate_brief / POST /api/v1/briefs/{ticker}/generate
  RECEIPTS_RATE_LIMIT      requests per minute per client for the routes that fetch or call the model (default 20)
  RECEIPTS_GENERATE_PER_HOUR  generated briefs per hour per client (default 6)
"""
import contextlib
import json
import logging
import os
import threading
import time
from collections import defaultdict, deque
from typing import Any

from fastapi import FastAPI, Path, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from .. import llm, service
from ..service import ServiceError
from . import pages
from .mcp_app import VERSION, WIDGET_HTML, build_server

log = logging.getLogger("receipts.api")

PUBLIC_URL = os.environ.get("RECEIPTS_PUBLIC_URL", "http://localhost:8000").rstrip("/")
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("RECEIPTS_ALLOWED_HOSTS", "").split(",") if h.strip()]
RATE_PER_MIN = int(os.environ.get("RECEIPTS_RATE_LIMIT", "20"))
GENERATE_PER_HOUR = int(os.environ.get("RECEIPTS_GENERATE_PER_HOUR", "6"))


class RateLimiter:
    """Sliding-window limit per client and bucket. In memory: fine for one instance, which is how this is hosted."""

    def __init__(self):
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key, limit, window):
        now = time.time()
        with self.lock:
            q = self.hits[key]
            while q and q[0] <= now - window:
                q.popleft()
            if len(q) >= limit:
                raise ServiceError("rate_limited", "Too many requests; slow down and try again shortly.",
                                   f"Limit: {limit} per {int(window)} s.")
            q.append(now)


limiter = RateLimiter()


def client_id(request: Request):
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "unknown")


mcp = build_server(host="0.0.0.0" if ALLOWED_HOSTS or os.environ.get("PORT") else "127.0.0.1",
                   allowed_hosts=ALLOWED_HOSTS or None,
                   allowed_origins=[f"https://{h}" for h in ALLOWED_HOSTS] or None)
mcp_asgi = mcp.streamable_http_app()


@contextlib.asynccontextmanager
async def lifespan(_app):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title="Receipts API",
    version=VERSION,
    summary="Weekly, sourced stock briefs. Every quote is checked by code against its source.",
    description=("Research and education only; not investment advice. Briefs give a view versus the S&P 500 over "
                 "the next 20 trading days with a confidence level, material items with verbatim quotes and source "
                 "links, and evidence for and against. The MCP endpoint for assistants is at /mcp."),
    servers=[{"url": PUBLIC_URL}],
    lifespan=lifespan,
    docs_url="/docs", redoc_url=None,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST", "OPTIONS", "DELETE"],
                   allow_headers=["*"], expose_headers=["mcp-session-id", "mcp-protocol-version"])


@app.exception_handler(ServiceError)
async def service_error(_req, e: ServiceError):
    return JSONResponse(e.to_dict(), status_code=e.status)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "no-referrer")
    return resp


# ------------------------------------------------------------------ pages
@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def landing():
    return pages.landing(PUBLIC_URL, llm.available())


@app.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
def privacy():
    return pages.PRIVACY


@app.get("/terms", response_class=HTMLResponse, include_in_schema=False)
def terms():
    return pages.TERMS


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True, "version": VERSION, **service.status()}


@app.get("/widget/preview/{ticker}", response_class=HTMLResponse, include_in_schema=False)
def widget_preview(ticker: str, week: str | None = None, theme: str = "light"):
    """The brief card exactly as ChatGPT shows it, fed a stored brief through a stand-in window.openai."""
    view = service.get_brief(ticker, week)
    shim = ("<script>window.openai={toolOutput:%s,theme:%s,openExternal:function(o){window.open(o.href,'_blank',"
            "'noopener')}};</script>") % (json.dumps(view).replace("</", "<\\/"), json.dumps(theme))
    return WIDGET_HTML.replace("<script>", shim + "<script>", 1)


# ------------------------------------------------------------------ REST API
TickerP = Path(..., description="US stock ticker, e.g. NVDA", max_length=12)
WeekQ = Query(None, description="Brief date YYYY-MM-DD (maps to the Monday on or before it); omit for latest",
              max_length=10)


class CheckRequest(BaseModel):
    ticker: str = Field(..., max_length=12, examples=["NVDA"])
    week: str = Field(..., max_length=10, examples=["2026-11-16"], description="Brief date (YYYY-MM-DD)")
    brief: dict[str, Any] = Field(..., description="Brief JSON in the schema given by the documents endpoint's rules")


@app.get("/api/v1/watchlist", operation_id="listWatchlist", tags=["briefs"],
         summary="The watchlist and its stored briefs for a week")
def api_watchlist(week: str | None = WeekQ):
    return service.get_watchlist(week)


@app.get("/api/v1/briefs/{ticker}", operation_id="getBrief", tags=["briefs"],
         summary="A stored, source-checked brief")
def api_brief(ticker: str = TickerP, week: str | None = WeekQ):
    return service.get_brief(ticker, week)


@app.get("/api/v1/documents/{ticker}", operation_id="getWeekDocuments", tags=["documents"],
         summary="One company-week of numbered filings and news, price inputs and the brief rules")
def api_documents(request: Request, ticker: str = TickerP, week: str | None = WeekQ):
    limiter.check(("fetch", client_id(request)), RATE_PER_MIN, 60)
    return service.get_week_documents(ticker, week)


@app.get("/api/v1/documents/{ticker}/{item_id}", operation_id="getSourceDocument", tags=["documents"],
         summary="Full text of one cited document")
def api_document(ticker: str = TickerP, item_id: str = Path(..., max_length=20), week: str = Query(..., max_length=10)):
    return service.get_document(ticker, week, item_id)


@app.post("/api/v1/check", operation_id="checkBrief", tags=["briefs"],
          summary="Run the source check on a brief written by anyone")
def api_check(req: CheckRequest, request: Request):
    limiter.check(("fetch", client_id(request)), RATE_PER_MIN, 60)
    return service.check_brief(req.ticker, req.week, req.brief)


@app.post("/api/v1/briefs/{ticker}/generate", operation_id="generateBrief", tags=["briefs"],
          summary="Have the Receipts agent write and check a brief (needs a model key on the server)")
def api_generate(request: Request, ticker: str = TickerP, week: str | None = WeekQ):
    limiter.check(("generate", client_id(request)), GENERATE_PER_HOUR, 3600)
    return service.generate_brief(ticker, week)


@app.get("/api/v1/tests", operation_id="getTestResults", tags=["evaluation"],
         summary="Pre-registered pass rules and test results")
def api_tests():
    return service.get_test_results()


# MCP last: its app answers /mcp and nothing else.
app.mount("/", mcp_asgi)
