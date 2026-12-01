"""The Monday decision layer (receipts/assess.py): plain rules, no model."""
import json

from receipts.assess import assess
from receipts.config import BRIEFS_DIR
from receipts.packet import load

WK = BRIEFS_DIR / "2026-11-16"


def _view(t):
    return assess(json.loads((WK / f"{t}.json").read_text()), *load(WK / "packets" / t))


def test_critical_negative_week_is_discuss_and_bearish():
    v = _view("NVDA")
    assert v["action"] == "Discuss" and v["lean"] == "Bearish" and v["lean_points"] <= -2
    assert v["expected_move_pct"] and 10 < v["expected_move_pct"] < 20


def test_week_without_company_documents_is_check_first():
    assert _view("WMT")["action"] == "Check first"


def test_quiet_week_is_no_change_without_a_lean():
    v = _view("XOM")
    assert v["action"] == "No change" and v["lean"] == "No clear signal" and v["lean_reasons"] == []


META = {"features": {"excess_return_5d_vs_spy_pct": 8.2, "volatility_20d_annualized_pct": 30.0}}


def _brief(flags=(), passed=True):
    return {"flags": list(flags), "_check": {"passed": passed}}


def test_earnings_week_follows_the_move_and_insider_buys_count():
    items = [{"id": "X-01", "source": "SEC EDGAR", "kind": "8-K", "title": "X 8-K: Item 2.02 Results of Operations"},
             {"id": "X-02", "source": "SEC EDGAR", "kind": "4", "title": "X Form 4",
              "text": "Form 4 insider filing by A. Transactions: 2026-11-10: open-market purchase of 1,000 shares."}]
    v = assess(_brief(), META, items)
    assert v["action"] == "Discuss" and v["lean"] == "Bullish" and v["lean_points"] == 2
    assert {r["item_id"] for r in v["lean_reasons"]} == {"X-01", "X-02"}


def test_negative_8k_item_and_failed_check():
    items = [{"id": "X-01", "source": "SEC EDGAR", "kind": "8-K", "title": "X 8-K: Item 2.06 Material Impairments"}]
    v = assess(_brief(passed=False), {"features": {}}, items)
    assert v["lean"] == "Bearish" and v["action"] == "Check first" and v["expected_move_pct"] is None
