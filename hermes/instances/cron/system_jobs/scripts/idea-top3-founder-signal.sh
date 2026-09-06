#!/usr/bin/env bash
# Core Resident deterministic producer: truth remains at Idea Factory; only a ref enters the inbox.
set -euo pipefail
cd /one-creator
exec python3 -m oc_app.hosts.workers.idea_top3
