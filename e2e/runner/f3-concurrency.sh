#!/usr/bin/env bash
# f3-concurrency: concurrent runner claims — online/metered; skip in zone0.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=f3c
source "$HERE/lib/runner-common.sh"
echo "▶ F3-concurrency — requires live runner credential; skip in zone0"
rec F3c skip "online/metered: requires registered runner credential and live Prefect"
