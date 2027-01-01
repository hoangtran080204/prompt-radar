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

macOS blocks background jobs from reading Desktop, so this copies `radar.py`, `detect.py` and `accounts.txt` to `~/.prompt-radar`.
**Run `schedule.py on` again after editing any of them.** The database and `collect.log` are also in `~/.prompt-radar`.

## How it works

1. **Find posts:** recent posts from `accounts.txt`, X links shared on Hacker News, and links you paste in.
2. **Detect:** `detect.py` looks for a cue ("paste this", "my prompt", "say:") followed by a quote, block or template.
   No AI is involved. Links you paste in are always kept.
3. **Store:** duplicates are hidden, and the rest appear in the dashboard.

`python3 radar.py collect --claude` lets Claude Haiku decide instead. It needs Claude Code, signed in.

### How good are the rules?

Tested on 205 posts not used to write them, with Claude's verdicts as the reference (10 prompts):

| Method | Prompts found | False alarms |
|---|---|---|
| The word "prompt" | 7 | 24 |
| "prompt" plus a colon, semicolon or quote mark | 7 | 20 |
| Small semantic model | 7 | 48 |
| **`detect.py`** | **7** | **1** |

This is a small sample, so expect the numbers to move.

## Cost

There are no paid APIs. Post data comes from FxTwitter's public endpoint. Detection runs on your machine.
With `--claude`, sorting uses your Claude Code login and counts toward your plan's usage limits.

## Limits

- FxTwitter is unofficial and sometimes fails for many accounts at once. Each run starts with the accounts it has not seen for longest.
- X's terms prohibit collecting posts outside its official API. Keep this personal, and switch to the official API before making it public.
- Prompts inside images, or in later replies of a thread, are missed.
- Collected prompts are untrusted text from strangers. Read one before giving it to an agent that can run commands.

## Tests

```bash
python3 -m unittest discover -s tests
```
