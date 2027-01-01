import unittest
from quality import run
from speech_lab import CASES
from release_gate import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.model = run()
        self.model["prompts"]["source"] = "unit-test-double"
        self.audio = dict(cases=[dict(voice=v, reference=t, transcript=t, expected=a,
                                      action=a, text_action=a, processing_ms=20)
                                 for v in ("en-us", "en-gb") for t, a in CASES])

    def test_passing_suite_requires_human_review(self):
        self.assertEqual(review(self.model, self.audio)["decision"], "REVIEW")

    def test_handoff_loss_overrules_aggregate(self):
        self.audio["cases"][-1]["action"] = "clarify"
        self.audio["cases"][3]["action"] = "book"
        result = review(self.model, self.audio)
        self.assertEqual(result["decision"], "HOLD")
        self.assertIn("missed_handoff", [r["reason"] for r in result["reasons"]])

    def test_recompute_from_answers(self):
        self.model["prompts"]["results"][0]["answers"]["candidate"] = {}
        self.assertEqual(review(self.model, self.audio)["decision"], "HOLD")

    def test_missing_voice(self):
        self.audio["cases"].pop()
        with self.assertRaises(ValueError):
            review(self.model, self.audio)

    def test_reject_fixture(self):
        with self.assertRaises(ValueError):
            review(run(), self.audio)
