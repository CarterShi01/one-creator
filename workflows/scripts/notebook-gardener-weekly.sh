#!/usr/bin/env bash
# Root Hermes no-agent producer replacing the old profile-local agent cron.
set -euo pipefail
cd /one-creator
exec python3 workflows/scripts/workflow_trigger.py notebook-gardener-weekly \
  --run-id "notebook-gardener-weekly:$(date -u +%G-W%V)"
