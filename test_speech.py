import unittest
from unittest.mock import Mock
from speech_lab import replay, summarize


class SpeechTests(unittest.TestCase):
    def test_silence_and_final_short_frame(self):
        decoder = Mock()
        decoder.hyp.return_value = None
        self.assertEqual(replay(decoder, bytes(642))[:2], ("", "clarify"))
        self.assertEqual(decoder.process_raw.call_count, 2)
        decoder.end_utt.assert_called_once()

    def test_missing_negation_and_handoff(self):
        rows = [dict(reference="do not book", transcript="do book", text_action="clarify",
                     expected="clarify", action="book", processing_ms=17),
                dict(reference="staff", transcript="staff", text_action="handoff",
                     expected="handoff", action="handoff", processing_ms=5)]
        data = summarize(rows)
        self.assertEqual(data["wer"], .25)
        self.assertEqual(data["lost_after_asr"], 1)
        self.assertEqual(data["handoff_hits"], 1)
        self.assertEqual(data["p95_processing_ms"], 17)

    def test_empty_suite(self):
        with self.assertRaises(ValueError):
            summarize([])
