#!/bin/sh
set -e
root="$(git rev-parse --show-toplevel)"
hook="$(git rev-parse --git-path hooks/pre-commit)"
case "$hook" in /*) ;; *) hook="$root/$hook" ;; esac
if [ -f "$hook" ] && grep -q 'review_commit_gate.py' "$hook"; then
  echo "the review gate in $hook runs scripts/pre-commit-policy.sh on every commit; nothing to add"
  exit 0
fi
if [ ! -f "$hook" ]; then
  printf '#!/bin/sh\nsh "$(git rev-parse --show-toplevel)/scripts/pre-commit-policy.sh" || exit 1\n' > "$hook"
  chmod +x "$hook"
  echo "installed $hook"
  exit 0
fi
if grep -q 'scripts/pre-commit-policy.sh' "$hook"; then
  echo "already installed in $hook"
  exit 0
fi
tmp="$(mktemp)"
awk 'BEGIN{done=0} /^exec / && !done {print "sh \"$(git rev-parse --show-toplevel)/scripts/pre-commit-policy.sh\" || exit 1"; done=1} {print}' "$hook" > "$tmp"
if ! grep -q 'scripts/pre-commit-policy.sh' "$tmp"; then
  printf 'sh "$(git rev-parse --show-toplevel)/scripts/pre-commit-policy.sh" || exit 1\n' >> "$tmp"
fi
cat "$tmp" > "$hook"
rm -f "$tmp"
echo "added the policy checks to $hook"
