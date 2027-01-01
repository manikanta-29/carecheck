import os
import unittest
from io import BytesIO
from unittest.mock import Mock, patch
import json

from api import Handler
from quality import call_metrics, compare, edits, generate, run, score


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.case = dict(id="test", utterance="cancel", verified=False,
                         requested=None, available=[], expected="verify",
                         baseline=dict(action="verify", slot=None),
                         candidate=dict(action="cancelled", slot=None))

    def test_detect_regression(self):
        r = compare([self.case])
        self.assertEqual(r["regressions"], 1)
        self.assertEqual(r["results"][0]["candidate"], "unverified_cancel")

    def test_hallucinated_slot(self):
        self.assertEqual(score(self.case, dict(action="booked",slot="23:59")), "unsupported_slot")

    def test_malformed_output(self):
        for a in [None, "not JSON", {"action":"verify"}, {"action":"verify","slot":None,"foo":1}]:
            self.assertEqual(score(self.case, a), "invalid_output")

    def test_label_leakage(self):
        with patch("quality.urlopen") as http:
            response = http.return_value.__enter__.return_value
            response.read.return_value = b'{"response":"{}"}'
            generate("demo","baseline",self.case)
            text = json.loads(http.call_args.args[0].data)["prompt"]
            for key in ('"expected"', '"baseline"', '"candidate"'):
                self.assertNotIn(key,text)

    def test_replay(self):
        result = run()["prompts"]
        self.assertEqual((result["cases"],result["baseline_pass"],result["candidate_pass"]), (8,4,8))

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            compare([self.case,self.case])


class CallTests(unittest.TestCase):
    def test_edits(self):
        for a,b in [("a","b"),("a b","a"),("a","a b")]:
            self.assertEqual(edits(a.split(),b.split()),1)

    def test_invalid_times(self):
        with self.assertRaises(ValueError):
            call_metrics([dict(reference="hi", transcript="hi", first_audio_ms=1, speech_end_ms=2)])

    def test_handoff_and_delay(self):
        a,b = run()["simulated_calls"]
        self.assertEqual((a["handoff_hits"],b["handoff_hits"],b["p95_ms"]), (1,0,1350))
        self.assertAlmostEqual(b["wer"],2/14,places=4)


class FHIRTests(unittest.TestCase):
    def request(self, token="demo", auth="demo", record="A1"):
        stream = Mock()
        req = (f"GET /fhir/Appointment/{record} HTTP/1.1\r\nHost: localhost\r\n"
               f"Authorization: Bearer {auth}\r\n\r\n")
        stream.makefile.return_value = BytesIO(req.encode())
        with patch.dict(os.environ, CARECHECK_TOKEN=token):
            Handler(stream, ("127.0.0.1", 2222), None)
        header,payload = b"".join(c.args[0] for c in stream.sendall.call_args_list).split(b"\r\n\r\n")
        self.assertIn(b"application/fhir+json",header)
        return int(header.split()[1]), json.loads(payload)

    def test_disabled(self):
        self.assertEqual(self.request(token="")[0],503)

    def test_unauthorized(self):
        for record in ["A1","missing"]:
            status, data = self.request(auth="wrong", record=record)
            self.assertEqual((status,data["resourceType"]), (401,"OperationOutcome"))
            self.assertNotIn("participant",data)

    def test_not_found(self):
        self.assertEqual(self.request(record="missing")[0],404)

    def test_success(self):
        status, data = self.request()
        self.assertEqual((status,data["status"],data["resourceType"]), (200,"booked","Appointment"))
        self.assertLess(data["start"],data["end"])
