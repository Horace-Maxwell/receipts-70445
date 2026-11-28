"""The Streamlit page renders every tab without errors, including a (faked) live run."""
import json

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from receipts.config import BRIEFS_DIR, ROOT  # noqa: E402


def test_page_renders_without_key(monkeypatch):
    monkeypatch.delenv("RECEIPTS_ANTHROPIC_API_KEY", raising=False)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Receipts" in text and "Live runs are switched off" in text


def test_live_run_any_ticker(monkeypatch):
    monkeypatch.setenv("RECEIPTS_ANTHROPIC_API_KEY", "test-key")
    brief = json.loads((BRIEFS_DIR / "2026-11-16" / "NVDA.json").read_text())
    seen = {}

    def fake_run(meta, items, rid, backend=None):
        seen["rid"], seen["n"] = rid, len(items)
        return brief
    monkeypatch.setattr("receipts.agent.run", fake_run)
    from receipts import service
    real = service.packet_for
    # whatever week the menu offers today, serve the stored NVDA packet (no network)
    monkeypatch.setattr(service, "packet_for", lambda t, m, **k: real(t, "2026-11-16", collect=False))
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    run_tab = at.tabs[2]
    run_tab.selectbox[0].set_value("Other ticker…").run()
    at.tabs[2].text_input[0].set_value("nvda").run()
    at.tabs[2].button[0].click().run()
    assert not at.exception
    assert seen["rid"].startswith("live_NVDA_") and seen["n"] == 10
    assert any("Bearish" in m.value for m in at.markdown)
