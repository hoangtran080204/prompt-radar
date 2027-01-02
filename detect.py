"""Cut the prompt out of a post by its structure: no AI, no network.

People set a prompt apart from their own words: a cue ("my prompt:", "paste this:") and then a quote,
a block, or a fill-in template. Formats vary too much for this to decide alone whether a post has a
prompt, so radar.py asks a decision model first. Without one, find() is the fallback.
"""
import re

AI = r"(?:claude|codex|chatgpt|gpt|gemini|grok|cursor|agents?|bots?|ai|llm|dot|duet|antigravity|opencode)"
# Strong: the line introducing the text says that a prompt follows.
STRONG = re.compile(
    r"\bprompts?\b|提示词|\bcopy[- /]?(?:and[- ])?paste\b|\bpaste\b|\bsnippet\b|\bkickoff\b|"
    r"\b(?:try|use|steal|run|send|add|say|type|ask)\s+(?:it\s+)?(?:this|these|it)\b|"
    rf"\b(?:ask|tell|send|give|say to|type into|message)\s+(?:this\s+)?(?:to\s+)?(?:your\s+|my\s+|the\s+)?(?:\w+\s+)?{AI}\b|"
    r"\bsay:|\bi (?:ask|tell|type|say|asked|told|typed)\b", re.I)
# Words that report what a person said, or sell something, rather than hand over a prompt.
SPEECH = re.compile(r"\b(?:said|says|wrote|writes|replied|quote|according to|sharing a snippet|lyrics?)\b[^\n]{0,40}$", re.I)
ORDER = re.compile(
    r"\b(you are|you're an?|your (job|task|goal|role)|act as|i want|i need|can you|could you|would you|do you|please|make sure|"
    r"do not|don't|never|always|step \d|help me|for me|my)\b|(?:^|[\n.:!?\"“]\s*[-*•\d.)]*\s*)(read|find|fix|write|create|build|make|"
    r"list|give|take|look|review|check|analy[sz]e|explain|use|ask|interview|plan|act|run|go|start|help|design|generate|turn|add|"
    r"keep|score|sort|summari[sz]e|compare|research|refactor|assume|treat|categori[sz]e|implement|set up|experiment|test|audit|"
    r"identify|pick|map|answer|teach|rewrite|convert|remove|animate|show|put|render|think|rate|verify|stay|spawn|migrate|trace|"
    r"deepen|simplify|name|rank|tell|stop|open|search|draft|watch|study|pretend|imagine|while)\b", re.I)
TEMPLATE = re.compile(r"<(\w+)>\s*\n.*?</\1>|\[(?:your|insert|paste|topic|name|list|one|describe)[^\]]*\]|\{\{[^}\n]{3,}\}\}", re.S | re.I)
COMMAND = re.compile(r"(?:^|\n)\s*(/(?:loop|goal|plan)\s.{30,})", re.S)
ROLE = re.compile(r"\s*(you are (?:an?|the) (?!worse|better|bad|good)[\w -]{3,60}[.,:;\n]|act as |your (?:job|task) is)", re.I)
FENCE = re.compile(r'"""\s*(.+?)\s*"""|```\w*\n?(.+?)```', re.S)
TOPICS = [
    ("image-video", r"\b(image|photo|video|clip|animation|cinematic|camera|illustration|3d)\b"),
    ("coding", r"\b(code|codebase|repo|repository|refactor|bugs?|tests?|app|typescript|python|api|pull request|commit)\b"),
    ("agents", r"\b(agents?|subagents?|skills?|bots?|workflow)\b|/loop"),
    ("writing", r"\b(write|rewrite|essay|blog|draft|tone|headline)\b"),
    ("research", r"\b(research|sources|papers?|compare|study)\b"),
    ("work", r"\b(business|clients?|meeting|email|calendar|job|customers?|company|tasks?)\b"),
]


