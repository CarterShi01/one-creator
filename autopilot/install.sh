#!/bin/sh
# The old wheel installer exposed product Python source and is permanently retired.
set -eu
printf '%s\n' 'OC Autopilot: this source installer is disabled.' >&2
printf '%s\n' 'Use only the signed, per-platform native installer produced by deployment/official.' >&2
exit 1
