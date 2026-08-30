# OC golden journeys

This is the release-level E2E harness for the three supported ways of using OC.
It complements unit/contract suites; it does not duplicate them or declare a
journey green merely because a process exited zero.

| ID | real user path | full-mode terminal proof |
|---|---|---|
| GJ01 | user creates one manual Task and opens two Sessions on one registered Agent | both metered Sessions read the same Task Context through progressive disclosure without transcript bleed; switching back preserves conversation; Task bindings, Agent inventory and public deep-links expose both; token usage is nonzero and cost is recorded when the model alias has pricing |
| GJ02 | founder creates a dependency DAG and an automatic Kanboard Task | blocked child is not dispatched; completing the parent derives ready; exactly one Prefect flow and Omnigent Session reads the answer from Task Context and finishes with nonzero token evidence, plus cost when pricing is configured |
| GJ03 | founder asks the Cockpit Resident, creates unattended work, and receives external replies | one ordinary Hermes native Session calls OC MCP and performs an owner-visible, reversible Schedule write; a real schedule produces durable model output; the deployed Feishu WebSocket has durable consumed-message evidence; all use the one Resident identity/Home |

Two modes are deliberate:

- `contract`: deterministic, no model spend. Runs install, domain, browser, connector,
  fencing, and recovery contracts. Metered phases are reported as optional skips.
- `full`: strict and metered. A missing credential, binary, container, terminal,
  artifact, or external-adapter evidence is a failure. There are no accepted skips.

Every run writes one atomic receipt plus per-step logs under
`.oc/verification/<run>-golden/`. Secrets loaded from `.env` are redacted from
captured logs. All model workspaces are under an OS temporary root, have no Git
remote, and are removed unless `--keep` is explicit. Live Tasks and schedules use
unique request IDs; disposable fixtures are archived or deleted after evidence capture.

```bash
bash e2e/run.sh golden --mode contract
bash e2e/run.sh golden --mode full
bash e2e/run.sh golden --journey automation --mode full --keep
```

The `full` command is the architecture-release acceptance test. Capability
surface drift and boundary invariants remain separate commands because they are
fast black-box probes useful during diagnosis:

```bash
bash e2e/run.sh capability
bash e2e/run.sh boundary
```
