"""Local-only tests. No external network calls and no real credentials."""

import http.client
import io
import json
import threading
import unittest
import zipfile
from unittest.mock import patch

from yangsheng.analysis import demo, run
from yangsheng.data import DataError
from yangsheng.review import evidence, prompt, read_notes, review
from yangsheng.server import Studio

ROW = {"id": "A", "units": 32, "shares": [0.68, 0.11, 0.21]}
CONTENT = dict(
    notes=[
        dict(
            id="A",
            reading="The shared component is prominent.",
            check="Compare the background estimates.",
        )
    ]
)


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.test_value = "temporary-test-value"
        self.request = dict(
            engine="test-engine",
            provider="deepseek",
            focus="persistence",
            consent=True,
            key=self.test_value,
        )

    def reply(self, conn, code=200, body=None):
        resp = conn.return_value.getresponse.return_value
        resp.status = code
        resp.read.return_value = json.dumps(
            {"choices": [{"message": {"content": json.dumps(body or CONTENT)}}]}
        ).encode()

    @patch("http.client.HTTPSConnection")
    def test_remote_payload(self, conn):
        self.reply(conn)
        self.assertEqual(review(self.request, [ROW]), CONTENT)
        c = conn.return_value.request.call_args
        self.assertEqual(c.args, ("POST", "/chat/completions"))
        self.assertNotIn(self.test_value, str(c.kwargs["body"]))
        self.assertEqual(json.loads(c.kwargs["body"])["messages"], prompt([ROW], "persistence"))
        self.assertEqual(c.kwargs["headers"]["Authorization"], "Bearer " + self.test_value)
        self.assertEqual(conn.call_args.args[0], "api.deepseek.com")
        self.assertTrue(conn.return_value.close.called)

    @patch("http.client.HTTPSConnection")
    def test_no_connection_without_consent(self, conn):
        for d in [
            dict(consent=False),
            dict(consent=0),
            dict(key=""),
            dict(provider="other"),
            dict(engine="test\ntext"),
        ]:
            self.assertRaises(DataError, review, {**self.request, **d}, [ROW])
        self.assertFalse(conn.called)

    @patch("http.client.HTTPSConnection")
    def test_provider_errors(self, conn):
        for status in [301, 401, 403, 429, 500]:
            self.reply(conn, status)
            with self.assertRaises(DataError) as e:
                review({**self.request, "provider": "openai"}, [ROW])
            self.assertNotIn(self.test_value, str(e.exception))
        self.assertEqual(conn.return_value.request.call_count, 5)

    @patch("http.client.HTTPConnection")
    def test_local_only(self, conn):
        for p in ["ollama", "studio"]:
            self.assertRaises(DataError, review, {**self.request, "provider": p}, [ROW])
            self.reply(conn)
            self.assertEqual(review({**self.request, "provider": p, "key": ""}, [ROW]), CONTENT)
            self.assertEqual(conn.call_args.args[0], "127.0.0.1")
            self.assertNotIn("Authorization", conn.return_value.request.call_args.kwargs["headers"])

    @patch("http.client.HTTPSConnection")
    def test_secret_echo_blocked(self, conn):
        self.reply(
            conn, body=dict(notes=[dict(id="A", reading=self.test_value, check="Do not share.")])
        )
        self.assertRaises(DataError, review, self.request, [ROW])

    def test_unsupported_external_evidence(self):
        self.assertRaises(DataError, prompt, [], "transfer")
        self.assertRaises(DataError, prompt, [ROW], "other")

    def test_notes_must_link(self):
        for item in [
            "unstructured",
            "{}",
            "[]",
            json.dumps(dict(notes=[dict(id="X", reading="Test", check="Check")])),
            json.dumps(dict(notes=[dict(id="A", reading="Data 45%", check="Check")])),
            json.dumps(dict(notes=[dict(id="A", reading="<div>Figure</div>", check="Check")])),
        ]:
            self.assertRaises(DataError, read_notes, item, [ROW])
        self.assertEqual(
            read_notes("```json\n" + json.dumps(CONTENT) + "\n```", [ROW]), CONTENT["notes"]
        )

    def test_evidence_has_no_study_strings(self):
        j = demo()
        j["settings"].update(repeats=49, permutations=19, cycles=1)
        result = run(j)
        body = json.dumps(evidence(result))
        for literal in (
            "Aster",
            "Protein",
            "U00",
            "Example",
            "Background",
            "Peptide",
            "Independent",
            "alternate readout",
        ):
            self.assertNotIn(literal, body)
        self.assertNotIn("hash", body)

    def test_small_cohorts_omitted(self):
        r = dict(transfer=[dict(metrics=[dict(n=7)], cohort="too small")])
        self.assertFalse(evidence(r))


class SessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = Studio()
        cls.t = threading.Thread(target=cls.s.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls):
        cls.s.shutdown()
        cls.s.server_close()
        cls.t.join(timeout=3)

    def call(self, path, body=None, method="POST", **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.s.server_port, timeout=20)
        h = {"Origin": self.s.origin, "X-Studio": self.s.token, "Content-Type": "application/json"}
        h.update(headers)
        conn.request(
            method, path, body=json.dumps(body if body is not None else {}).encode(), headers=h
        )
        res = conn.getresponse()
        raw = res.read()
        conn.close()
        return res, raw

    def test_static(self):
        for path in ["/", "/app.css", "/app.js", "/logo.svg"]:
            r, raw = self.call(path, method="GET")
            self.assertEqual(r.status, 200)
            self.assertGreater(len(raw), 90)
            self.assertNotIn(self.s.token.encode(), raw)
            self.assertEqual(r.getheader("Cache-Control"), "no-store")
            self.assertIn("connect-src 'self'", r.getheader("Content-Security-Policy"))

    def test_origin_and_instance_requirements(self):
        for headers in [
            {"Host": "invalid.local"},
            {"Origin": "https://example.org"},
            {"X-Studio": "invalid"},
            {"Content-Type": "text/plain"},
        ]:
            self.assertEqual(self.call("/demo", **headers)[0].status, 403)

    def test_early_rejection_is_readable(self):
        for size in (0, 128, 16384, 49152):
            res, body = self.call("/demo", {"note": "X" * size}, Origin="https://example.org")
            self.assertEqual(res.status, 403)
            self.assertIn("error", json.loads(body))

    def test_unrecognized_route(self):
        self.assertEqual(self.call("/unknown")[0].status, 404)
        self.assertEqual(self.call("/unknown", method="GET")[0].status, 404)

    def test_compute_cache(self):
        code, body = self.call("/demo")
        j = json.loads(body)
        j["settings"].update(repeats=49, cycles=1, permutations=19)
        self.assertEqual(self.call("/inspect", j)[0].status, 200)
        res, body = self.call("/run", j)
        self.assertEqual(res.status, 200)
        run_id = json.loads(body)["id"]
        handle = dict(id=run_id)
        self.assertEqual(self.call("/report", dict(id="outdated"))[0].status, 422)
        self.assertIn(b"Yangsheng", self.call("/report", handle)[1])
        self.assertIn(b"aggregate", self.call("/preview", {**handle, "focus": "transfer"})[1])
        res, data = self.call("/bundle", handle)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            self.assertIsNone(z.testzip())
        self.assertEqual(self.call("/clear")[0].status, 200)
        self.assertEqual(self.call("/bundle", handle)[0].status, 422)

    def test_invalid_table(self):
        res, body = self.call("/inspect", dict(response="confidential,entry\n1,2"))
        self.assertEqual(res.status, 422)
        self.assertNotIn(b"confidential", body)

    def test_busy_requests(self):
        with self.s.busy:
            self.assertEqual(self.call("/clear")[0].status, 409)
            self.assertEqual(self.call("/pulse")[0].status, 200)


if __name__ == "__main__":
    unittest.main()
