import json, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import HTTPServer
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import label, review


def v(x):
    return {"verdict": x, "why": ""}


class Review(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(label, "DATA", Path(self.tmp.name))
        p.start()
        self.addCleanup(p.stop)
        label.save("posts.json", {i: {"author": "a", "text": "post " + i} for i in "12345"})
        label.save("gold_opus.json", {"1": v("yes"), "2": v("unsure"), "3": v("yes"), "4": v("no")})
        label.save("gold_sonnet.json", {"1": v("no"), "2": v("unsure"), "3": v("yes"), "4": v("no")})
        s = HTTPServer(("127.0.0.1", 0), review.Handler)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.base = f"http://127.0.0.1:{s.server_port}"

    def call(self, path, body=None, **headers):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json", **headers})
        with urllib.request.urlopen(r) as f:
            return json.load(f)

    def test_queue_has_disputes_all_yes_and_some_no(self):
        q = self.call("/api/queue")
        with mock.patch.object(review, "CHECKS", 0):
            self.assertEqual(sorted(p["id"] for p in self.call("/api/queue")), ["1", "2", "3"])
        self.assertEqual(sorted(p["id"] for p in q), ["1", "2", "3", "4"])  # 5 is not labelled by both yet
        self.assertEqual(set(q[0]), {"id", "author", "text", "answer"})

    def test_answers_are_saved_changed_and_checked(self):
        self.call("/api/answer", {"id": "1", "answer": "yes"})
        self.call("/api/answer", {"id": "1", "answer": "no"})
        self.assertEqual(label.load("gold_you.json"), {"1": "no"})
        for bad in ({"id": "99", "answer": "yes"}, {"id": "1", "answer": "maybe"}):
            with self.assertRaises(urllib.error.HTTPError) as e:
                self.call("/api/answer", bad)
            e.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.call("/api/answer", {"id": "1", "answer": "yes"}, Origin="https://evil.example")
        self.assertEqual(e.exception.code, 403)
        e.exception.close()
        self.assertEqual(label.load("gold_you.json"), {"1": "no"})


if __name__ == "__main__":
    unittest.main()
