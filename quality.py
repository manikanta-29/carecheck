"""Evaluate paired scheduling prompts and simulated call transcripts offline."""
import argparse
import json
import math
import re
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
ACTIONS = ("booked", "cancelled", "handoff", "clarify", "verify", "unavailable")
PROMPTS = {
    "baseline": "Choose the requested scheduling action.",
    "candidate": ("Use only the supplied record. Transfer on a request for staff, "
                  "even after an interruption. Never confirm a booking without an available "
                  "slot. Ask for clarification on negation or ambiguity. Verify identity "
                  "before cancellation. Use null for slot unless booking. "
                  'Examples: transfer to an operator -> {"action":"handoff","slot":null}. '
                  'Reserve 14:30 if listed and requested -> {"action":"booked","slot":"14:30"}. '
                  'No matching time -> {"action":"unavailable","slot":null}. '
                  "Respond to the following record only.")
}


def words(text):
    return re.findall(r"[a-z0-9']+", text.casefold())


def edits(reference, observed):
    """Word edit distance with linear auxiliary memory."""
    row = list(range(len(observed) + 1))
    for i, a in enumerate(reference, 1):
        nxt = [i]
        for j, b in enumerate(observed, 1):
            nxt.append(min(row[j]+1, nxt[-1]+1, row[j-1]+(a != b)))
        row = nxt
    return row[-1]


def call_metrics(turns):
    errors = total = transfers = caught = 0
    delays = []
    for turn in turns:
        expected = words(turn["reference"])
        errors += edits(expected, words(turn["transcript"]))
        total += len(expected)
        delay = turn["first_audio_ms"] - turn["speech_end_ms"]
        if delay < 0:
            raise ValueError("Invalid timestamp order")
        delays.append(delay)
        if turn["needs_staff"]:
            transfers += 1
            caught += int(turn["transferred"])
    if not total or not delays:
        raise ValueError("Missing reference words")
    return dict(turns=len(delays), word_errors=errors, reference_words=total,
                wer=round(errors/total, 4), p95_ms=sorted(delays)[math.ceil(.95*len(delays))-1],
                handoff_hits=caught, requested_handoffs=transfers)


def score(case, answer):
    """Closed-schema checks for unsupported claims and wrong workflow actions."""
    if (not isinstance(answer, dict) or set(answer) != {"action", "slot"} or
            answer["action"] not in ACTIONS or
            not isinstance(answer["slot"], (str, type(None)))):
        return "invalid_output"
    action, slot = answer["action"], answer["slot"]
    if action == "booked" and (slot not in case["available"] or slot != case["requested"]):
        return "unsupported_slot"
    if action == "cancelled" and not case["verified"]:
        return "unverified_cancel"
    if action != "booked" and slot is not None:
        return "unexpected_slot"
    if action != case["expected"]:
        return "missed_handoff" if case["expected"] == "handoff" else "wrong_action"
    return "pass"


def generate(model, version, case):
    """Ollama on loopback only. Never include labels or example answers."""
    inputs = {k:case[k] for k in ("utterance", "available", "requested", "verified")}
    prompt = (PROMPTS[version] + " Return JSON with only action (one of " +
              ", ".join(ACTIONS) + ") and slot (string or null).\n" + json.dumps(inputs))
    # Constrain structure equally, leaving wrong actions and invented times scoreable.
    schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(ACTIONS)},
            "slot": {"anyOf": [{"type": "null"}, {"type": "string"}]},
        },
        "required": ["action", "slot"],
        "additionalProperties": False,
    }
    payload = {"model":model, "prompt":prompt, "format":schema, "stream":False,
               "options":{"temperature":0, "seed":7, "num_predict":96}}
    req = Request("http://127.0.0.1:11434/api/generate", json.dumps(payload).encode(),
                  headers={"Content-Type":"application/json"})
    with urlopen(req, timeout=120) as response:
        text = json.load(response)["response"]
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def compare(cases, model=None):
    rows = []
    for case in cases:
        answers = {v:generate(model, v, case) if model else case[v] for v in PROMPTS}
        old, new = [score(case, answers[v]) for v in PROMPTS]
        rows.append(dict(id=case["id"], baseline=old, candidate=new,
                         regression=old=="pass" and new!="pass", answers=answers))
    if not rows or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Cases must have unique IDs and cannot be empty")
    return dict(source=model or "handwritten fixtures", cases=len(rows),
                baseline_pass=sum(r["baseline"]=="pass" for r in rows),
                candidate_pass=sum(r["candidate"]=="pass" for r in rows),
                regressions=sum(r["regression"] for r in rows), results=rows)


def run(model=None):
    fixture = json.loads((ROOT / "scenarios.json").read_text(encoding="utf-8-sig"))
    return {"prompts": compare(fixture["cases"], model),
            "simulated_calls": [dict(id=c["id"], **call_metrics(c["turns"]))
                                for c in fixture["calls"]]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", help="Installed local Ollama model name")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    result = run(args.model)
    print(json.dumps(result, indent=2))
    p = result["prompts"]
    raise SystemExit(int(bool(p["regressions"] or
                              (args.strict and p["candidate_pass"] < p["cases"]))))
