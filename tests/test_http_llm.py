"""HTTP cache/retry behaviour and the model call's error handling, all faked."""
import os
import time
from types import SimpleNamespace

import pytest
import requests

from receipts import http, llm


class Resp:
    def __init__(self, status, text):
        self.status_code, self.text = status, text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture
def fake_get(monkeypatch, tmp_state):
    calls = []
    script = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        r = script.pop(0)
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(http.requests, "get", get)
    monkeypatch.setattr(http.time, "sleep", lambda s: None)
    return calls, script


def test_cache_hit_skips_network(fake_get):
    calls, script = fake_get
    script.append(Resp(200, '{"a": 1}'))
    assert http.get("https://x.test/a", as_json=True) == {"a": 1}
    assert http.get("https://x.test/a", as_json=True) == {"a": 1}
    assert len(calls) == 1


def test_ttl_expires(fake_get):
    calls, script = fake_get
    script += [Resp(200, "v1"), Resp(200, "v2")]
    http.get("https://x.test/t")
    p = http.cache_path("https://x.test/t")
    old = time.time() - 7200
    os.utime(p, (old, old))
    assert http.get("https://x.test/t", ttl=3600) == "v2" and len(calls) == 2


def test_retries_then_succeeds(fake_get):
    calls, script = fake_get
    script += [Resp(503, ""), requests.ConnectionError("reset"), Resp(200, "ok")]
    assert http.get("https://x.test/r", retries=2) == "ok" and len(calls) == 3


def test_gives_up_with_fetch_error(fake_get):
    _, script = fake_get
    script += [Resp(429, ""), Resp(429, "")]
    with pytest.raises(http.FetchError):
        http.get("https://x.test/g", retries=1)


def test_stale_copy_beats_an_outage(fake_get):
    _, script = fake_get
    script += [Resp(200, "old"), Resp(500, "")]
    http.get("https://x.test/s")
    p = http.cache_path("https://x.test/s")
    os.utime(p, (0, 0))
    assert http.get("https://x.test/s", ttl=60, retries=0) == "old"


def test_non_json_reply_is_not_cached(fake_get):
    _, script = fake_get
    script += [Resp(200, "Please limit requests"), Resp(200, "{}")]
    with pytest.raises(ValueError):
        http.get("https://x.test/j", as_json=True)
    assert http.get("https://x.test/j", as_json=True) == {}


def test_parse_json_finds_the_object():
    assert llm.parse_json('Sure!\n```json\n{"call": "Neutral"}\n```') == {"call": "Neutral"}
    with pytest.raises(ValueError):
        llm.parse_json("no object")


def _fake_client(monkeypatch, msg=None, exc=None):
    import anthropic
    sent = {}

    class Msgs:
        def create(self, **kw):
            sent.update(kw)
            if exc:
                raise exc
            return msg

    class Client:
        def __init__(self, **kw):
            sent["client"] = kw
            self.beta = SimpleNamespace(messages=Msgs())
    monkeypatch.setattr(anthropic, "Anthropic", Client)
    monkeypatch.setenv("RECEIPTS_ANTHROPIC_API_KEY", "test-key")
    return sent


def test_anthropic_request_shape(monkeypatch):
    msg = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="thinking"),
                                                          SimpleNamespace(type="text", text='{"call": "Neutral"}')])
    sent = _fake_client(monkeypatch, msg)
    monkeypatch.delenv("RECEIPTS_MODEL", raising=False)
    monkeypatch.delenv("RECEIPTS_EFFORT", raising=False)
    assert llm.complete("r", "sys", "user", backend="anthropic") == '{"call": "Neutral"}'
    assert sent["model"] == "claude-opus-5-5" and sent["output_config"] == {"effort": "medium"}
    assert sent["fallbacks"] == "default" and sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert sent["client"]["timeout"] == 300.0


@pytest.mark.parametrize("stop,code", [("refusal", "refusal"), ("max_tokens", "truncated")])
def test_bad_stop_reasons_raise(monkeypatch, stop, code):
    _fake_client(monkeypatch, SimpleNamespace(stop_reason=stop, content=[], stop_details=None))
    with pytest.raises(llm.LLMError) as e:
        llm.complete("r", "s", "u", backend="anthropic")
    assert e.value.code == code


def test_no_key(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "ANTHROPIC_KEY", "")
    assert not llm.available()
    with pytest.raises(llm.LLMError):
        llm.complete("r", "s", "u", backend="anthropic")


def test_relay_writes_request_then_reads_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "RELAY_DIR", tmp_path)
    with pytest.raises(llm.Pending):
        llm.complete("job1", "SYS", "USER", backend="relay")
    assert (tmp_path / "requests" / "job1.md").read_text().startswith("# SYSTEM\n\nSYS")
    (tmp_path / "responses").mkdir()
    (tmp_path / "responses" / "job1.json").write_text('{"ok": 1}')
    assert llm.complete("job1", "SYS", "USER", backend="relay") == '{"ok": 1}'
