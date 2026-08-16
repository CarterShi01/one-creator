#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."

python3 team/team-ops/validate.py
python3 team/team-ops/check_doc_drift.py
python3 team/team-ops/selftest_schema_coverage.py
python3 team/team-ops/validate_orchestration.py --selftest
python3 team/team-ops/validate_orchestration.py
python3 team/views/gen_roster.py --check

echo "PASS Team mechanical contracts"
