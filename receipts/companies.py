"""Company profiles: the hand-tuned list in config.COMPANIES, or one derived from SEC EDGAR for any other ticker."""
import re
from functools import lru_cache

from .config import COMPANIES

TICKER_RE = re.compile(r"^[A-Z][A-Z0-9.\-]{0,9}$")
_SUFFIX = re.compile(r"[,.]?\s+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|n\.?v|s\.?a|ag|"
                     r"holdings?|group|lp|llc)\.?$", re.I)


def clean_name(sec_title):
    """'APPLE INC.' -> 'Apple'; 'Walmart Inc.' -> 'Walmart'; drops a trailing '/DE/' state tag."""
    name = re.sub(r"\s*/\s*[A-Z]{2}\s*/?\s*$", "", sec_title.strip())
    for _ in range(3):
        new = _SUFFIX.sub("", name).strip(" ,.")
        if new == name or not new:
            break
        name = new
    if name.isupper():
        name = " ".join(w if len(w) <= 3 and w.isalpha() and w not in ("THE",) else w.capitalize() for w in name.split())
    return name.rstrip(" &")


@lru_cache(maxsize=512)
def profile(ticker):
    """{"name", "news", "policy"} for a ticker. Raises edgar.UnknownTicker if SEC does not list it."""
    ticker = ticker.upper()
    if ticker in COMPANIES:
        return {"ticker": ticker, "tuned": True, **COMPANIES[ticker]}
    from .collect.edgar import cik_for  # late import: edgar imports http, which imports config
    _, title = cik_for(ticker)
    name = clean_name(title)
    return {"ticker": ticker, "tuned": False, "name": name, "sec_title": title, "news": f'"{name}"', "policy": None}


def name(ticker):
    """Display name; never raises (falls back to the ticker)."""
    try:
        return profile(ticker)["name"]
    except Exception:
        return ticker
