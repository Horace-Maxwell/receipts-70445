"""Collectors and packets, with every source faked."""
from datetime import date, timedelta

import pytest

from receipts import companies, packet
from receipts.collect import edgar, news


@pytest.mark.parametrize("raw,want", [("APPLE INC.", "Apple"), ("Walmart Inc.", "Walmart"), ("Tesla, Inc.", "Tesla"),
                                      ("JPMORGAN CHASE & CO", "Jpmorgan Chase"), ("VERTEX PHARMACEUTICALS INC / MA", "Vertex Pharmaceuticals"), ("CAMPBELL'S Co", "Campbell's"), ("PTC INC.", "PTC"),
                                      ("Boeing Co", "Boeing"), ("NIKE, Inc.", "Nike")])
def test_clean_name(raw, want):
    assert companies.clean_name(raw) == want


def test_profile_uses_tuned_list_then_sec(monkeypatch):
    companies.profile.cache_clear()
    assert companies.profile("NVDA")["tuned"]
    monkeypatch.setattr(edgar, "cik_for", lambda t: (1318605, "Tesla, Inc."))
    p = companies.profile("TSLA")
    assert p == {"ticker": "TSLA", "tuned": False, "name": "Tesla", "sec_title": "Tesla, Inc.", "news": '"Tesla"',
                 "policy": None}
    companies.profile.cache_clear()


def test_collapse_routine_keeps_three_and_summarizes():
    items = [{"kind": "424B2", "date": f"2026-11-1{i}", "title": "n", "text": "n"} for i in range(6)]
    items.append({"kind": "8-K", "date": "2026-11-12", "title": "8-K", "text": "x"})
    out = edgar._collapse_routine(items, 19617)
    assert [i["kind"] for i in out] == ["424B2"] * 3 + ["8-K", "424B2"]
    assert out[-1]["title"] == "3 more 424B2 filings"


def test_strip_cover_and_signature():
    body = "COVER " * 400 + "Item 5.02 Departure of officers. The CEO resigned. SIGNATURES Pursuant to the requirements x"
    assert edgar._cut_signature(edgar._strip_cover(body)).startswith("Item 5.02")
    assert "SIGNATURES" not in edgar._cut_signature(body)


FORM4 = """<ownershipDocument><reportingOwner><reportingOwnerId><rptOwnerName>Doe Jane</rptOwnerName></reportingOwnerId>
<reportingOwnerRelationship><officerTitle>CFO</officerTitle></reportingOwnerRelationship></reportingOwner>
<nonDerivativeTable><nonDerivativeTransaction><transactionDate><value>2026-11-10</value></transactionDate>
<transactionCoding><transactionCode>S</transactionCode></transactionCoding><transactionAmounts>
<transactionShares><value>1200</value></transactionShares><transactionPricePerShare><value>101.5</value>
</transactionPricePerShare></transactionAmounts></nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>"""


def test_form4_summary(monkeypatch):
    monkeypatch.setattr(edgar, "get", lambda *a, **k: FORM4)
    s = edgar._form4_summary(1, "0001-26-000001", "xslF345X05/form4.xml")
    assert s == "Form 4 insider filing by Doe Jane (CFO). Transactions: 2026-11-10: open-market sale of 1,200 shares at $101.50."


GNEWS = """<rss><channel>
<item><title>Tesla opens Argentina store - Reuters</title><link>https://news.google.com/a</link>
<pubDate>Fri, 20 Nov 2026 19:22:09 GMT</pubDate><source>Reuters</source></item>
<item><title>Tesla opens Argentina store - Reuters</title><link>https://news.google.com/dup</link>
<pubDate>Fri, 20 Nov 2026 19:30:00 GMT</pubDate><source>Reuters</source></item>
<item><title>Old story - CNBC</title><link>https://news.google.com/b</link>
<pubDate>Sat, 21 Nov 2026 08:00:00 GMT</pubDate><source>CNBC</source></item>
</channel></rss>"""


def test_google_news_parses_filters_window_and_dedupes(monkeypatch):
    monkeypatch.setattr(news, "profile", lambda t: {"news": '"Tesla"'})
    seen = {}
    monkeypatch.setattr(news, "get", lambda url, params=None, **k: seen.update(params) or GNEWS)
    items = news.google_news("TSLA", "2026-11-16", "2026-11-20")
    assert "after:2026-11-16 before:2026-11-21" in seen["q"]
    assert [(i["title"], i["source"], i["date"]) for i in items] == [
        ("Tesla opens Argentina store", "News (Reuters, via Google News)", "2026-11-20")]


def test_gdelt_strict_raises_when_it_never_answers(monkeypatch):
    monkeypatch.setattr(news, "profile", lambda t: {"news": '"X"'})
    monkeypatch.setattr(news.time, "sleep", lambda s: None)

    def down(*a, **k):
        raise RuntimeError("429")
    monkeypatch.setattr(news, "get", down)
    assert news.gdelt("X", "2026-11-09", "2026-11-13", attempts=2) == []
    with pytest.raises(news.NewsUnavailable):
        news.gdelt("X", "2026-11-09", "2026-11-13", attempts=2, strict=True)


