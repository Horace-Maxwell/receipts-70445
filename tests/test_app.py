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
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["week"] = "2026-11-16"
    at.run()
    assert not at.exception
    assert at.radio[0].value == "NVDA"           # critical items sort first
    assert "Bearish" in md(at) and "Nvidia" in md(at)
    assert at.query_params["t"] == "NVDA"
    assert "Peer Feedback" not in md(at) and "Canvas" not in md(at)


def test_link_opens_a_stock_and_the_list_switches(monkeypatch):
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["week"] = "2026-11-16"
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


@pytest.fixture
def new_page(monkeypatch):
    """The New brief page on a fixed date (Dec 8, 2026: the default week, Nov 30-Dec 4, is not on file)."""
    monkeypatch.setenv("RECEIPTS_TODAY", "2026-12-08")
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    from receipts import service
    real = service.packet_for
    monkeypatch.setattr(service, "packet_for", lambda t, m, **k: real(t, "2026-11-16", collect=False))
    return page("page_new_brief")


def test_new_brief_opens_a_stored_brief_without_a_key(new_page):
    from datetime import date
    at = new_page.run()
    at.selectbox(key="nb_ticker").set_value("NVDA")
    at.date_input(key="nb_day").set_value(date(2026, 11, 11)).run()  # any day of Nov 9-13 -> brief date Nov 16
    assert at.button[-1].label == "Open brief"
    at.button[-1].click().run()
    assert not at.exception and "Bearish" in md(at) and "from the watchlist" in md(at)


def test_new_brief_without_a_key_gives_the_documents(new_page, monkeypatch):
    monkeypatch.setattr("receipts.agent.run", lambda *a, **k: pytest.fail("no key, so no model call"))
    at = new_page.run()
    at.selectbox(key="nb_ticker").set_value("NVDA").run()
    assert at.button[-1].label == "Get the week's documents"
    at.button[-1].click().run()
    assert not at.exception
    assert any("documents Claude would read" in i.value for i in at.info)


def test_new_brief_with_own_key(new_page, monkeypatch):
    brief = json.loads((BRIEFS_DIR / "2026-11-16" / "NVDA.json").read_text())
    seen = {}

    def fake_run(meta, items, rid, backend=None, api_key=None):
        seen.update(rid=rid, n=len(items), key=api_key, env=os.environ.get("RECEIPTS_ANTHROPIC_API_KEY"))
        return brief
    monkeypatch.setattr("receipts.agent.run", fake_run)
    at = new_page
    at.session_state["user_key"] = "sk-test-key"
    at.run()
    at.selectbox(key="nb_ticker").set_value("NVDA").run()
    assert at.button[-1].label == "Write brief"
    at.button[-1].click().run()
    assert not at.exception
    assert seen == {"rid": seen["rid"], "n": 10, "key": "sk-test-key", "env": None}
    assert seen["rid"].startswith("live_NVDA_") and "Bearish" in md(at)


def test_watchlist_any_week_offers_to_write_it(monkeypatch):
    """A week with nothing on file: the page offers to write all its briefs, with the visitor's key."""
    from datetime import date
    monkeypatch.setenv("RECEIPTS_TODAY", "2026-12-01")
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    seen = {}

    def fake_run_week(monday, tickers, backend=None, api_key=None, workers=1, on_done=None):
        seen.update(monday=monday, n=len(tickers), key=api_key)
        for t in tickers:
            on_done(t, None if t != "XOM" else "RuntimeError: SEC down")
        return {"written": [], "pending": [], "failed": {}}
    monkeypatch.setattr("receipts.weekly.run_week", fake_run_week)
    at = page("page_watchlist").run()
    assert not at.exception and at.radio  # the latest week on file opens first
    at.date_input(key="wl_day").set_value(date(2025, 3, 5)).run()  # a Wednesday long before any stored brief
    assert not at.exception and "Mar 3" in md(at) and not at.radio
    write = [b for b in at.button if b.key == "write_2025-03-10"][0]
    assert write.disabled  # no key yet
    at.session_state["user_key"] = "sk-test-key"
    at.run()
    [b for b in at.button if b.key == "write_2025-03-10"][0].click().run()
    assert seen == {"monday": "2025-03-10", "n": 10, "key": "sk-test-key"}
    assert at.query_params["week"] == "2025-03-10"


@pytest.mark.parametrize("name", ["page_how", "page_tests"])
def test_other_pages_render(name):
    at = page(name).run()
    assert not at.exception


def test_routine_data_gaps_are_one_quiet_line():
    script = (f"import os, runpy\nos.environ['RECEIPTS_NO_NAV'] = '1'\ng = runpy.run_path({APP!r})\n"
              "meta = {'warnings': ['SEC EDGAR: no filings by this company in the window.',"
              " 'FRED: macro snapshot unavailable (FRED did not answer); brief made without it.']}\n"
              "g['show_gaps'](meta, [{'source': 'News (x)'}])\n"
              "g['show_gaps']({}, [{'source': 'Yahoo Finance prices'}])\n")
    at = AppTest.from_string(script, default_timeout=60).run()
    assert not at.exception
    assert "Data gaps this week: no SEC filings by the company; no macro snapshot" in md(at)
    assert len(at.warning) == 1 and "nothing company-specific" in at.warning[0].value


def test_week_zip_holds_briefs_and_packets(monkeypatch):
    import io
    import runpy
    import zipfile
    monkeypatch.setenv("RECEIPTS_NO_NAV", "1")
    g = runpy.run_path(APP)
    names = zipfile.ZipFile(io.BytesIO(g["week_zip"](BRIEFS_DIR / "2026-11-16"))).namelist()
    assert "briefs/2026-11-16/NVDA.json" in names and "briefs/2026-11-16/packets/NVDA/items.jsonl" in names


def test_plain_words_keep_the_grammar(monkeypatch):
    import runpy
    monkeypatch.setenv("RECEIPTS_NO_NAV", "1")
    plain = runpy.run_path(APP)["plain"]
    assert plain("the packet is headlines only") == "this week's reading is headlines only"
    assert plain("This week's packet is thin.") == "This week's reading is thin."
    assert plain("1.35 points ahead of SPY, vs the SPY") == "1.35 points ahead of the S&P 500, vs the S&P 500"
