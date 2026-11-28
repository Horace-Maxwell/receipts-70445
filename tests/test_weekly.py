"""The weekly job: one failing ticker must not stop the others."""
import json

from receipts import weekly


def test_one_failure_does_not_stop_the_week(tmp_path, monkeypatch):
    monkeypatch.setattr(weekly, "BRIEFS_DIR", tmp_path)

    def build(pdir, t, monday):
        if t == "BAD":
            raise RuntimeError("SEC down")
        pdir.mkdir(parents=True)
        (pdir / "items.jsonl").write_text(json.dumps({"id": f"{t}-01", "title": "t", "text": "x", "source": "s",
                                                      "kind": "k", "date": "d"}) + "\n")
        (pdir / "packet.json").write_text(json.dumps({"ticker": t, "window_start": "a", "window_end": "b"}))
        return {}, []
    monkeypatch.setattr(weekly, "build", build)
    monkeypatch.setattr(weekly.agent, "run", lambda meta, items, rid, backend: {"call": "Neutral", "rid": rid})
    res = weekly.run_week("2026-11-23", ["AAA", "BAD", "CCC"])
    assert res["written"] == ["AAA", "CCC"] and "SEC down" in res["failed"]["BAD"]
    assert json.loads((tmp_path / "2026-11-23" / "CCC.json").read_text())["rid"] == "weekly__2026-11-23__CCC"
