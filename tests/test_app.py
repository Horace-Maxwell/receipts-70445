"""The web app's pages render without errors, and a new brief uses the visitor's own key for that run only."""
import json
import os

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from receipts.config import BRIEFS_DIR, ROOT  # noqa: E402

APP = str(ROOT / "app.py")


def page(name):
    """An AppTest that runs one page function of app.py without the navigation."""
    script = (f"import os, runpy\nos.environ['RECEIPTS_NO_NAV'] = '1'\n"
              f"g = runpy.run_path({APP!r})\ng[{name!r}]()\n")
    return AppTest.from_string(script, default_timeout=60)


def md(at):
    return " ".join(m.value for m in at.markdown)


def test_watchlist_opens_on_critical_stock(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert at.radio[0].value == "NVDA"           # critical items sort first
    assert "Bearish" in md(at) and "Nvidia" in md(at)
    assert at.query_params["t"] == "NVDA"
    assert "Peer Feedback" not in md(at) and "Canvas" not in md(at)


def test_link_opens_a_stock_and_the_list_switches(monkeypatch):
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["t"] = "WMT"
    at.run()
    assert not at.exception and at.radio[0].value == "WMT"
    assert "Walmart" in md(at)
    at.radio[0].set_value("AAPL").run()
    assert not at.exception and "Apple" in md(at) and at.query_params["t"] == "AAPL"


def test_meeting_notes_cover_every_stock(monkeypatch):
    import runpy
    monkeypatch.setenv("RECEIPTS_NO_NAV", "1")
    g = runpy.run_path(APP)
    from receipts.packet import load
    wk = BRIEFS_DIR / "2026-11-16"
    b = json.loads((wk / "NVDA.json").read_text())
    text = g["brief_markdown"]("NVDA", b, *load(wk / "packets" / "NVDA"))
    assert text.startswith("## NVDA · Nvidia") and "CRITICAL" in text and "sec.gov" in text


def test_new_brief_asks_for_a_key(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    at = page("page_new_brief").run()
    at.text_input[0].set_value("nvda")
    at.button[0].click().run()
    assert not at.exception
    assert any("API key" in e.value for e in at.error)


def test_new_brief_with_own_key(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    brief = json.loads((BRIEFS_DIR / "2026-11-16" / "NVDA.json").read_text())
    seen = {}

    def fake_run(meta, items, rid, backend=None, api_key=None):
        seen.update(rid=rid, n=len(items), key=api_key, env=os.environ.get("RECEIPTS_ANTHROPIC_API_KEY"))
        return brief
    monkeypatch.setattr("receipts.agent.run", fake_run)
    from receipts import service
    real = service.packet_for
    monkeypatch.setattr(service, "packet_for", lambda t, m, **k: real(t, "2026-11-16", collect=False))
    at = page("page_new_brief").run()
    at.text_input[0].set_value("nvda")
    at.text_input[1].set_value("sk-test-key")
    at.button[0].click().run()
    assert not at.exception
    assert seen == {"rid": seen["rid"], "n": 10, "key": "sk-test-key", "env": None}
    assert seen["rid"].startswith("live_NVDA_") and "Bearish" in md(at)


@pytest.mark.parametrize("name", ["page_how", "page_tests"])
def test_other_pages_render(name):
    at = page(name).run()
    assert not at.exception
