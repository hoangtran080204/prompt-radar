# prompt-radar

Collects coding, agent and work prompts that people share on X, and shows them in a private dashboard on your Mac.

## Use it

```bash
python3 radar.py serve      # dashboard at http://127.0.0.1:8765
python3 radar.py collect    # find and sort new posts now
python3 radar.py add "https://x.com/name/status/123"
```

There is nothing to install besides Python 3.9+ and Claude Code, signed in.

## Daily run

```bash
python3 schedule.py on 9    # every day at 9:00
python3 schedule.py off
```

macOS blocks background jobs from reading Desktop, so this copies `radar.py` and `accounts.txt` to `~/.prompt-radar`.
**Run `schedule.py on` again after editing either file.** The database and `collect.log` are also in `~/.prompt-radar`.

## How it works

1. **Find posts:** recent posts from `accounts.txt`, X links shared on Hacker News, and links you paste in.
2. **Filter:** a keyword check drops posts that clearly have nothing to do with prompts.
3. **Sort:** Claude Haiku decides whether a post contains a reusable prompt, copies it out and gives it a category.
   If the copied prompt is not word for word in the post, the full post is kept instead.
4. **Store:** duplicates are hidden, and the rest appear in the dashboard.

Posts wait for the next run if Claude is unavailable.

## Cost

There are no paid APIs. Post data comes from FxTwitter's public endpoint. Sorting runs through your Claude Code login
and counts toward your plan's usage limits. API keys in your shell are not passed to it.

## Limits

- FxTwitter is unofficial and sometimes fails for many accounts at once. Each run starts with the accounts it has not seen for longest.
- X's terms prohibit collecting posts outside its official API. Keep this personal, and switch to the official API before making it public.
- Prompts inside images, or in later replies of a thread, are missed.
- Collected prompts are untrusted text from strangers. Read one before giving it to an agent that can run commands.

## Tests

```bash
python3 -m unittest discover -s tests
```
