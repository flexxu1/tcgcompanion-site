import datetime
import html.parser
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_POLICY = os.path.join(ROOT, "privacy-policy.html")

BLOCK_TAGS = {"p", "li", "h1", "h2", "footer"}
SKIP_TAGS = {"style", "script", "title"}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"])}
DATE = r"(\d{1,2}) (" + "|".join(MONTHS) + r") (\d{4})"
CHANGELOG_H2 = "Changes to this policy"


class Block:
    def __init__(self, tag, attrs, section, line):
        self.tag = tag
        self.attrs = dict(attrs)
        self.section = section
        self.line = line
        self.chars = []
        self.lines = []

    def add(self, text, line):
        for ch in text:
            if ch == "\n":
                line += 1
                ch = " "
            if ch.isspace():
                if self.chars and self.chars[-1] == " ":
                    continue
                if not self.chars:
                    continue
                ch = " "
            self.chars.append(ch)
            self.lines.append(line)

    def finish(self):
        while self.chars and self.chars[-1] == " ":
            self.chars.pop()
            self.lines.pop()
        self.text = "".join(self.chars)

    def line_at(self, index):
        if not self.lines:
            return self.line
        return self.lines[min(max(index, 0), len(self.lines) - 1)]


class Policy:
    def __init__(self, source):
        self.source = source
        self.blocks = []
        self.section = "(header)"
        self.current = None
        self.skip = 0
        parser = _Parser(self)
        parser.feed(source)
        parser.close()

    def sections(self):
        seen = []
        for block in self.blocks:
            if block.section not in seen:
                seen.append(block.section)
        return seen

    def in_section(self, pattern):
        regex = re.compile(pattern)
        return [b for b in self.blocks if b.tag != "h2" and regex.search(b.section)]

    def changelog(self):
        entries = []
        for block in self.in_section("^" + re.escape(CHANGELOG_H2) + "$"):
            m = re.match(r"(\d+\.\d+\.\d+)(?:,? " + DATE + r")?", block.text)
            if m and m.group(2):
                entries.append((parse_date(m.group(2), m.group(3), m.group(4)), block))
        return entries

    def live_blocks(self):
        dated = {id(b) for _, b in self.changelog()}
        return [b for b in self.blocks if id(b) not in dated]


class _Parser(html.parser.HTMLParser):
    def __init__(self, policy):
        super().__init__(convert_charrefs=True)
        self.policy = policy

    def handle_starttag(self, tag, attrs):
        p = self.policy
        line = self.getpos()[0]
        if tag in SKIP_TAGS:
            p.skip += 1
            return
        if tag == "meta" and dict(attrs).get("name") == "description":
            block = Block("meta", [], "(meta)", line)
            block.add(dict(attrs).get("content", ""), line)
            block.finish()
            p.blocks.append(block)
            return
        if tag == "section":
            p.section = "(untitled)"
            return
        if tag == "footer":
            p.section = "(footer)"
        if tag in BLOCK_TAGS:
            if p.current:
                self._close()
            p.current = Block(tag, attrs, p.section, line)

    def handle_endtag(self, tag):
        p = self.policy
        if tag in SKIP_TAGS:
            p.skip = max(0, p.skip - 1)
            return
        if tag in BLOCK_TAGS and p.current and p.current.tag == tag:
            self._close()

    def _close(self):
        p = self.policy
        block = p.current
        p.current = None
        block.finish()
        if block.tag == "h2":
            p.section = block.text
            block.section = block.text
        if block.text:
            p.blocks.append(block)

    def handle_data(self, data):
        p = self.policy
        if p.skip or not p.current:
            return
        p.current.add(data, self.getpos()[0])


def parse_date(day, month, year):
    return datetime.date(int(year), MONTHS[month], int(day))


def today():
    override = os.environ.get("POLICY_LINT_TODAY")
    if override:
        return datetime.date.fromisoformat(override)
    return datetime.datetime.now(datetime.timezone.utc).date()


def sentences(block):
    text = block.text
    out = []
    start = 0
    for m in re.finditer(r"(?<=[.!?])\s+(?=[A-Z<(\"'])", text):
        out.append((start, text[start:m.start()]))
        start = m.end()
    out.append((start, text[start:]))
    return [(block.line_at(i), s) for i, s in out if s]


def load_policy(path=None):
    path = path or os.environ.get("POLICY_FILE") or DEFAULT_POLICY
    with open(path, encoding="utf-8") as handle:
        return Policy(handle.read())


def load_json(name, config_dir=None):
    import json
    base = config_dir or os.environ.get("POLICY_CONFIG_DIR") or ROOT
    with open(os.path.join(base, name), encoding="utf-8") as handle:
        return json.load(handle)


def report(problems, label):
    for problem in problems:
        print(f"FAIL {label}: {problem}", file=sys.stderr)
    return 1 if problems else 0
