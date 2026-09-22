#!/usr/bin/env bash
# Deterministic Message producer; source truth remains in Idea Factory.
set -euo pipefail
cd /one-creator
exec python3 -m oc_app.hosts.workers.idea_top3
