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
    monkeypatch.setattr(weekly.agent, "run", lambda meta, items, rid, backend, api_key=None: {"call": "Neutral", "rid": rid, "key": api_key})
    seen = []
    res = weekly.run_week("2026-11-23", ["AAA", "BAD", "CCC"], api_key="sk-test", workers=3,
                          on_done=lambda t, err: seen.append((t, err is None)))
    assert sorted(res["written"]) == ["AAA", "CCC"] and "SEC down" in res["failed"]["BAD"]
    assert sorted(seen) == [("AAA", True), ("BAD", False), ("CCC", True)]
    written = json.loads((tmp_path / "2026-11-23" / "CCC.json").read_text())
    assert written["rid"] == "weekly__2026-11-23__CCC" and written["key"] == "sk-test"
