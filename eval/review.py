#!/usr/bin/env python3
"""Yes/No page for the posts the two models could not settle: python3 eval/review.py, then open http://127.0.0.1:8766

Shows every post where Opus and Sonnet disagree or are unsure, every post they both called a prompt, and a few they both rejected.
The page never says which is which. Answers are saved to ~/.prompt-radar/eval/gold_you.json after every click.

"review.py short" shows only the posts listed in second_look.json and saves to gold_second.json, leaving the first answers alone.
"""
import hashlib, json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]
import label, radar

PORT = 8766
PAGE = Path(__file__).resolve().parent / "review.html"
SHORT = sys.argv[1:] == ["short"]
CHECKS = 15  # posts both models rejected that are mixed in
LOCK = threading.Lock()  # so two quick clicks cannot overwrite each other's answer


def order(i):
    return hashlib.md5(i.encode()).hexdigest()


def queue(posts, a, b):
    """IDs to review, in a fixed shuffled order."""
    off = radar.blocked()
    both = [i for i in posts if i in a and i in b and posts[i]["author"].lower() not in off and not radar.other_script(posts[i]["text"])]
    disputed = [i for i in both if a[i]["verdict"] != b[i]["verdict"] or a[i]["verdict"] == "unsure"]
    yes, no = (sorted((i for i in both if a[i]["verdict"] == b[i]["verdict"] == v), key=order) for v in ("yes", "no"))
    return sorted(disputed + yes + no[:CHECKS], key=lambda i: order("q" + i))


def answers():
    return "gold_second.json" if SHORT else "gold_you.json"


class Handler(BaseHTTPRequestHandler):
    timeout = 10  # drop connections the browser opens and never uses

    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def local(self):
        """Refuse requests that other websites try to send to this local server."""
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        good = host.split(":")[0] in ("127.0.0.1", "localhost") and origin in (None, f"http://{host}")
        if not good:
            self.reply(403, {"message": "Forbidden"})
        return good

    def do_GET(self):
        if not self.local():
            return
        if self.path == "/":
            return self.reply(200, PAGE.read_bytes(), "text/html")
        if self.path == "/api/queue":
            with LOCK:
                posts, mine = label.load("posts.json"), label.load(answers())
            ids = [i for i in label.load("second_look.json") if i in posts] if SHORT else queue(
                posts, label.load("gold_opus.json"), label.load("gold_sonnet.json"))
            off = radar.blocked()
            # Answered posts come first, behind the Back button, so everything ahead is new.
            ids = [i for i in mine if i in posts and posts[i]["author"].lower() not in off] + [i for i in ids if i not in mine]
            return self.reply(200, [{"id": i, "author": posts[i]["author"], "text": posts[i]["text"], "answer": mine.get(i)} for i in ids])
        self.reply(404, {"message": "Not found"})

    def do_POST(self):
        if not self.local():
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if self.path != "/api/answer" or size > 1000 or self.headers.get("Content-Type") != "application/json":
                raise ValueError
            body = json.loads(self.rfile.read(size))
            if body["id"] not in label.load("posts.json") or body["answer"] not in ("yes", "no", "unsure", None):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"message": "Bad request"})
        with LOCK:
            mine = label.load(answers())
            mine.pop(body["id"], None)
            if body["answer"]:
                mine[body["id"]] = body["answer"]
            label.save(answers(), mine)
        self.reply(200, {"ok": True})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Review page: http://127.0.0.1:{PORT}  (Ctrl+C to stop)", flush=True)
    try:
        # One thread per connection: browsers open idle ones, and a single thread would freeze on them.
        ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
