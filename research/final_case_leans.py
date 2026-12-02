"""The Monday lean on the 24 final test cases (run 1 of each), and how it did where 20 trading days have passed.

python -m research.final_case_leans
The outcomes were visible before the lean rules were written, so a hit rate here is a check, not evidence of skill.
"""
import json
from datetime import date

from receipts.assess import assess
from receipts.collect.prices import excess_return
from receipts.config import ROOT
from receipts.packet import load

CASES = ROOT / "eval" / "cases_final"
BRIEFS = ROOT / "results" / "final" / "briefs"


def main():
    rows = []
    for case in sorted(p for p in CASES.iterdir() if p.is_dir()):
        meta, items = load(case)
        brief = json.loads((BRIEFS / f"{case.name}__r1.json").read_text())
        v = assess(brief, meta, items)
        out = None
        try:
            out = excess_return(meta["ticker"], meta["window_end"], 20)
        except Exception:  # noqa: BLE001 - not 20 trading days yet, or no price data
            pass
        rows.append({"case": case.name, "lean": v["lean"], "points": v["lean_points"], "action": v["action"],
                     "excess_20d_pct": out})
    leans = [r for r in rows if r["lean"] != "No clear signal"]
    scored = [r for r in leans if isinstance(r["excess_20d_pct"], (int, float))]
    right = [r for r in scored if (r["excess_20d_pct"] > 0) == (r["lean"] == "Bullish")]
    print(json.dumps(rows, indent=1))
    print(f"{len(leans)} of {len(rows)} cases lean Bullish or Bearish; "
          f"{len(scored)} of those can be scored; {len(right)} right. As of {date.today()}.")


if __name__ == "__main__":
    main()
