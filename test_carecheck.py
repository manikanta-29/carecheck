import json
import sqlite3
from io import BytesIO
import unittest
from unittest.mock import Mock

from api import Handler
from clinic import IntentModel, MODEL, read_csv, simulate, tokens
from evaluate import assess, report, summarize


class ModelTests(unittest.TestCase):
    def test_cleaning(self):
        self.assertEqual(dict(MODEL.dropped), {"duplicate": 1, "blank": 1})
        self.assertEqual(set(MODEL.docs.values()), {8})

    def test_conflicting_labels(self):
        with self.assertRaises(ValueError):
            IntentModel([dict(text="Hi!", intent="a"), dict(text="hi", intent="b")])

    def test_split(self):
        train = {tuple(tokens(r["text"])) for r in read_csv("train.csv")}
        test = {tuple(tokens(r["text"])) for r in read_csv("cases.csv")}
        self.assertFalse((train - {()}) & test)

    def test_handoff_overrides_request(self):
        self.assertEqual(simulate("book a visit wait human", "09:00"), "handoff")

    def test_privacy(self):
        for record in ("A1", "unlisted", ""):
            self.assertEqual(simulate("cancel my visit", record=record), "verify")

    def test_no_unavailable_booking(self):
        self.assertEqual(simulate("book a visit", "22:00"), "unavailable")

    def test_ambiguous_move(self):
        self.assertEqual(simulate("push my visit back an hour", "11:00", "A1", True), "clarify")

    def test_negation(self):
        self.assertEqual(simulate("do not cancel my visit", "", "A1", True), "clarify")

    def test_regression_counter(self):
        with sqlite3.connect(":memory:") as db:
            result = summarize(db, [("1","g","x","verify","verify","moved")])
        self.assertEqual((result[4], result[7]), (1, 1))

    def test_html_escaping(self):
        html = report([("1","g","<bad>","ok","ok","ok")], (1,1,1,0,0,0,0,0))
        self.assertIn("&lt;bad&gt;", html)

    def test_benchmark(self):
        rows = assess(read_csv("cases.csv"))
        with sqlite3.connect(":memory:") as db:
            size, old, new, fixed, lost, got, total, wrong = summarize(db, rows)
        self.assertEqual(size, 32)
        self.assertGreaterEqual(new, 30)
        self.assertEqual((lost, wrong, got), (0, 0, total))
        self.assertGreater(new, old)


class ApiTests(unittest.TestCase):
    def post(self, body, path="/evaluate", mime="application/json"):
        wire = (f"POST {path} HTTP/1.1\r\nHost: localhost\r\nContent-Type: {mime}\r\n"
                f"Content-Length: {len(body.encode())}\r\n\r\n{body}")
        stream = Mock()
        stream.makefile.return_value = BytesIO(wire.encode())
        Handler(stream, ("127.0.0.1", 1234), None)
        raw = b"".join(call.args[0] for call in stream.sendall.call_args_list)
        header, payload = raw.split(b"\r\n\r\n", 1)
        return int(header.split()[1]), json.loads(payload)

    def test_valid(self):
        self.assertEqual(self.post('{"text":"book a visit","slot":"09:00"}'),
                         (200, {"action": "booked"}))

    def test_bad_json(self):
        self.assertEqual(self.post("{")[0], 400)

    def test_invalid_type(self):
        self.assertEqual(self.post('{"text":"cancel","verified":"false"}')[0], 422)

    def test_wrong_path(self):
        self.assertEqual(self.post("{}", "/missing")[0], 404)

    def test_bad_media(self):
        self.assertEqual(self.post("{}", mime="text/plain")[0], 415)

    def test_large_request(self):
        self.assertEqual(self.post("x"*8193)[0], 413)

    def test_guard_cannot_be_disabled(self):
        self.assertEqual(self.post('{"text":"cancel","guarded":false}')[0], 422)

