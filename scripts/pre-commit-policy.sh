#!/bin/sh
cd "$(git rev-parse --show-toplevel)" || exit 1
python3 scripts/policy-lint.py || exit 1
python3 scripts/policy-code-sync.py || exit 1
