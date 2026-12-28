#!/usr/bin/env python3
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import policylib as lib

SHIPPED_DIRS = ["background", "content-scripts", "dashboard", "lib", "options"]


def extension_repo():
    return os.environ.get("TCGC_EXTENSION_REPO") or os.path.expanduser("~/migration/projects/tcgplayer-companion")


def read(repo, rel):
    try:
        with open(os.path.join(repo, rel), encoding="utf-8") as handle:
            return handle.read()
    except OSError:
        return None


def diff(policy_set, code_set, policy_label, code_label):
    out = []
    for item in sorted(policy_set - code_set):
        out.append(f"{policy_label} names {item}, which {code_label} does not")
    for item in sorted(code_set - policy_set):
        out.append(f"{code_label} has {item}, which {policy_label} does not name")
    return out


def array_literal(source, name):
    m = re.search(name + r"\s*=\s*Object\.freeze\(\[([^\]]*)\]", source or "")
    return set(re.findall(r'"([^"]+)"', m.group(1))) if m else None


def object_keys(source, name):
    if not source:
        return None
    start = re.search(r"const " + name + r"\s*=\s*\{", source)
    if not start:
        return None
    end = source.find("\n};", start.end())
    body = source[start.end(): end if end > 0 else None]
    return set(re.findall(r'(?:^|[{,\s])"?([a-z][a-z-]*)"?\s*:\s*\[', body))


def const_number(source, name):
    m = re.search(r"\bconst " + name + r"\s*=\s*([0-9 *]+);", source or "")
    if not m:
        return None
    total = 1
    for part in m.group(1).split("*"):
        total *= int(part.strip())
    return total


def section_text(policy, h2):
    return " ".join(b.text for b in policy.in_section(h2))


def action_problems(policy, repo):
    out = []
    client = read(repo, "lib/social-config.js")
    server = read(repo, "share/api/src/social.js")
    actions = array_literal(client, "SOCIAL_ACTIONS")
    if actions is None:
        return ["lib/social-config.js: SOCIAL_ACTIONS was not found"]
    m = re.search(r"POST /v1/social/<action>\W+where the action is ([a-z, -]+?)\.", section_text(policy, r"^Friends\b"))
    if not m:
        return ["the policy's Friends section does not list the actions ('POST /v1/social/<action>, where the action is ...')"]
    named = {a.strip() for a in m.group(1).replace(" or ", ",").split(",") if a.strip()}
    out += diff(named, actions, "the policy's Friends action list", "SOCIAL_ACTIONS in lib/social-config.js")
    transport = object_keys(client, "BODY_KEYS")
    if transport is None:
        out.append("lib/social-config.js: BODY_KEYS was not found, so the policy can't be compared with it")
    else:
        out += diff(named, transport, "the policy's Friends action list", "the transport allowlist BODY_KEYS in lib/social-config.js")
    served = array_literal(server, "SOCIAL_ACTIONS")
    if served is None:
        out.append("share/api/src/social.js: SOCIAL_ACTIONS was not found, so the policy can't be compared with it")
    else:
        out += diff(named, served, "the policy's Friends action list", "SOCIAL_ACTIONS in share/api/src/social.js")
    return out


def route_problems(policy, repo):
    transport = read(repo, "background/share-transport.js")
    if transport is None:
        return ["background/share-transport.js was not found"]
    vendor_code = re.search(r"export function allowedVendorBody.*?\n}\n", transport, re.S)
    actions = re.search(r"vendors\(\?:.*?\(((?:[a-z]+\|)+[a-z]+)\)", transport)
    gone = []
    if not vendor_code:
        gone.append("background/share-transport.js: allowedVendorBody was not found, so the policy's Vendor pages can't be compared with it")
    if not actions:
        gone.append("background/share-transport.js: the /v1/vendors request pattern was not found, so the policy's Vendor pages can't be compared with it")
    transport_shares = transport.replace(vendor_code.group(0), "") if vendor_code else transport
    served = {"/v1/vendors"} | {f"/v1/vendors/<id>/{a}" for a in (actions.group(1).split("|") if actions else [])}
    vendor_text = section_text(policy, r"^Vendor pages\b").replace("&lt;", "<").replace("&gt;", ">")
    told = set(re.findall(r"POST (/v1/vendors(?:/<id>/[a-z]+)?)", vendor_text))
    text = section_text(policy, r"^Share links\b")
    named = set(re.findall(r"POST (/v1/shares[A-Za-z0-9/<>_&;-]*)", text.replace("&lt;", "<").replace("&gt;", ">")))
    kinds = set(re.findall(r'if \(kind === "(\w+)"', transport_shares))
    expected = {"create": "/v1/shares", "update": "/v1/shares/<id>", "parts": "/v1/shares/<id>/parts", "delete": "/v1/shares/<id>/delete"}
    code = {expected[k] for k in kinds if k in expected}
    out = diff(named, code, "the policy's Share links requests", "the allowlist in background/share-transport.js")
    out += gone or diff(told, served, "the policy's Vendor pages requests", "the allowlist in background/share-transport.js")
    if not kinds:
        out.append("background/share-transport.js: no share request kind was found, so the policy's Share links can't be compared with it")
    for kind in kinds - set(expected):
        out.append(f"background/share-transport.js allows a '{kind}' share request that this script does not know how to compare")
    return out


