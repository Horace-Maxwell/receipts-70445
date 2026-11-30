"""Operator tool for the isolated relay used in the final test (CRITERIA-FINAL.md, "How the runs are made").

  python -m eval.relay_isolated prepare --tag final --out /some/folder/outside/the/repo
      copies every unanswered relay/requests/<tag>__*.md into <out>/requests/
  python -m eval.relay_isolated collect --tag final --out <out> --transcripts <dir of subagent .jsonl files>
      for each answer in <out>/responses/, reads the subagent's transcript and accepts the answer only if the
      subagent made exactly two tool calls: Read of its own request file, then Write of its own answer file.
      Accepted answers are copied to relay/responses/; every decision is appended to results/<tag>/relay_log.jsonl.
      Rejected answers are deleted from <out>/responses/ so they are asked again.
"""
import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

from receipts.config import RELAY_DIR, RESULTS_DIR


def prepare(tag, out):
    (out / "requests").mkdir(parents=True, exist_ok=True)
    (out / "responses").mkdir(parents=True, exist_ok=True)
    n = 0
    for req in sorted((RELAY_DIR / "requests").glob(f"{tag}__*.md")):
        if (RELAY_DIR / "responses" / (req.stem + ".json")).exists():
            continue
        shutil.copy(req, out / "requests" / req.name)
        n += 1
    print(f"{n} requests copied to {out / 'requests'}")


def _calls(transcript):
    calls, agent = [], None
    for line in transcript.read_text().splitlines():
        d = json.loads(line)
        agent = agent or d.get("agentId")
        if d.get("type") != "assistant":
            continue
        for c in d.get("message", {}).get("content", []):
            if isinstance(c, dict) and c.get("type") == "tool_use" and c["name"] != "SubagentHandback":
                calls.append((c["name"], (c.get("input") or {}).get("file_path")))
    return calls


def collect(tag, out, transcripts):
    by_request = {}
    for t in Path(transcripts).glob("agent-*.jsonl"):
        calls = _calls(t)
        if calls and calls[0][0] == "Read" and calls[0][1] and Path(calls[0][1]).parent == out / "requests":
            by_request.setdefault(Path(calls[0][1]).stem, []).append((t, calls))
    log = RESULTS_DIR / tag / "relay_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    ok = bad = 0
    for resp in sorted((out / "responses").glob(f"{tag}__*.json")):
        rid = resp.stem
        if (RELAY_DIR / "responses" / resp.name).exists():
            continue
        runs = by_request.get(rid, [])
        # the transcript that wrote this answer
        mine = [(t, c) for t, c in runs if any(n == "Write" and p and Path(p) == resp for n, p in c)]
        t, calls = mine[-1] if mine else (None, [])
        expected = [("Read", str(out / "requests" / f"{rid}.md")), ("Write", str(resp))]
        accepted = [(n, str(Path(p)) if p else p) for n, p in calls] == expected
        entry = {"request": rid, "accepted": accepted, "tool_calls": [n for n, _ in calls],
                 "transcript": t.name if t else None, "checked": datetime.now().isoformat(timespec="seconds")}
        with open(log, "a") as f:
            f.write(json.dumps(entry) + "\n")
        if accepted:
            shutil.copy(resp, RELAY_DIR / "responses" / resp.name)
            ok += 1
        else:
            resp.unlink()
            bad += 1
            print("REJECTED", rid, entry["tool_calls"])
    print(f"accepted {ok}, rejected {bad}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["prepare", "collect"])
    ap.add_argument("--tag", default="final")
    ap.add_argument("--out", required=True)
    ap.add_argument("--transcripts")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    if a.step == "prepare":
        prepare(a.tag, out)
    else:
        collect(a.tag, out, a.transcripts)


if __name__ == "__main__":
    main()
