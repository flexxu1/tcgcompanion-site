#!/bin/sh
set -e
cd "$(dirname "$0")/.."
python3 scripts/policy-lint.py
python3 scripts/policy-code-sync.py --require
python3 -m unittest discover -s tests