def meta_key_problems(policy, repo):
    code = set()
    for directory in SHIPPED_DIRS:
        base = os.path.join(repo, directory)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d != "vendor"]
            for name in filenames:
                if name.endswith((".js", ".mjs")):
                    with open(os.path.join(dirpath, name), encoding="utf-8", errors="replace") as handle:
                        code |= set(re.findall(r"""["'`](meta_[a-z0-9_]+)(?:["'`]|\$\{)""", handle.read()))
    if not code:
        return ["no meta_ storage key was found in the shipped code, so the policy can't be compared with it"]
    named = set(re.findall(r"\bmeta_[a-z0-9_]+", " ".join(b.text for b in policy.live_blocks())))
    return diff(named, code, "the policy", "the shipped code")


def host_problems(policy, repo):
    manifest = read(repo, "manifest.json")
    if manifest is None:
        return ["manifest.json was not found"]
    csp = json.loads(manifest).get("content_security_policy", {}).get("extension_pages", "")
    m = re.search(r"connect-src ([^;]*)", csp)
    if not m:
        return ["manifest.json has no connect-src, so the policy's hosts can't be compared with it"]
    code = set(re.findall(r"https://[a-z0-9.-]+", m.group(1)))
    named = set(re.findall(r"https://[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev", " ".join(b.text for b in policy.live_blocks())))
    return diff(named, code, "the policy", "the manifest connect-src")


def limit_problems(policy, repo):
    friends = section_text(policy, r"^Friends\b")
    out = []
    social_config = read(repo, "lib/social-config.js")
    store = read(repo, "share/api/src/social-store.js")
    feed = read(repo, "share/api/src/feed.js")
    worker_list = read(repo, "share/api/src/list.js")
    checks = []
    m = re.search(r"up to (\d+) lists and (\d+) MiB in all", friends)
    checks.append(("lists shown", m and int(m.group(1)), [("MAX_SHOWN_LISTS in lib/social-config.js", const_number(social_config, "MAX_SHOWN_LISTS")), ("MAX_SHOWN_LISTS in share/api/src/social-store.js", const_number(store, "MAX_SHOWN_LISTS"))]))
    shown = const_number(store, "MAX_SHOWN_BYTES")
    checks.append(("shown bytes", m and int(m.group(2)) * 1024 * 1024, [("MAX_SHOWN_BYTES in share/api/src/social-store.js", shown)]))
    m = re.search(r"more than (\d+) cards", friends)
    checks.append(("cards per list", m and int(m.group(1)), [("MAX_SIDE_CARDS in lib/match-buckets.js", const_number(read(repo, "lib/match-buckets.js"), "MAX_SIDE_CARDS")), ("MAX_CARDS in share/api/src/list.js", const_number(worker_list, "MAX_CARDS"))]))
    m = re.search(r"up to (\d+) MiB\)", friends)
    checks.append(("activity bytes", m and int(m.group(1)) * 1024 * 1024, [("MAX_FEED_BYTES in share/api/src/feed.js", const_number(feed, "MAX_FEED_BYTES"))]))
    m = re.search(r"at most (\d+) cards per list in an hour", friends)
    checks.append(("activity cards", m and int(m.group(1)), [("MAX_EVENT_CARDS in share/api/src/feed.js", const_number(feed, "MAX_EVENT_CARDS"))]))
    for label, stated, sources in checks:
        if not stated:
            out.append(f"the policy's Friends section no longer states the {label} limit in the form this script reads")
            continue
        for name, value in sources:
            if value is None:
                out.append(f"{name} was not found")
            elif value != stated:
                out.append(f"the policy states {label} {stated}, but {name} is {value}")
    return out


CHECKS = {
    "actions": action_problems,
    "routes": route_problems,
    "meta-keys": meta_key_problems,
    "hosts": host_problems,
    "limits": limit_problems,
}


def apply_baseline(name, problems, baseline):
    known = {e["problem"] for e in baseline}
    fresh = [p for p in problems if p not in known]
    stale = [f"baseline entry no longer fires, remove it from policy-code-sync-baseline.json: {p}" for p in sorted(known) if p not in problems and p.startswith(name + ": ")]
    return fresh + stale


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diff privacy-policy.html against the extension's transport allowlists, storage keys, CSP hosts and limits")
    parser.add_argument("--policy", default=None)
    parser.add_argument("--extension-repo", default=None)
    parser.add_argument("--config-dir", default=None)
    parser.add_argument("--require", action="store_true", help="fail instead of skipping when the extension repo is absent")
    parser.add_argument("--only", choices=sorted(CHECKS), action="append")
    args = parser.parse_args(argv)
    repo = args.extension_repo or extension_repo()
    if not os.path.isdir(repo):
        if args.require:
            print(f"FAIL policy-code-sync: extension repo not found at {repo} (set TCGC_EXTENSION_REPO)", file=sys.stderr)
            return 1
        print(f"policy-code-sync: skipped, no extension repo at {repo}")
        return 0
    policy = lib.load_policy(args.policy)
    baseline = lib.load_json("policy-code-sync-baseline.json", args.config_dir)["entries"]
    failed = 0
    for name in args.only or CHECKS:
        problems = [f"{name}: {p}" for p in CHECKS[name](policy, repo)]
        shown = [p.removeprefix(f"{name}: ") for p in apply_baseline(name, problems, baseline)]
        failed += lib.report(shown, f"policy-code-sync {name}")
    if not failed:
        print("policy-code-sync: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
