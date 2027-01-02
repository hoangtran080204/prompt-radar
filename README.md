# prompt-radar

Collects coding, agent and work prompts that people share on X, and shows them in a private dashboard on your Mac.

## Use it

```bash
python3 radar.py serve      # dashboard at http://127.0.0.1:8765
python3 radar.py collect    # find and sort new posts now
python3 radar.py add "https://x.com/name/status/123"
```

There is nothing to install besides Python 3.9+.

## Daily run

```bash
python3 schedule.py on 9    # every day at 9:00
python3 schedule.py off
```

macOS blocks background jobs from reading Desktop, so this copies `radar.py`, `detect.py`, `accounts.txt` and `.env` to `~/.prompt-radar`.
**Run `schedule.py on` again after editing any of them.** The database and `collect.log` are also in `~/.prompt-radar`.

## How it works

1. **Find posts:** recent posts from `accounts.txt`, X links shared on Hacker News, and links you paste in.
   A line like `!handle` in `accounts.txt` blocks that account, even when someone else reposts it.
   Only English posts are kept, going by the language label X gives each post and the letters it uses.
2. **Decide:** [Clef-flash](https://huggingface.co/Cloudflare/clef-flash), a small decision model on Cloudflare Workers AI, answers
   "does this post contain a prompt I could paste?" with a probability. Posts at 0.45 or more are kept. It also picks the category.
   If a post mentions a prompt but has none, the author's own reply right after it is checked too ("prompt below 👇"), and the next ones
   for as long as each is a prompt. Other people's replies are ignored.
3. **Cut:** `detect.py` finds the prompt inside the post by its quotes and layout. If it finds nothing, Clef-flash picks the first and last line.
4. **Store:** duplicates are hidden, and the rest appear in the dashboard. Links you paste in are always kept.

If Cloudflare is unavailable, posts wait for the next run. `python3 radar.py recheck` queues all stored posts to be sorted again.

### Setup

Create a free Cloudflare account and a Workers AI API token, then put both in a `.env` file here. Git ignores it.

```
CLOUDFLARE_ACCOUNT_ID=...
CLOUDFLARE_API_TOKEN=...
```

Without it, `detect.py` decides alone, which is much less accurate. `collect --claude` uses your Claude Code login instead.

### How good is it?

Measured on 466 posts from accounts not used for tuning, 41 of them prompts. Claude Haiku made the reference labels, and a few are debatable.
Posts that look like prompts are over-represented, so these are not everyday rates.

| Method | Prompts found | False alarms |
|---|---|---|
| Hand-written rules | 31 | 14 |
| Clef (27B), cutoff 0.5 | 35 | 6 |
| **Clef-flash (9B), cutoff 0.45** | **37** | **3** |

Of the 37 prompts found, 30 were copied almost exactly. Scores near 0.5 are the least reliable.

A later check used 1,196 ordinary posts from accounts never seen before. Clef-flash kept 13. Claude Haiku agreed with 11 of them,
but on a manual read only 7 were clearly prompts worth saving. The junk was mostly short tweets that ask people something.

Averaging Clef-flash with the newer Clef-2 looked perfect on the first set, then gave 11 false alarms here, so it is not used.

### Fixing the answer key

Those labels came from a vague definition, so they are being redone. Claude Opus and Sonnet each label every post separately with the
definition in `eval/label.py`. A person then settles the ones they disagree on and checks every post both called a prompt. Tweets and labels stay in `~/.prompt-radar/eval`.

```bash
python3 eval/label.py status
python3 eval/review.py      # Yes/No page at http://127.0.0.1:8766
python3 eval/review.py short  # only the posts listed in ~/.prompt-radar/eval/second_look.json
```

## Cost

Free in normal use. Post data comes from FxTwitter's public endpoint. Cloudflare's free plan allows 10,000 neurons a day, enough for
several thousand posts, and returns an error instead of a bill when it runs out.

## Limits

- FxTwitter is unofficial and sometimes fails for many accounts at once. Each run starts with the accounts it has not seen for longest.
- X's terms prohibit collecting posts outside its official API. Keep this personal, and switch to the official API before making it public.
- Prompts inside images are missed.
- Collected prompts are untrusted text from strangers. Read one before giving it to an agent that can run commands.

## Tests

```bash
python3 -m unittest discover -s tests
```
