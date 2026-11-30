"""News: GDELT for a past window (no key), Yahoo Finance RSS for the latest headlines (no key)."""
import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

from ..companies import profile
from ..http import get

log = logging.getLogger("receipts.news")


class NewsUnavailable(RuntimeError):
    """GDELT did not answer with JSON after every attempt (usually its rate limit)."""


def _lead(url):
    """Best-effort one-paragraph summary from the article's meta description."""
    try:
        soup = BeautifulSoup(get(url, timeout=10, retries=0), "html.parser")
    except Exception:
        return ""
    for attr in ({"property": "og:description"}, {"name": "description"}, {"name": "twitter:description"}):
        tag = soup.find("meta", attrs=attr)
        if tag and tag.get("content"):
            return html.unescape(tag["content"]).strip()
    return ""


def gdelt(ticker, start, end, max_items=8, attempts=5, strict=False):
    """News articles for start..end from GDELT DOC 2.0, with a one-paragraph lead from each article page.

    GDELT allows about one request every 5 seconds and answers a faster caller with a plain-text notice. We wait
    12 s between attempts. With strict=True a GDELT that never answers raises NewsUnavailable, so the caller can
    record the gap instead of silently treating it as a week with no news.
    """
    q = profile(ticker)["news"] + " sourcelang:english sourcecountry:US"
    params = {"query": q, "mode": "artlist", "maxrecords": 40, "format": "json", "sort": "hybridrel",
              "startdatetime": start.replace("-", "") + "000000", "enddatetime": end.replace("-", "") + "235959"}
    recent = date.fromisoformat(end) >= date.today() - timedelta(days=3)
    data, ok = {}, False
    for attempt in range(attempts):
        try:
            data = get("https://api.gdeltproject.org/api/v2/doc/doc", params=params, min_gap=6, as_json=True,
                       ttl=6 * 3600 if recent else None, retries=0)
            ok = True
            break
        except Exception as e:
            log.info("GDELT attempt %d/%d for %s failed: %s", attempt + 1, attempts, ticker, e)
            if attempt + 1 < attempts:
                time.sleep(12)
    if not ok and strict:
        raise NewsUnavailable(f"GDELT did not answer after {attempts} attempts")
    seen, picked = set(), []
    for a in data.get("articles", []):
        title = re.sub(r"\s+([,.;:!?])", r"\1", a["title"]).strip()
        if re.search(r"/(category|tag|tags|topic|topics|quote|quotes)/", a["url"]) or "latest news" in title.lower():
            continue
        key = re.sub(r"\W+", "", title.lower())[:60]
        if key in seen:
            continue
        seen.add(key)
        picked.append((a, title))
        if len(picked) >= max_items:
            break
    # Article pages are on different hosts, so their leads can be fetched in parallel (same order as before).
    with ThreadPoolExecutor(max_workers=8) as pool:
        leads = list(pool.map(lambda p: _lead(p[0]["url"]), picked))
    items = []
    for (a, title), lead in zip(picked, leads):
        day = datetime.strptime(a["seendate"][:8], "%Y%m%d").strftime("%Y-%m-%d")
        text = title + (". " + lead if lead and lead.lower() not in title.lower() else "")
        items.append({"source": f"News ({a['domain']})", "kind": "news", "date": day, "url": a["url"],
                      "title": title, "text": text})
    return items


def yahoo_latest(ticker, max_items=10, start=None, end=None):
    """Latest Yahoo Finance headlines; with start/end, only those dated inside the window."""
    xml = get("https://feeds.finance.yahoo.com/rss/2.0/headline", params={"s": ticker, "region": "US", "lang": "en-US"},
              cache=False)
    items = []
    for it in ET.fromstring(xml).iter("item"):
        title = (it.findtext("title") or "").strip()
        desc = BeautifulSoup(it.findtext("description") or "", "html.parser").get_text(" ").strip()
        try:
            day = datetime.strptime(it.findtext("pubDate")[:25], "%a, %d %b %Y %H:%M:%S").strftime("%Y-%m-%d")
        except Exception:
            day = ""
        if start and end and not (start <= day <= end):
            continue
        items.append({"source": "News (Yahoo Finance)", "kind": "news", "date": day, "url": it.findtext("link"),
                      "title": title, "text": title + (". " + desc if desc else "")})
        if len(items) >= max_items:
            break
    return items


def google_news(ticker, start, end, max_items=8):
    """Headlines for start..end from Google News RSS search (no key). A fallback for when GDELT fails.

    Items are headline-only: Google's links are redirects, so no lead paragraph is fetched. The URL still opens
    the article in a browser.
    """
    end_excl = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    q = f"{profile(ticker)['news']} after:{start} before:{end_excl}"
    xml = get("https://news.google.com/rss/search", params={"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"},
              ttl=6 * 3600, retries=1, timeout=15)
    seen, items = set(), []
    for it in ET.fromstring(xml).iter("item"):
        src = (it.findtext("source") or "").strip() or "Google News"
        title = (it.findtext("title") or "").strip()
        if title.endswith(" - " + src):
            title = title[: -len(src) - 3].strip()
        try:
            day = datetime.strptime((it.findtext("pubDate") or "")[:25], "%a, %d %b %Y %H:%M:%S").strftime("%Y-%m-%d")
        except ValueError:
            continue
        key = re.sub(r"\W+", "", title.lower())[:60]
        if not (start <= day <= end) or not title or key in seen:
            continue
        seen.add(key)
        items.append({"source": f"News ({src}, via Google News)", "kind": "news", "date": day,
                      "url": it.findtext("link"), "title": title, "text": title + "."})
        if len(items) >= max_items:
            break
    return items
