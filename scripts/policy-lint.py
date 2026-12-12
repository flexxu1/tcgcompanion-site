#!/usr/bin/env python3
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import policylib as lib

LAST_CHANGE_THAT_DAY = re.compile(r"\b(?:last|final) change (?:of|that|on that|for that) day\b|\bthe last change of the day\b", re.I)


def date_problems(policy, now):
    out = []
    stamp = None
    for block in policy.blocks:
        if "Effective date:" in block.text and "Last verified" in block.text:
            stamp = block
            break
    if stamp is None:
        return ["no header stamp with both 'Effective date:' and 'Last verified' was found"]
    eff = re.search(r"Effective date:\s*" + lib.DATE, stamp.text)
    ver = re.search(r"Last verified[^.]*?\bon " + lib.DATE + r" \(UTC", stamp.text)
    if not eff:
        out.append(f"line {stamp.line}: the Effective date is not written as '<day> <Month> <year>'")
    if not ver:
        out.append(f"line {stamp.line}: 'Last verified ... on <day> <Month> <year> (UTC' was not found")
    if not eff or not ver:
        return out
    effective = lib.parse_date(*eff.groups())
    verified = lib.parse_date(*ver.groups())
    allow_future = "data-allow-future" in stamp.attrs
    entries = policy.changelog()
    newest = max((d for d, _ in entries), default=None)
    if verified > now:
        out.append(f"line {stamp.line}: Last verified {verified:%d %B %Y} is later than today (UTC {now:%d %B %Y})")
    if effective > now and not allow_future:
        out.append(f"line {stamp.line}: Effective date {effective:%d %B %Y} is later than today (UTC {now:%d %B %Y}); mark the stamp data-allow-future if that is meant")
    if newest and newest > effective:
        block = next(b for d, b in entries if d == newest)
        out.append(f"line {block.line}: the changelog has an entry dated {newest:%d %B %Y}, but the Effective date is {effective:%d %B %Y}")
    previous = None
    for index, (date, block) in enumerate(entries):
        if previous and date < previous[0]:
            out.append(f"line {block.line}: changelog entry dated {date:%d %B %Y} follows one dated {previous[0]:%d %B %Y} (line {previous[1].line})")
        previous = (date, block)
        if LAST_CHANGE_THAT_DAY.search(block.text):
            later = [b for d, b in entries[index + 1:] if d == date]
            if later:
                out.append(f"line {block.line}: this entry says it is the last change that day, but line {later[0].line} is another entry dated {date:%d %B %Y}")
    return out


def phrase_problems(policy, config):
    out = []
    live = policy.live_blocks()
    for rule in config.get("banned", []):
        regex = re.compile(rule["pattern"], re.I)
        for block in live:
            for line, sentence in lib.sentences(block):
                if regex.search(sentence):
                    out.append(f"line {line}: stale phrase '{rule['id']}' ({rule['why']}): {clip(sentence)}")
    for rule in config.get("absolute", []):
        regex = re.compile(rule["pattern"], re.I)
        carve = [c.lower() for c in rule["carveouts"]]
        for block in live:
            for line, sentence in lib.sentences(block):
                if regex.search(sentence) and not any(c in sentence.lower() for c in carve):
                    out.append(f"line {line}: absolute claim '{rule['id']}' has none of {carve} in its sentence ({rule['why']}): {clip(sentence)}")
    return out


def scope_text(policy, spec):
    blocks = policy.in_section(spec["h2"])
    if spec.get("paragraph"):
        paragraph = re.compile(spec["paragraph"])
        blocks = [b for b in blocks if paragraph.search(b.text)]
    return " ".join(b.text for b in blocks)


def item_problems(policy, config):
    out = []
    for item in config["items"]:
        keyword = re.compile(item["keyword"], re.I)
        for spec in item["required"]:
            text = scope_text(policy, spec)
            where = spec["h2"] + (f" / {spec['paragraph']}" if spec.get("paragraph") else "")
            if not text:
                out.append(f"data item '{item['id']}': required section '{where}' was not found")
            elif not keyword.search(text):
                out.append(f"data item '{item['id']}' (/{item['keyword']}/) is missing from section '{where}'")
    return out


def extension_repo():
    return os.environ.get("TCGC_EXTENSION_REPO") or os.path.expanduser("~/migration/projects/tcgplayer-companion")


def claim_problems(policy, config):
    out = []
    live = policy.live_blocks()
    claims = config["claims"]
    compiled = [(c, re.compile(c["pattern"], re.I)) for c in claims]
    for claim, regex in compiled:
        hits = [(line, s) for b in live for line, s in lib.sentences(b) if regex.search(s)]
        if not hits:
            print(f"note: claim '{claim['id']}' no longer matches any policy sentence; remove it from policy-claims.json", file=sys.stderr)
            continue
        if not claim.get("tests"):
            out.append(f"line {hits[0][0]}: claim '{claim['id']}' has no registered test: {clip(hits[0][1])}")
        for test in claim.get("tests", []):
            out.extend(test_reference_problems(claim["id"], test))
    for trigger in config["triggers"]:
        regex = re.compile(trigger["pattern"], re.I)
        for block in live:
            for line, sentence in lib.sentences(block):
                if regex.search(sentence) and not any(r.search(sentence) for _, r in compiled):
                    out.append(f"line {line}: policy claim '{trigger['id']}' has no entry in policy-claims.json: {clip(sentence)}")
    return out


def test_reference_problems(claim_id, reference):
    repo_name, _, rest = reference.partition(":")
    path, _, title = rest.partition("::")
    base = extension_repo()
    if repo_name != "tcgplayer-companion" or not path or not title:
        return [f"claim '{claim_id}': test id '{reference}' must look like tcgplayer-companion:<file>::<test title text>"]
    if not os.path.isdir(base):
        return []
    file = os.path.join(base, path)
    if not os.path.isfile(file):
        return [f"claim '{claim_id}': test file {path} does not exist in {base}"]
    with open(file, encoding="utf-8") as handle:
        if title not in handle.read():
            return [f"claim '{claim_id}': {path} has no test titled with '{title}'"]
    return []


def clip(text, width=160):
    return text if len(text) <= width else text[: width - 3] + "..."


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lint privacy-policy.html: dates, stale phrases, cross-section data items, claim tests")
    parser.add_argument("--policy", default=None)
    parser.add_argument("--config-dir", default=None)
    parser.add_argument("--only", choices=["dates", "phrases", "items", "claims"], action="append")
    args = parser.parse_args(argv)
    policy = lib.load_policy(args.policy)
    now = lib.today()
    checks = {
        "dates": lambda: date_problems(policy, now),
        "phrases": lambda: phrase_problems(policy, lib.load_json("policy-phrases.json", args.config_dir)),
        "items": lambda: item_problems(policy, lib.load_json("policy-data-items.json", args.config_dir)),
        "claims": lambda: claim_problems(policy, lib.load_json("policy-claims.json", args.config_dir)),
    }
    failed = 0
    for name in args.only or checks:
        failed += lib.report(checks[name](), f"policy-lint {name}")
    if not failed:
        print("policy-lint: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
