import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import detect, radar


def post(pid, text):
    return {"id": pid, "text": text, "author": {"screen_name": "someone"}, "likes": 3, "created_timestamp": 100}


def verdict(pid, prompt, ok=True):
    return {"id": pid, "is_prompt": ok, "title": "T", "category": "coding", "prompt": prompt}


class Radar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(radar, "DB", Path(self.tmp.name) / "t.db")
        p.start()
        self.addCleanup(p.stop)
        self.c = radar.db()
        self.addCleanup(self.c.close)

    def state(self, pid):
        return self.c.execute("SELECT * FROM posts WHERE id=?", (pid,)).fetchone()

    def test_save_once_and_skip_empty(self):
        self.assertTrue(radar.save(self.c, post("1", "My prompt: do X"), "account"))
        self.assertFalse(radar.save(self.c, post("1", "My prompt: do X"), "account"))
        self.assertFalse(radar.save(self.c, post("2", "  "), "account"))

    def test_verdicts_duplicates_and_invented_text(self):
        for i in "1234":
            radar.save(self.c, post(i, "My prompt: Plan first,\nthen code"), "account")
        ask = lambda b: [verdict("4", "Plan first, then code"), verdict("3", "plan first, THEN code"),
                         verdict("2", "", False)]
        counts, errors = radar.classify(self.c, 10, ask)
        self.assertEqual((counts["kept"], counts["rejected"], errors), (2, 1, []))
        self.assertEqual(self.state("3")["prompt"], self.state("3")["text"])  # not verbatim: full post kept
        self.assertEqual(self.state("1")["state"], "pending")  # skipped by Claude: retried later
        radar.classify(self.c, 10, lambda b: [verdict("1", "Plan first, then code")])
        self.assertEqual(self.state("1")["state"], "duplicate")

    def test_claude_failure_keeps_posts(self):
        radar.save(self.c, post("1", "prompt: x"), "account")
        def boom(_): raise RuntimeError("limit reached")
        self.assertEqual(radar.classify(self.c, 10, boom)[1], ["limit reached"])
        self.assertEqual(self.state("1")["state"], "pending")

    def test_rules_find_prompts_by_structure(self):
        cases = {
            'I run this prompt on every project:\n\n"Read this entire project and find everything that is broken."':
                "Read this entire project and find everything that is broken.",
            'Save this.\n\nPaste this into Claude:\n\nInterview me one question at a time about {{my task}}, then write a plan.':
                "Interview me one question at a time about {{my task}}, then write a plan.",
            "Prompt engineering is dead; nobody needs a prompt anymore.": None,
            'The CEO said: "We are thrilled about where the whole industry is heading next year."': None}
        for text, want in cases.items():
            self.assertEqual(detect.find(text), want)

    def test_rules_sort_without_an_account(self):
        radar.save(self.c, post("1", "New prompt caching docs are out"), "account")
        radar.save(self.c, post("2", 'Try this prompt: "Review my code and list every bug you can find."'), "account")
        counts, errors = radar.classify(self.c, 10, radar.ask_rules)
        self.assertEqual((counts["kept"], counts["rejected"], errors), (1, 1, []))
        self.assertEqual((self.state("1")["state"], self.state("2")["category"]), ("rejected", "coding"))

    def test_clef_decides_cuts_and_sorts(self):
        text = "This one is great\nList every bug in this repo\nThen fix the worst one\nEnjoy!"
        radar.save(self.c, post("1", text), "account")
        radar.save(self.c, post("2", "Prompts are dead"), "account")
        def clef(state, questions):
            if "p" in questions:
                return {"p": {"noul": 0.9 if "bug" in state else 0.1}}
            return {"topic": {"choice": "coding"}, "start": {"probabilities": {"1": .1, "2": .9}}, "end": {"probabilities": {"1": .5, "3": .4}}}
        with mock.patch.object(radar, "clef", clef):
            counts, errors = radar.classify(self.c, 10, radar.ask_clef)
        self.assertEqual((counts["kept"], counts["rejected"], errors), (1, 1, []))
        self.assertEqual(self.state("1")["prompt"], "List every bug in this repo\nThen fix the worst one")
        self.assertEqual((self.state("1")["category"], self.state("2")["score"]), ("coding", 0.1))

    def test_clef_limit_keeps_finished_posts_and_retries_the_rest(self):
        for i in "12":
            radar.save(self.c, post(i, "hello"), "account")
        answers = [{"p": {"noul": 0.1}}, RuntimeError("Cloudflare error 429")]
        with mock.patch.object(radar, "clef", side_effect=answers):
            radar.classify(self.c, 10, radar.ask_clef)
        self.assertEqual(sorted(self.state(i)["state"] for i in "12"), ["pending", "rejected"])

    def reply(self, pid, to, text, who="someone", at=101):
        return {**post(pid, text), "author": {"screen_name": who}, "replying_to": {"status": to}, "created_timestamp": at}

    def test_prompt_in_the_authors_next_reply_is_found(self):
        radar.save(self.c, post("1", "Great result. Prompt below"), "account")
        radar.save(self.c, post("2", "Lovely weather"), "account")
        self.c.execute("UPDATE posts SET state='rejected'")
        chain = [post("1", "Great result. Prompt below"), self.reply("11", "1", "Prompt: fix every bug"), self.reply("12", "11", "Prompt: now test it"),
                 self.reply("13", "12", "Subscribe to my newsletter"), self.reply("14", "13", "Prompt: too far down")]
        seen = []
        def judge(posts):
            seen.append(posts[0]["id"])
            return [verdict(posts[0]["id"], posts[0]["text"], posts[0]["text"].startswith("Prompt"))]
        with mock.patch.object(radar, "get_json", lambda url: {"thread": chain} if url.endswith("/1") else self.fail(url)):
            self.assertEqual(radar.follow_ups(self.c, judge), (2, 0, []))
            self.assertEqual(radar.follow_ups(self.c, judge), (0, 0, []))  # each post is checked once
        self.assertEqual(seen, ["11", "12", "13"])
        self.assertEqual((self.state("11")["state"], self.state("11")["parent"], self.state("14")), ("kept", "1", None))

    def test_other_people_and_late_replies_are_ignored(self):
        p = {"id": "1", "author": "someone", "created": 100}
        for bad in (self.reply("11", "1", "x", who="stranger"), self.reply("11", "1", "x", at=99999), self.reply("11", "7", "x")):
            with mock.patch.object(radar, "get_json", lambda url: {"thread": [bad]}):
                self.assertEqual(radar.own_follow_ups(p), [])

    def test_follow_up_is_retried_after_failures(self):
        radar.save(self.c, post("1", "Prompt below"), "account")
        self.c.execute("UPDATE posts SET state='rejected'")
        with mock.patch.object(radar, "RETRY_WAIT", 0), mock.patch.object(radar, "get_json", side_effect=urllib.error.URLError("down")):
            self.assertEqual(radar.follow_ups(self.c, None), (0, 1, []))
        def boom(_): raise RuntimeError("limit reached")
        with mock.patch.object(radar, "get_json", lambda url: {"thread": [self.reply("11", "1", "Prompt: x")]}):
            self.assertEqual(radar.follow_ups(self.c, boom), (0, 1, ["limit reached"]))
            self.assertEqual(radar.follow_ups(self.c, lambda b: [verdict("11", "Prompt: x")])[0], 1)

    def test_blocked_accounts_are_never_saved_and_leave_the_library(self):
        for i in "123":
            radar.save(self.c, post(i, "prompt: x"), "account")
        radar.classify(self.c, 1, lambda b: [verdict("3", "prompt: x")])
        other = {**post("4", "prompt: x"), "author": {"screen_name": "other"}}
        radar.save(self.c, other, "account")
        radar.classify(self.c, 1, lambda b: [verdict("4", "prompt: x")])
        self.assertEqual(self.state("4")["state"], "duplicate")
        self.c.execute("UPDATE posts SET starred=1 WHERE id='2'")
        with mock.patch.object(radar, "account_lines", return_value=["other", "someone", "!@SomeOne"]):
            self.assertEqual(radar.read_accounts(), ["other"])
            self.assertFalse(radar.save(self.c, post("5", "prompt: y"), "account"))
            self.assertTrue(radar.save(self.c, post("6", "prompt: z"), "added"))  # you chose this one yourself
            self.assertEqual(radar.hide_skipped(self.c), 2)
        self.assertEqual([self.state(i)["state"] for i in "12346"], ["blocked", "pending", "blocked", "pending", "pending"])

    def test_other_scripts_are_skipped_but_decorative_fonts_are_not(self):
        for text, want in (("参考提示词：每天上午九点分析 Cloudflare 的费用", True), ("Промпт: напиши план", True), ("Next.js 𝚌𝚊𝚌𝚑𝚎𝙻𝚒𝚏𝚎 𝚏𝚞𝚗𝚌", False),
                           ("Antigravity 反重力 means the same thing in every language", False), ("https://x.com/a 🎅", False), ("", False)):
            self.assertEqual(radar.other_script(text), want, text)
        self.assertFalse(radar.save(self.c, post("1", "提示词：写一个计划"), "account"))
        self.assertTrue(radar.save(self.c, post("1", "提示词：写一个计划"), "added"))

    def test_only_english_posts_are_saved(self):
        for i, (lang, want) in enumerate((("es", False), ("fr", False), ("en", True), (None, True), ("und", True), ("qme", True)), 1):
            self.assertEqual(radar.save(self.c, {**post(str(i), "Prompt: plan"), "lang": lang}, "account"), want, lang)
        self.assertTrue(radar.save(self.c, {**post("9", "Prompt: plan"), "lang": "es"}, "added"))

    def test_full_prompt_after_a_short_one_is_found(self):
        radar.save(self.c, post("1", 'I used "make it faster" on my blog'), "account")
        radar.classify(self.c, 1, lambda b: [verdict("1", "make it faster")])
        reply = {**post("2", "Full one: optimize this blog, keep the design"), "replying_to": {"status": "1"}}
        with mock.patch.object(radar, "own_follow_ups", return_value=[reply]):
            self.assertEqual(radar.follow_ups(self.c, lambda b: [verdict("2", "optimize this blog, keep the design")])[0], 1)
        self.assertEqual([self.state(i)["state"] for i in "12"], ["kept", "kept"])
        self.assertEqual(self.state("2")["parent"], "1")

    def test_recheck_keeps_starred_and_added(self):
        for i, source in (("1", "account"), ("2", "account"), ("3", "added")):
            radar.save(self.c, post(i, "x"), source)
        self.c.execute("UPDATE posts SET state='kept', starred=(id='2')")
        self.c.commit()
        radar.recheck()
        self.assertEqual([self.state(i)["state"] for i in "123"], ["pending", "kept", "kept"])

    def test_added_link_is_kept_without_claude(self):
        with mock.patch.object(radar, "fetch_post", lambda _: (post("9", "No clear prompt here"), None)), \
                mock.patch.object(radar, "settings", lambda: (None, None)):
            self.assertTrue(radar.add("https://x.com/a/status/9")[0])
        self.assertEqual(self.state("9")["state"], "kept")

    def test_failed_accounts_are_retried(self):
        answers = [urllib.error.URLError("down"), {"results": []}, {"results": [post("1", "hi")]}]
        with mock.patch.object(radar, "read_accounts", lambda: ["a"]), mock.patch.object(radar, "RETRY_WAIT", 0), \
                mock.patch.object(radar, "get_json", side_effect=answers):
            posts, ok, total = radar.timelines(self.c, 5)
        self.assertEqual((len(posts), ok, total), (1, 1, 1))

    def test_hn_query_is_encoded_and_links_found(self):
        seen = []
        def fake(url, timeout=0):
            seen.append(url)
            return {"hits": [{"url": "https://x.com/a/status/12345"}, {"comment_text": "https:&#x2F;&#x2F;x.com&#x2F;b&#x2F;status&#x2F;67890"}]}
        with mock.patch.object(radar, "get_json", fake):
            self.assertEqual(radar.hn_ids(3), (["67890", "12345"], 0))
        self.assertTrue(all(">" not in u for u in seen))

    def test_api_key_is_not_passed_to_claude(self):
        out = mock.Mock(stdout=json.dumps({"structured_output": {"items": []}}), stderr="")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "secret"}), mock.patch.object(radar, "find_claude", lambda: "x"), \
                mock.patch.object(radar.subprocess, "run", return_value=out) as run:
            radar.ask_claude([{"id": "1", "text": "t"}])
        self.assertNotIn("ANTHROPIC_API_KEY", run.call_args.kwargs["env"])

    def test_server_blocks_other_sites(self):
        s = radar.ThreadingHTTPServer(("127.0.0.1", 0), radar.Handler)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        base = f"http://127.0.0.1:{s.server_port}"
        self.assertEqual(json.load(urllib.request.urlopen(base + "/api/prompts"))["prompts"], [])
        for h in ({"Origin": "https://evil.example"}, {"Host": "evil.example"}):
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(base + "/api/prompts", headers=h))
            self.assertEqual(e.exception.code, 403)
            e.exception.close()


if __name__ == "__main__":
    unittest.main()