@pytest.fixture
def fake_sources(monkeypatch):
    state = {"gdelt": "down", "google": [{"source": "News (Reuters, via Google News)", "kind": "news",
                                           "date": "2026-11-12", "url": "u", "title": "t", "text": "t."}]}
    monkeypatch.setattr(packet.edgar, "filings", lambda *a: [{"source": "SEC EDGAR", "kind": "8-K", "date": "2026-11-12",
                                                              "url": "u", "title": "8-K", "text": "x"}])

    def gdelt(*a, **k):
        if state["gdelt"] == "down":
            raise news.NewsUnavailable("GDELT did not answer after 2 attempts")
        return state["gdelt"]
    monkeypatch.setattr(packet.news, "gdelt", gdelt)
    monkeypatch.setattr(packet.news, "google_news", lambda *a, **k: state["google"])
    monkeypatch.setattr(packet.news, "yahoo_latest", lambda *a, **k: [])
    monkeypatch.setattr(packet.macro, "fred_snapshot", lambda end: None)
    monkeypatch.setattr(packet.macro, "federal_register", lambda *a: [])
    return state


def test_news_gap_falls_back_and_is_recorded(fake_sources):
    items, warnings = packet.collect_report("NVDA", "2026-11-09", "2026-11-13")
    assert [i["kind"] for i in items] == ["8-K", "news"]
    assert any("used 1 Google News headlines" in w for w in warnings) and any("FRED" in w for w in warnings)


def test_no_news_anywhere_is_recorded(fake_sources):
    fake_sources["google"] = []
    _, warnings = packet.collect_report("NVDA", "2026-11-09", "2026-11-13")
    assert any("no news was collected" in w for w in warnings)


def test_gdelt_ok_means_no_news_warning(fake_sources):
    fake_sources["gdelt"] = [{"source": "News (x)", "kind": "news", "date": "2026-11-12", "url": "u", "title": "a",
                              "text": "a"}]
    _, warnings = packet.collect_report("NVDA", "2026-11-09", "2026-11-13")
    assert not any(w.startswith("News") for w in warnings)


def test_build_numbers_saves_and_survives_price_failure(fake_sources, tmp_path, monkeypatch):
    def boom(*a):
        raise RuntimeError("yahoo down")
    monkeypatch.setattr(packet.prices, "features", boom)
    meta, items = packet.build(tmp_path / "p", "NVDA", "2026-11-16")
    assert [i["id"] for i in items] == ["NVDA-01", "NVDA-02"] and meta["features"] == {}
    assert any(w.startswith("Prices:") for w in meta["warnings"])


def test_week_window():
    assert packet.week_window("2026-11-16") == ("2026-11-09", "2026-11-13")
    m = date(2026, 11, 23)
    assert packet.week_window(m.isoformat())[1] == (m - timedelta(days=3)).isoformat()


INDEX_PAGE = """<table class="tableFile"><tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th><th>Size</th></tr>
<tr><td>1</td><td>8-K</td><td><a href="x">nvda-20261117.htm</a> &nbsp;&nbsp;iXBRL</td><td>8-K</td><td>26811</td></tr>
<tr><td>2</td><td>EX-99.1</td><td><a href="x">q3fy27pr.htm</a></td><td>EX-99.1</td><td>348063</td></tr>
<tr><td>3</td><td>EX-99.2</td><td><a href="x">q3fy27cfocommentary.htm</a></td><td>EX-99.2</td><td>251464</td></tr>
<tr><td>4</td><td>EX-99.3</td><td><a href="x">supplementalfinancialinfor.htm</a></td><td>EX-99.3</td><td>240566</td></tr>
<tr><td>8</td><td>NVDA LOGO</td><td><a href="x">nvdalogoa19.jpg</a></td><td>GRAPHIC</td><td>13441</td></tr></table>"""


def test_exhibits_found_by_type_not_file_name(monkeypatch):
    """NVIDIA's earnings release (q3fy27pr.htm) has no 'ex' in its name; the old name rule skipped it."""
    def fake_get(url, **k):
        if url.endswith("-index.htm"):
            return INDEX_PAGE
        return "<p>" + url.rsplit("/", 1)[-1] + " " + "text " * 200 + "</p>"
    monkeypatch.setattr(edgar, "get", fake_get)
    assert edgar._exhibit_list(1045810, "0001045810-26-000088") == [
        ("EX-99.1", "q3fy27pr.htm"), ("EX-99.2", "q3fy27cfocommentary.htm"), ("EX-99.3", "supplementalfinancialinfor.htm")]
    got = edgar._exhibits_99(1045810, "0001045810-26-000088")
    assert [(t, u.rsplit("/", 1)[-1]) for t, u, _ in got] == [("EX-99.1", "q3fy27pr.htm"), ("EX-99.2", "q3fy27cfocommentary.htm")]


def test_exhibit_name_rule_is_only_a_fallback(monkeypatch):
    def fake_get(url, **k):
        if url.endswith("-index.htm"):
            raise RuntimeError("index page down")
        return {"directory": {"item": [{"name": "R1.htm"}, {"name": "ex99-1.htm"}, {"name": "logo.jpg"}]}}
    monkeypatch.setattr(edgar, "get", fake_get)
    assert edgar._exhibit_list(1, "0001-26-000001") == [("EX-99", "ex99-1.htm")]
