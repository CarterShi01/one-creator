# OC golden journeys

This is the release-level E2E harness for the three supported ways of using OC.
It complements unit/contract suites; it does not duplicate them or declare a
journey green merely because a process exited zero.

| ID | real user path | full-mode terminal proof |
|---|---|---|
| GJ01 | install a Hand, discover OC, use it in a repository, continue in a second Hand | native Claude/Codex install succeeds; both engines call the authenticated Contexture facade and create exact markers only in a no-remote disposable repo |
| GJ02 | founder creates an automatic Kanboard Task | Prefect completes one flow; Omnigent returns the exact marker with nonzero token/cost evidence; Task/flow/Session refs remain joined |
| GJ03 | Resident Hermes wakes without a terminal-attached Hand | a real schedule produces durable model output; a real Cockpit Panel relays Action Chat to Hermes and streams the terminal; the deployed Feishu WebSocket is connected with durable consumed-message evidence |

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