def quotes(text):
    """Yield (start, inner text) for each outermost quotation, pairing opening and closing marks."""
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "“":
            j = text.find("”", i)
            # A curly quote inside the prompt opens its own pair; skip past those.
            depth, j = 1, i + 1
            while j < len(text) and depth:
                depth += {"“": 1, "”": -1}.get(text[j], 0)
                j += 1
            if depth:
                i += 1
                continue
            yield i, text[i + 1:j - 1]
            i = j
        elif ch == '"' and (i == 0 or not text[i - 1].isalnum()) and i + 1 < len(text) and not text[i + 1].isspace():
            depth, j = 1, i + 1
            while j < len(text) and depth:
                if text[j] == '"':
                    before, after = text[j - 1], text[j + 1:j + 2]
                    opens = (before.isspace() or before in "([{") and after and not after.isspace()
                    depth += 1 if opens else -1
                j += 1
            if depth:  # unbalanced: take the rest when the quote starts a line, which posts do when they forget to close it
                if i == 0 or text[i - 1] == "\n":
                    yield i, text[i + 1:]
                    return
                i += 1
                continue
            yield i, text[i + 1:j - 1]
            i = j
        else:
            i += 1


def lead_of(text, pos):
    """The words just before a position: the last non-empty line, plus whether it ends like an introduction."""
    before = text[:pos].rstrip()
    line = before.rsplit("\n", 1)[-1][-200:]
    return line, bool(re.search(r"(?::|👇|⬇️)$", before))


def find(text):
    """Return the prompt inside a post, or None."""
    m = FENCE.search(text)
    if m:
        s = (m[1] or m[2]).strip()
        if len(s) >= 40 and STRONG.search(text[:m.start()]) and ORDER.search("\n" + s):
            return s
    best = None
    for start, s in quotes(text):
        s = s.strip()
        line, intro = lead_of(text, start)
        strong = STRONG.search(line[-120:])
        if SPEECH.search(line.rstrip(":").rstrip()) and not re.search(r"\bprompt|paste", line, re.I):
            continue
        labelled = re.search(r"\bprompts?\b[^\n.]{0,25}:?$", line, re.I)
        own_line = start == 0 or text[:start].rstrip(" ")[-1:] == "\n"
        if labelled and len(s) >= 25:
            return s
        if ORDER.search("\n" + s) and ((len(s) >= 40 and strong) or (own_line and intro and len(s) >= 80)):
            best = start, s
            break
    for m in re.finditer(r"(?m)^([^\n]{3,200})\n+(?=\S)", text):
        line = m[1].strip()
        s = text[m.end():].strip()
        ends = re.search(r"(?::|👇|⬇️)$", line)
        if best and m.end() > best[0]:
            break
        label = (len(line) <= 60 or re.search(r"\b(?:here['’]?s|this|following)\b[^\n]{0,20}\bprompt\b", line, re.I)) and re.search(r"\bprompt\b", line, re.I) and m[0].endswith("\n\n")
        if len(s) < 40 or re.match(r"(?:https?://\S+\s*)+$|[\"“→]|- [\"“]", s):
            continue
        if ((ends and STRONG.search(line[-90:])) or (label and not line.endswith((".", "?", "!")))) and ORDER.search("\n" + s[:400]):
            if s.startswith(">"):  # a quoted block: keep only its lines
                s = re.match(r"(?:>[^\n]*\n?)+", s)[0]
                s = re.sub(r"(?m)^> ?", "", s).strip()
            return s
    if best:
        return best[1]
    if len(text) > 150 and TEMPLATE.search(text) and ORDER.search("\n" + text):
        return text.strip()
    m = COMMAND.search(text)
    if m:
        return m[1].strip()
    return text.strip() if ROLE.match(text) else None


def pieces(text):
    """Split a post into (start, end) lines, with quotations and text after an inline "prompt:" on their own."""
    cuts = {0, len(text)} | {m.end() for m in re.finditer(r"\n+", text)}
    cuts |= {m.end() for m in re.finditer(r"\bprompt\b[^\n:]{0,40}:[ \t]+|[a-z]:  +", text, re.I)}
    for start, s in quotes(text):
        if len(s) >= 12:
            cuts |= {start, min(len(text), start + len(s) + 2)}
    cuts = sorted(cuts)
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if text[a:b].strip()]


def title(prompt):
    """The first meaningful line, cut at a word."""
    lines = [re.sub(r"^[\s\"“#>*\-\d.)]+|[\s\"”:]+$", "", l) for l in re.sub(r"</?\w+>", "", prompt).splitlines()]
    line = next((l for l in lines if len(l) > 3), "Untitled prompt")
    line = re.split(r"(?<=[.!?])\s", line)[0]
    return line if len(line) <= 80 else line[:80].rsplit(" ", 1)[0] + "…"


def category(prompt):
    """The topic with the most matching words."""
    score, name = max(((len(re.findall(rx, prompt, re.I)), name) for name, rx in TOPICS), key=lambda x: x[0])
    return name if score else "other"
