#!/usr/bin/env bash
# f3-hermes-longrun: Hermes long-running card — online/metered; skip in zone0.
set -uo pipefail; HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"; R_ID=f3h
source "$HERE/lib/runner-common.sh"
echo "▶ F3-hermes-longrun — requires live Hermes + runner; skip in zone0"
rec F3h skip "online/metered: requires live Hermes gateway + registered runner credential"
