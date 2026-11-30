"""HTTP helper: polite per-host rate limit, retries with backoff, and a disk cache.

Cache keys are sha1(url + sorted params) and have not changed since v0.1, so the existing cache stays valid.
`ttl` (seconds) bounds how old a cached copy may be; None means "cache forever", which is right for archived
documents (an 8-K never changes) and wrong for indexes that grow (EDGAR submissions, a news search for this week).
"""
import hashlib
import json
import logging
import os
import tempfile
import threading
import time

import requests

from .config import CACHE_DIR, SEC_USER_AGENT

log = logging.getLogger("receipts.http")

_last = {}
_locks = {}
_locks_guard = threading.Lock()
BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Receipts/1.0"
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    """A request failed after its retries."""


def _host_lock(host):
    with _locks_guard:
        return _locks.setdefault(host, threading.Lock())


def cache_path(url, params=None):
    key = hashlib.sha1((url + json.dumps(params or {}, sort_keys=True)).encode()).hexdigest()
    return CACHE_DIR / key[:2] / key


def _write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def get(url, params=None, sec=False, min_gap=0.0, timeout=25, cache=True, as_json=False, ttl=None, retries=2):
    """GET a URL and return text (or parsed JSON). Results are cached on disk.

    sec=True sends the SEC_USER_AGENT header EDGAR requires and keeps under its 10 requests/second limit.
    Raises FetchError (or the HTTP error) after `retries` extra attempts on 429/5xx and connection errors.
    """
    path = cache_path(url, params)
    if cache and path.exists() and (ttl is None or time.time() - path.stat().st_mtime < ttl):
        text = path.read_text()
        return json.loads(text) if as_json else text

    host = url.split("/")[2]
    gap = 0.12 if sec else min_gap
    headers = {"User-Agent": (os.environ.get("SEC_USER_AGENT") or SEC_USER_AGENT) if sec else BROWSER_UA}
    last_err = None
    for attempt in range(retries + 1):
        with _host_lock(host):  # one request at a time per host, spaced by `gap`
            wait = _last.get(host, 0) + gap - time.time()
            if wait > 0:
                time.sleep(wait)
            try:
                r = requests.get(url, params=params, headers=headers, timeout=timeout)
            except (requests.ConnectionError, requests.Timeout) as e:
                r, last_err = None, e
            finally:
                _last[host] = time.time()
        if r is not None and r.status_code not in RETRY_STATUS:
            r.raise_for_status()
            text = r.text
            if as_json:
                json.loads(text)  # raises before a non-JSON reply (e.g. a rate-limit notice) is cached
            if cache:
                _write_atomic(path, text)
            return json.loads(text) if as_json else text
        if r is not None:
            last_err = requests.HTTPError(f"{r.status_code} from {host}", response=r)
        if attempt < retries:
            delay = min(2 ** attempt, 8)
            log.info("retrying %s in %ss after %s", host, delay, last_err)
            time.sleep(delay)
    if cache and path.exists():  # an expired copy beats no answer when the source is down
        log.warning("%s unreachable (%s); using a cached copy older than its ttl", host, last_err)
        text = path.read_text()
        return json.loads(text) if as_json else text
    raise FetchError(f"{host}: {last_err}") from last_err
