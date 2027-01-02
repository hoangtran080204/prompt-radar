import json, socket, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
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
        s = ThreadingHTTPServer(("127.0.0.1", 0), review.Handler)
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

    def test_idle_browser_connection_does_not_freeze_the_page(self):
        with socket.create_connection(("127.0.0.1", int(self.base.rsplit(":", 1)[1]))):
            r = urllib.request.Request(self.base + "/api/answer", b'{"id": "1", "answer": "yes"}', {"Content-Type": "application/json"})
            with urllib.request.urlopen(r, timeout=3) as f:
                self.assertEqual(json.load(f), {"ok": True})

    def test_second_look_is_separate_from_the_first_answers(self):
        label.save("second_look.json", ["4", "2"])
        label.save("gold_you.json", {"4": "yes"})
        with mock.patch.object(review, "SHORT", True):
            self.assertEqual([(p["id"], p["answer"]) for p in self.call("/api/queue")], [("4", None), ("2", None)])
            self.call("/api/answer", {"id": "4", "answer": "no"})
        self.assertEqual((label.load("gold_you.json"), label.load("gold_second.json")), ({"4": "yes"}, {"4": "no"}))

    def test_answered_posts_come_first_and_blocked_accounts_are_left_out(self):
        last = self.call("/api/queue")[-1]["id"]
        self.call("/api/answer", {"id": last, "answer": "yes"})
        self.assertEqual([p["id"] for p in self.call("/api/queue") if p["answer"]], [last])
        self.assertEqual(self.call("/api/queue")[0]["id"], last)
        with mock.patch.object(review.radar, "blocked", return_value={"a"}):
            self.assertEqual(self.call("/api/queue"), [])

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
