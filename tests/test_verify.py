"""The source check (receipts/verify.py): the rule every brief must pass."""
from receipts import verify

ITEMS = [
    {"id": "X-01", "title": "Acme 8-K", "text": "Acme’s revenue rose 12.5% to $3,400 million in the quarter."},
    {"id": "X-02", "title": "News", "text": "Analysts said the CEO will retire in 2027."},
]
FEATS = {"return_5d_pct": -4.2, "excess_return_5d_vs_spy_pct": 1.15}


def brief(**kw):
    b = {"call": "Neutral", "confidence": 60, "summary": "Revenue grew.", "flags": [], "evidence_for": [],
         "evidence_against": [], "would_change_call": "A guidance cut."}
    b.update(kw)
    return b


def flag(quote, why="Revenue grew.", item="X-01"):
    return {"item_id": item, "critical": False, "direction": "positive", "why": why, "quote": quote}


def test_clean_brief_passes():
    assert verify.check(brief(flags=[flag("revenue rose 12.5% to $3,400 million")]), ITEMS, FEATS) == []


def test_quote_must_be_verbatim():
    p = verify.check(brief(flags=[flag("revenue rose 13% to $3,400 million")]), ITEMS, FEATS)
    assert any("not found verbatim in X-01" in x for x in p)


def test_quote_normalizes_curly_quotes_case_and_spaces():
    assert verify.check(brief(flags=[flag("ACME'S   revenue rose")]), ITEMS, FEATS) == []


def test_ellipsis_rejected():
    p = verify.check(brief(flags=[flag("revenue rose ... million")]), ITEMS, FEATS)
    assert any("ellipsis" in x for x in p)


def test_short_quote_and_unknown_id():
    p = verify.check(brief(flags=[flag("rose"), flag("revenue rose 12.5%", item="X-99")]), ITEMS, FEATS)
    assert any("too short" in x for x in p) and any("unknown item id 'X-99'" in x for x in p)


def test_number_in_claim_must_be_backed_by_quote_or_prices():
    ok = flag("revenue rose 12.5% to $3,400 million", why="Revenue rose 12.5%; stock beat SPY by 1.15 points.")
    bad = flag("revenue rose 12.5% to $3,400 million", why="Revenue rose 14%.")
    assert verify.check(brief(flags=[ok]), ITEMS, FEATS) == []
    assert any("numbers ['14']" in x for x in verify.check(brief(flags=[bad]), ITEMS, FEATS))


def test_defined_terms_are_not_numbers():
    s = "Versus the S&P 500 over 20 trading days, per the 8-K Item 5.02 and the 10-Q, 12-1 momentum is flat."
    assert verify.check(brief(summary=s), ITEMS, FEATS) == []


def test_summary_numbers_need_any_source():
    assert verify.check(brief(summary="Revenue rose 12.5%."), ITEMS, FEATS) == []
    assert verify.check(brief(summary="Revenue rose 99%."), ITEMS, FEATS)


def test_call_and_confidence_values():
    p = verify.check(brief(call="Buy", confidence=75), ITEMS, FEATS)
    assert len(p) == 2


def test_numbers_parser():
    assert verify.numbers("$3,400.50 and 12.50% in 2027") == {"3400.5", "12.5", "2027"}
