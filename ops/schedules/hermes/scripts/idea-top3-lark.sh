#!/usr/bin/env bash
# Core Resident Hermes function: deterministic Idea Factory FYI delivery.
set -euo pipefail
cd /one-creator
exec python3 -m oc_app.hosts.workers.idea_top3_lark
