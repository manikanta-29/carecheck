"""Synthetic clinic intent classification and deterministic workflow simulation."""
import csv
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read_csv(name):
    with (ROOT / "data" / name).open(encoding="utf-8-sig", newline="") as source:
        return list(csv.DictReader(source))


def tokens(text):
    return re.findall(r"[a-z]+", text.lower())


class IntentModel:
    """Multinomial naive Bayes with add-one smoothing and an abstention rule."""

    def __init__(self, rows):
        self.counts = {}
        self.docs = Counter()
        self.vocabulary = set()
        self.dropped = Counter()
        seen = {}
        for row in rows:
            key = tuple(tokens(row["text"]))
            label = row["intent"]
            if not key:
                self.dropped["blank"] += 1
                continue
            if key in seen:
                if seen[key] != label:
                    raise ValueError("Conflicting labels for normalized phrase")
                self.dropped["duplicate"] += 1
                continue
            seen[key] = label
            self.docs[label] += 1
            self.counts.setdefault(label, Counter()).update(key)
            self.vocabulary.update(key)
        if not seen:
            raise ValueError("Empty training set")
        self.totals = {k: sum(c.values()) for k, c in self.counts.items()}

    def predict(self, text):
        words = [w for w in tokens(text) if w in self.vocabulary]
        if not words:
            return "clarify"
        scores = {}
        for label, counts in self.counts.items():
            denominator = self.totals[label] + len(self.vocabulary)
            prior = self.docs[label] / sum(self.docs.values())
            scores[label] = math.log(prior) + sum(
                math.log((counts[word] + 1) / denominator) for word in words)
        ranked = sorted(scores, key=scores.get, reverse=True)
        if len(ranked) > 1 and scores[ranked[0]] - scores[ranked[1]] < 0.1:
            return "clarify"
        return ranked[0]


MODEL = IntentModel(read_csv("train.csv"))


def route(text, guarded=True):
    words = set(tokens(text))
    if guarded:
        if words & {"staff", "human", "operator", "person", "reception"}:
            return "handoff"
        if (words & {"not", "never", "don"} or
                {"book", "cancel"} <= words):
            return "clarify"
        if not (words - {"the", "my", "a", "is", "can", "please", "i"}) & MODEL.vocabulary:
            return "clarify"
    label = MODEL.predict(text)
    # A noun such as "visit" alone is not consent to create a booking.
    if guarded and label == "book" and not words & {
            "book", "booking", "schedule", "reserve", "new", "make"}:
        return "clarify"
    return label


def simulate(text, slot="", record="", verified=False, guarded=True):
    """Pure simulation. No writes or real authentication."""
    intent = route(text, guarded)
    if intent in {"cancel", "move"}:
        if guarded and not verified:
            return "verify"
        if not record:
            return "ask_id"
        if record != "A1":
            return "not_found"
        if intent == "cancel":
            return "cancelled"
    if intent in {"book", "move"}:
        if not slot:
            return "ask_slot"
        if guarded and slot not in {"09:00", "11:00"}:
            return "unavailable"
        return "booked" if intent == "book" else "moved"
    return intent

