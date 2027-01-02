#!/usr/bin/env python3
"""Yes/No page for the posts the two models could not settle: python3 eval/review.py, then open http://127.0.0.1:8766

Shows every post where Opus and Sonnet disagree or are unsure, mixed with 30 they agreed on, as a check on them.
The page never says which is which. Answers are saved to ~/.prompt-radar/eval/gold_you.json after every click.
"""
import hashlib, json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import label

PORT = 8766
PAGE = Path(__file__).resolve().parent / "review.html"
CHECKS = 15  # agreed posts of each kind that are mixed in


def order(i):
    return hashlib.md5(i.encode()).hexdigest()


def queue(posts, a, b):
    """IDs to review, in a fixed shuffled order."""
    both = [i for i in posts if i in a and i in b]
    disputed = [i for i in both if a[i]["verdict"] != b[i]["verdict"] or a[i]["verdict"] == "unsure"]
    agreed = {v: sorted((i for i in both if a[i]["verdict"] == b[i]["verdict"] == v), key=order)[:CHECKS] for v in ("yes", "no")}
    return sorted(disputed + agreed["yes"] + agreed["no"], key=lambda i: order("q" + i))


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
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
            posts, mine = label.load("posts.json"), label.load("gold_you.json")
            ids = queue(posts, label.load("gold_opus.json"), label.load("gold_sonnet.json"))
            ids = [i for i in mine if i in posts and i not in ids] + ids  # answered posts never disappear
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
        mine = label.load("gold_you.json")
        mine.pop(body["id"], None)
        if body["answer"]:
            mine[body["id"]] = body["answer"]
        label.save("gold_you.json", mine)
        self.reply(200, {"ok": True})

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"Review page: http://127.0.0.1:{PORT}  (Ctrl+C to stop)", flush=True)
    try:
        # One request at a time, so two quick clicks cannot overwrite each other's answer.
        HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
