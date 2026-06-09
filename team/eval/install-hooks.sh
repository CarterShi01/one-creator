#!/usr/bin/env bash
# install-hooks.sh — install the event-triggered anchor-diff git hook into the
# repo that tracks MEMORY.md (report §7-8). Works whether MEMORY.md lives in the
# one-creator repo or in a hermes-home submodule/own-repo. Idempotent; backs up a
# foreign existing post-commit and chains to it.
#
# Usage:  ./install-hooks.sh           # install into MEMORY.md's repo
#         ./install-hooks.sh --print   # just print where it WOULD install
set -euo pipefail
cd "$(dirname "$0")"
EVAL_DIR="$(pwd)"

MEM="${OC_BRAIN_MEMORY:-$HOME/workspace/one-creator/hermes-home/memories/MEMORY.md}"
MEM_DIR="$(dirname "$MEM")"

REPO_TOP="$(git -C "$MEM_DIR" rev-parse --show-toplevel 2>/dev/null || true)"
if [ -z "$REPO_TOP" ]; then
  echo "WARN: MEMORY.md ($MEM) is not inside a git repo — cannot install a commit hook."
  echo "  Run ./anchor-diff.sh manually after editing MEMORY.md or changing the model."
  exit 0
fi

HOOK_DIR="$(git -C "$REPO_TOP" rev-parse --git-path hooks)"
case "$HOOK_DIR" in /*) ;; *) HOOK_DIR="$REPO_TOP/$HOOK_DIR" ;; esac
HOOK="$HOOK_DIR/post-commit"
MEM_REL="${MEM#"$REPO_TOP"/}"

if [ "${1:-}" = "--print" ]; then
  echo "repo:    $REPO_TOP"
  echo "hookdir: $HOOK_DIR"
  echo "MEM_REL: $MEM_REL"
  exit 0
fi

mkdir -p "$HOOK_DIR"
if [ -f "$HOOK" ] && ! grep -q "oc-eval-anchor" "$HOOK" 2>/dev/null; then
  mv "$HOOK" "$HOOK.pre-oc-eval.bak"
  echo "backed up existing post-commit -> $HOOK.pre-oc-eval.bak"
fi

sed -e "s#@EVAL_DIR@#$EVAL_DIR#g" -e "s#@MEM_REL@#$MEM_REL#g" \
  hooks/post-commit > "$HOOK"
chmod +x "$HOOK"
echo "installed post-commit hook -> $HOOK"
echo "  repo=$REPO_TOP  watches=$MEM_REL  runs=$EVAL_DIR/anchor-diff.sh"
