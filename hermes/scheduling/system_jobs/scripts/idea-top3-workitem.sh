#!/usr/bin/env bash
# Optional core-machine trigger; not enabled in jobs.json.
set -euo pipefail
cd /one-creator
export OC_GW_URL="${OC_GW_URL:-http://oc-agentgateway:3000/cto}"
exec python3 -m oc_app.hosts.workers.idea_top3_workitem
