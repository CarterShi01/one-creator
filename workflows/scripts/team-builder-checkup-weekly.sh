#!/usr/bin/env bash
# Hermes no-agent producer; one ISO week always maps to one WorkItem/root graph.
set -euo pipefail
cd /one-creator
exec python3 workflows/scripts/workflow_trigger.py team-builder-checkup-weekly \
  --run-id "team-builder-checkup-weekly:$(date -u +%G-W%V)"
