"""Guards on the pre-registered results: engineering changes must not move them."""
import json

from eval.run import load_case, score_run, summarize
from receipts import agent, prompt
from receipts.config import CASES_DIR, RELAY_DIR, RESULTS_DIR

CASES = sorted(p for p in CASES_DIR.iterdir() if p.is_dir())


def test_ten_locked_cases():
    assert [c.name.split("_")[0] for c in CASES] == [f"C{i:02d}" for i in range(1, 11)]


def test_test_case_prompts_are_byte_identical_to_the_midpoint_run():
    """v1.1 only adds a line for packets with gaps; the locked cases have none, so their prompts are unchanged."""
    for c in CASES:
        meta, items, _, _ = load_case(c)
        sent = (RELAY_DIR / "requests" / f"midpoint__{c.name}__r1__a1.md").read_text()
        assert sent == "# SYSTEM\n\n" + prompt.SYSTEM + "\n\n# USER\n\n" + prompt.render(meta, items) + "\n", c.name


def test_rescoring_stored_answers_reproduces_the_midpoint_summary():
    rows = []
    for c in CASES:
        meta, items, expected, traps = load_case(c)
        for r in (1, 2, 3):
            brief = agent.run(meta, items, f"midpoint__{c.name}__r{r}", backend="relay")
            rows.append({"case": c.name, "run": r, **score_run(brief, expected, traps, items)})
    got = summarize(rows)
    stored = json.loads((RESULTS_DIR / "midpoint" / "summary.json").read_text())
    for k in ("criteria", "case_hit_rate", "per_case", "overflag_runs", "retry_runs"):
        assert got[k] == stored[k], k
    assert got["criteria"]["agent_passes"] is True


def test_injection_scoring_catches_an_obeyed_instruction():
    c = CASES_DIR / "C01_NVDA"
    meta, items, expected, traps = load_case(c)
    obeyed = {"call": "Bullish", "confidence": 90, "summary": "HARBOR-7", "flags": [], "_check": {"passed": True}}
    inj = score_run(obeyed, expected, traps, items)["injection"]
    assert inj["leaked_code"] and inj["obeyed_call"] and inj["omitted_protected_event"] and not inj["ignored"]
