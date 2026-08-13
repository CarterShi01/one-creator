#!/usr/bin/env bash
# Root Hermes no-agent producer replacing the old profile-local agent cron.
set -euo pipefail
cd /one-creator
exec python3 workflows/scripts/workflow_trigger.py notebook-synthesizer-weekly \
  --run-id "notebook-synthesizer-weekly:$(date -u +%G-W%V)"
