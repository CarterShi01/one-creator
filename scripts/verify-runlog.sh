#!/usr/bin/env bash
# Verify the runlog-export plugin end to end.
# The real proof is the artifact: a transcript .md appears in notebook/runlogs/
# and grows as you chat. We also scan recent logs for any runlog-export error.
# Usage:  sudo bash scripts/verify-runlog.sh
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

echo "== 1) transcripts in notebook/runlogs/ =="
count=$(ls -1 notebook/runlogs/*.md 2>/dev/null | wc -l | tr -d ' ')
echo "found ${count} transcript(s)"
ls -lt notebook/runlogs/*.md 2>/dev/null | head -10 || true
latest=$(ls -t notebook/runlogs/*.md 2>/dev/null | head -1 || true)
if [ -n "${latest:-}" ]; then
  echo
  echo "--- newest: $latest (head -30) ---"
  head -30 "$latest"
else
  echo "(还没有 .md —— 在 UI 发一句话、等回复后,再跑一次本脚本)"
fi

echo
echo "== 2) any runlog-export ERROR in the last 10m of logs? (silence = good) =="
docker compose logs --since 10m hermes-webui hermes-agent 2>&1 \
  | grep -iE "runlog|on_session_end" | grep -iE "error|trace|fail|exception" || echo "(无报错)"
