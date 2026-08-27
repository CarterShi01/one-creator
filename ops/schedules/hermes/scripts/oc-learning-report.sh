#!/usr/bin/env bash
# Hermes owns the clock; OC App owns and executes the learning report use case.
set -euo pipefail
cd /one-creator
exec python3 -m oc_app.hosts.workers.maintenance_trigger learning-report
