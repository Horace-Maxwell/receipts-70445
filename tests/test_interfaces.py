"""The MCP server and the REST API, end to end in-process."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from mcp.shared.memory import create_connected_server_and_client_session as connect

from receipts import service
from receipts.server.api import app, limiter
from receipts.server.mcp_app import MCP_APP_MIME, WIDGET_URI, build_server

from .conftest import WEEK

EXPECTED_TOOLS = {"list_watchlist", "get_brief", "get_week_documents", "check_brief", "get_source_document",
                  "get_test_results"}


def mcp_call(fn):
    async def go():
        async with connect(build_server()._mcp_server) as c:
            return await fn(c)
    return asyncio.run(go())


def test_tools_have_complete_annotations_and_descriptions():
    tools = mcp_call(lambda c: c.list_tools()).tools
    assert {t.name for t in tools} == EXPECTED_TOOLS
    for t in tools:
        a = t.annotations
        assert t.description and t.title
        assert a.readOnlyHint is True and a.destructiveHint is False and isinstance(a.openWorldHint, bool)
    ui = {t.name for t in tools if (t.meta or {}).get("ui", {}).get("resourceUri") == WIDGET_URI}
    assert ui == {"get_brief", "check_brief"}
    for t in tools:
        if t.name in ui:
            assert t.meta["openai/outputTemplate"] == WIDGET_URI


def test_generate_tool_only_with_a_key(monkeypatch):
    monkeypatch.setattr("receipts.llm.available", lambda: True)
    names = {t.name for t in mcp_call(lambda c: c.list_tools()).tools}
    assert "generate_brief" in names


def test_widget_resource():
    async def go(c):
        res = (await c.list_resources()).resources
        return res, await c.read_resource(WIDGET_URI)
    res, read = mcp_call(go)
    assert [str(r.uri) for r in res] == [WIDGET_URI]
    body = read.contents[0]
    assert body.mimeType == MCP_APP_MIME and "ui/notifications/tool-result" in body.text
    assert "innerHTML" not in body.text  # documents are untrusted: the widget writes text only
    assert body.meta["ui"]["csp"] == {"connectDomains": [], "resourceDomains": []}


def test_get_brief_returns_text_and_structured():
    out = mcp_call(lambda c: c.call_tool("get_brief", {"ticker": "NVDA", "week": WEEK}))
    assert not out.isError and out.structuredContent["call"] == "Bearish"
    assert "Bearish" in out.content[0].text


def test_errors_are_tool_errors_not_crashes(tmp_state):
    out = mcp_call(lambda c: c.call_tool("get_brief", {"ticker": "TSLA", "week": WEEK}))
    assert out.isError and out.structuredContent["error"] == "no_stored_brief"
    out = mcp_call(lambda c: c.call_tool("get_brief", {"ticker": "<b>", "week": WEEK}))
    assert out.isError and out.structuredContent["error"] == "bad_ticker"


def test_check_brief_tool(nvda_brief):
    out = mcp_call(lambda c: c.call_tool("check_brief", {"ticker": "NVDA", "week": WEEK, "brief": nvda_brief}))
    assert out.content[0].text.startswith("SOURCE CHECK: every quote and number was found")
    nvda_brief["evidence_for"][0]["quote"] = "a sentence that is not in the document at all"
    out = mcp_call(lambda c: c.call_tool("check_brief", {"ticker": "NVDA", "week": WEEK, "brief": nvda_brief}))
    assert out.content[0].text.startswith("SOURCE CHECK FAILED") and not out.structuredContent["check"]["passed"]


def test_documents_tool_sends_text_once():
    out = mcp_call(lambda c: c.call_tool("get_week_documents", {"ticker": "NVDA", "week": WEEK}))
    full = json.loads(out.content[0].text)
    assert full["documents"][0]["text"] and "text" not in out.structuredContent["documents"][0]


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_rest_endpoints(client):
    assert client.get("/healthz").json()["ok"]
    assert client.get("/api/v1/watchlist").json()["brief_date"] == service.stored_weeks()[0]  # latest week on file
    assert client.get(f"/api/v1/watchlist?week={WEEK}").json()["brief_date"] == WEEK
    b = client.get(f"/api/v1/briefs/nvda?week={WEEK}").json()
    assert b["ticker"] == "NVDA" and b["flags"]
    r = client.get("/api/v1/briefs/%3Cx%3E")
    assert r.status_code == 422 and r.json()["error"] == "bad_ticker"
    assert client.get(f"/api/v1/documents/NVDA/NVDA-01?week={WEEK}").json()["id"] == "NVDA-01"
    assert client.get("/api/v1/tests").json()["criteria"]["agent_passes"]


def test_rest_check(client, nvda_brief):
    r = client.post("/api/v1/check", json={"ticker": "NVDA", "week": WEEK, "brief": nvda_brief})
    assert r.status_code == 200 and r.json()["check"]["passed"]


def test_generate_off_is_503(client, monkeypatch):
    monkeypatch.setattr("receipts.llm.available", lambda: False)
    assert client.post(f"/api/v1/briefs/NVDA/generate?week={WEEK}").status_code == 503


def test_rate_limit(client, nvda_brief, monkeypatch):
    monkeypatch.setattr("receipts.server.api.RATE_PER_MIN", 2)
    limiter.hits.clear()
    body = {"ticker": "NVDA", "week": WEEK, "brief": nvda_brief}
    codes = [client.post("/api/v1/check", json=body).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    limiter.hits.clear()


def test_openapi_is_actions_ready(client):
    spec = client.get("/openapi.json").json()
    ops = {op["operationId"] for p in spec["paths"].values() for op in p.values()}
    assert {"getBrief", "getWeekDocuments", "checkBrief", "listWatchlist"} <= ops and spec["servers"][0]["url"]


def test_pages(client):
    assert "Not investment advice" in client.get("/").text
    for p in ("/privacy", "/terms"):
        r = client.get(p)
        assert r.status_code == 200 and "<script" not in r.text
    w = client.get("/widget/preview/NVDA").text
    assert "window.openai={toolOutput:" in w and "</script><script>" in w


def test_mcp_rejects_foreign_host_header_locally(client):
    """DNS-rebinding protection: a local server only answers Host: localhost."""
    r = client.post("/mcp", json={}, headers={"Accept": "application/json, text/event-stream", "Host": "evil.test"})
    assert r.status_code == 421


def test_mcp_over_http_route_exists(client):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        headers={"Accept": "application/json, text/event-stream", "Host": "localhost:8000"})
    assert r.status_code == 200 and r.json()["result"]["serverInfo"]["name"] == "Receipts"
