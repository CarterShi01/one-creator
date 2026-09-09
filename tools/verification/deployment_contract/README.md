# Deployment contract probes

These scripts inspect the deployed Contexture MCP wire and authorization boundary directly. They are integration and
release diagnostics, not a user journey: they do not open Cockpit Next and cannot make a system E2E claim.

Run them only when diagnosing a deployment, with credentials supplied through the process environment. Never commit
tokens or generated JSON reports. Product acceptance always enters through `bash e2e/run.sh contract|full`.
