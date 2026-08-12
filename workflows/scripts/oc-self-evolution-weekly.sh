#!/usr/bin/env bash
# Hermes no-agent producer; one ISO week always maps to one WorkItem/root graph.
set -euo pipefail
cd /one-creator
exec python3 workflows/scripts/workflow_trigger.py oc-self-evolution-weekly \
  --run-id "oc-self-evolution-weekly:$(date -u +%G-W%V)"
