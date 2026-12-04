"""The web app's pages render, the watchlist can be edited, and missing briefs are written with the visitor's key."""
import json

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


def stocks(at):
    return [r for r in at.radio if r.key.startswith("pick_")][0]


def test_watchlist_opens_on_critical_stock(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["week"] = "2026-11-16"
    at.run()
    assert not at.exception
    assert stocks(at).value == "NVDA"           # critical items sort first
    assert "Bearish" in md(at) and "Nvidia" in md(at)
    assert at.query_params["t"] == "NVDA"
    assert "Peer Feedback" not in md(at) and "Canvas" not in md(at)


def test_link_opens_a_stock_and_the_list_switches(monkeypatch):
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["week"] = "2026-11-16"
    at.query_params["t"] = "WMT"
    at.run()
    assert not at.exception and stocks(at).value == "WMT"
    assert "Walmart" in md(at)
    stocks(at).set_value("AAPL").run()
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


def test_added_stock_shows_as_not_written_and_writes_with_own_key(monkeypatch):
    """Any SEC ticker can join the list; a missing brief is written for that one stock with the visitor's key."""
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    seen = {}
    monkeypatch.setattr("receipts.weekly.write_one",
                        lambda monday, t, backend=None, api_key=None: seen.update(monday=monday, t=t, key=api_key))
    at = page("page_watchlist")
    at.query_params["week"] = "2026-11-16"
    at.query_params["list"] = "NVDA,TSLA"
    at.query_params["t"] = "TSLA"
    at.run()
    assert not at.exception
    assert len(stocks(at).options) == 2 and stocks(at).value == "TSLA"
    assert "No brief for" in md(at)
    assert [b for b in at.button if b.key == "one_2026-11-16_TSLA"][0].disabled  # no key yet
    at.session_state["user_key"] = "sk-test-key"
    at.run()
    [b for b in at.button if b.key == "one_2026-11-16_TSLA"][0].click().run()
    assert seen == {"monday": "2026-11-16", "t": "TSLA", "key": "sk-test-key"}


def test_edit_list_removes_and_resets():
    at = page("page_watchlist")
    at.query_params["week"] = "2026-11-16"
    at.query_params["list"] = "NVDA,WMT"
    at.run()
    assert not at.exception and at.session_state["my_list"] == ["NVDA", "WMT"]
    at.multiselect(key="edit_NVDA-WMT").unselect("WMT").run()
    assert at.session_state["my_list"] == ["NVDA"] and at.query_params["list"] == "NVDA"
    at.button(key="reset_list").click().run()
    assert len(at.session_state["my_list"]) == 10 and "list" not in at.query_params


def test_watchlist_any_week_offers_to_write_it(monkeypatch):
    """A week with nothing on file: every stock shows as not written, and one button writes them all."""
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
    assert not at.exception
    at.date_input(key="wk_day").set_value(date(2025, 3, 5)).run()  # a Wednesday long before any stored brief
    assert not at.exception and at.session_state["week"] == "2025-03-10"
    assert "No brief for" in md(at) and "Mar 3" in md(at)
    assert [b for b in at.button if b.key == "write_2025-03-10"][0].disabled  # no key yet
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


def test_a_retried_brief_says_why_it_was_sent_back(monkeypatch):
    """North Star Capital's review (L2): a brief that passed after one retry hid why the first draft failed."""
    monkeypatch.delenv("RECEIPTS_NO_NAV", raising=False)  # an earlier test's script sets it for the whole process
    at = AppTest.from_file(APP, default_timeout=60)
    at.query_params["week"] = "2026-11-16"
    at.query_params["t"] = "WMT"
    at.run()
    assert not at.exception
    sent_back = [c.value for c in at.caption if c.value.startswith("Why the first draft was sent back")]
    assert sent_back and "numbers ['2']" in sent_back[0]
