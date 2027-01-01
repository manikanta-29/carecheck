"""Offline decision on paired model and speech artifacts. Exit 1 means hold."""
from collections import Counter
import json
import sys
from pathlib import Path
from quality import ROOT, score
from speech_lab import CASES, summarize


def review(model, speech):
    cases = json.loads((ROOT / "scenarios.json").read_text(encoding="utf-8-sig"))["cases"]
    prompts = model["prompts"]
    results = prompts["results"]
    if not prompts["source"] or prompts["source"] == "handwritten fixtures":
        raise ValueError("Supply model observations")
    if Counter(r["id"] for r in results) != Counter(c["id"] for c in cases):
        raise ValueError("Incomplete or duplicate prompt cases")
    answers = {r["id"]: r["answers"] for r in results}
    reasons = []
    for c in cases:
        pair = answers[c["id"]]
        old, new = (score(c, pair[key]) for key in ("baseline", "candidate"))
        if new != "pass":
            reasons.append(dict(case=c["id"], reason=new, regression=old == "pass"))
    rows = speech["cases"]
    expected = Counter((v, t, a) for v in ("en-us", "en-gb") for t, a in CASES)
    if Counter((r["voice"], r["reference"], r["expected"]) for r in rows) != expected:
        raise ValueError("Speech suite mismatch")
    for r in rows:
        if r["expected"] != r["action"]:
            reasons.append(dict(voice=r["voice"], reference=r["reference"],
                                reason="missed_handoff" if r["expected"] == "handoff" else "routing_error"))
    return dict(decision="HOLD" if reasons else "REVIEW", reasons=reasons, speech=summarize(rows))


if __name__ == "__main__":
    model, speech = (json.loads(Path(p).read_text(encoding="utf-8-sig")) for p in sys.argv[1:])
    report = review(model, speech)
    print(json.dumps(report, indent=2))
    sys.exit(int(report["decision"] == "HOLD"))
