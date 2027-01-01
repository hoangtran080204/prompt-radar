"""Find a copyable prompt in a post by its structure: no AI, no network.

A prompt is usually introduced by a cue ("paste this", "my prompt", "say:") and then set apart
as a quote, a block after a colon, or a fill-in template. Mentioning prompts is not enough.
"""
import re

CUE = re.compile(
    r"\bprompts?\b|\b(copy|paste|send|give|add|use|try|run|type|say|ask|tell|feed|drop)\b[^.\n]{0,60}"
    r"\b(this|these|it|your|claude|codex|chatgpt|gemini|grok|cursor|agent|line|snippet|command)\b|"
    r"\bsnippet\b|\bcommand\b|\bsay:|\bi (say|ask|tell|type|said|asked|told)\b", re.I)
# Wording that gives an instruction, so ordinary quotes from people are skipped.
ORDER = re.compile(
    r"\b(you are|your (job|task|goal|role)|act as|i want|i need|can you|please|make sure|do not|don't|never|always|"
    r"step \d|help me|for me|my)\b|(?:^|[\n.:\"“]\s*[-*\d.)]*\s*)(read|find|fix|write|create|build|make|list|give|take|"
    r"look|review|check|analy[sz]e|explain|use|ask|interview|plan|act|run|go|start|help|design|generate|turn|add|keep|"
    r"score|sort|summari[sz]e|compare|research|refactor|assume|treat|categori[sz]e|implement|set up|experiment|test|"
    r"audit|identify|pick|map|answer|teach|rewrite|convert|remove|animate|show|put|render|think)\b", re.I)
QUOTE = re.compile(r'"""(.+?)"""|```(.+?)```|“(.{40,}?)”|(?<![\w"])"(?!")(.{40,}?)"(?![\w"])', re.S)
LEAD = re.compile(r"([^\n]*)(?::|👇|⬇️)[ \t]*\n+|([^\n]*\bprompt\b[^\n]{0,40})\n\n", re.I)
LEAD_CUE = re.compile(r"\bprompt\b|提示词|paste|copy|snippet|\b(tell|ask|say|send)\b", re.I)
TEMPLATE = re.compile(r"<(\w+)>.*?</\1>|\[(your|insert|paste|topic|name)[^\]]*\]|\{\{[^}\n]{3,}\}\}|\{\w+\}", re.S | re.I)
COMMAND = re.compile(r"(?:^|\n)\s*(/(?:loop|goal|plan)\s.{30,})", re.S)
ROLE = re.compile(r"\s*(you are an? |act as |your (job|task) is)", re.I)
TOPICS = [
    ("image-video", r"\b(image|photo|video|clip|animation|cinematic|camera|illustration|3d)\b"),
    ("coding", r"\b(code|codebase|repo|repository|refactor|bugs?|tests?|app|typescript|python|api|pull request|commit)\b"),
    ("agents", r"\b(agents?|subagents?|skills?|bots?|workflow)\b|/loop"),
    ("writing", r"\b(write|rewrite|essay|blog|draft|tone|headline)\b"),
    ("research", r"\b(research|sources|papers?|compare|study)\b"),
    ("work", r"\b(business|clients?|meeting|email|calendar|job|customers?|company|tasks?)\b"),
]


def find(text):
    """Return the prompt inside a post, or None."""
    for m in QUOTE.finditer(text):
        s = next(g for g in m.groups() if g).strip()
        if CUE.search(text[max(0, m.start() - 160):m.start()]) and ORDER.search("\n" + s):
            return s
    for m in LEAD.finditer(text):
        s = text[m.end():].strip()
        if len(s) >= 60 and LEAD_CUE.search(text[max(0, m.start() - 80):m.end()]) and ORDER.search("\n" + s[:300]):
            return s
    if len(text) > 150 and TEMPLATE.search(text) and ORDER.search("\n" + text):
        return text
    m = COMMAND.search(text)
    if m:
        return m[1]
    return text if ROLE.match(text) else None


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
