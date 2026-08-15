# OC Runner

This top-level component is the implementation authority for `oc run`.

- `oc_runner/` owns the hand-neutral runner and ACP drivers.
- `oc_runner.py` is the stable launcher installed at `~/.oc/runner/oc_runner.py`.
- `service/` contains the systemd and Windows service templates.
- `runner/package/build_release.py` publishes the self-contained component;
  Distribution only transports it. Install with `oc runner install` (legacy
  `oc run install` remains an alias).

The runner is a pull consumer of Brain MCP. It owns no WorkItem/Card/DAG truth
and remains disabled by default after installation.

It now provides:

- server-side `mode-a`/execution-policy claim gates and capacity-aware leasing;
- bounded cross-project workers with explicit lease renewal;
- durable external execution checkpoints and HITL hot/cold recovery;
- per-Card Git worktree isolation by default;
- Hermes, Claude Code and Codex ACP/Gateway lanes, plus official
  machine-readable local CLI lanes (`claude -p` / `codex exec`). Vendor lanes
  remain fail-closed until their local machine explicitly enables them.

## Core-container deployment

`docker-compose.yml` defines `oc-runner-hermes` as a process isolated from the
resident Hermes Agent while sharing its private Gateway network. Copy
`runner/config/hermes-runner.example.yaml` to
`oc-runner-home/runner.yaml`, set `enabled: true`, configure a safe full clone
under `HANDS_WORKSPACE`, issue `OC_RUNNER_TOKEN`, then start/recreate that
service. Installation and authorization are separate; the committed default
does not claim work.

## Multiple local login-state nodes

One host can expose its Claude Code and Codex login states as two independent
Runner Nodes without copying either credential store. Use separate
`~/.oc/runner-<name>.yaml` and `~/.oc/runner-<name>.env` files, then enable the
templated user service:

```text
systemctl --user enable --now oc-run@claude
systemctl --user enable --now oc-run@codex
```

The template sets an independent config and state path for each Node. Select
`claude-code-print` or `codex-exec`; both use supported non-interactive JSON
interfaces, never drive an interactive TUI, and default to cached local auth
with provider API-key environment variables removed. Each config must still
set a distinct stable `runner_id` and remains `enabled:false` until its owner
explicitly opts in.

`codex-exec` also runs a no-model sandbox preflight before claiming a Card. If
Ubuntu 24.04 reports a bubblewrap user-namespace denial, install the narrow
profile shipped at `runner/security/oc-codex-runner.apparmor` and reload
AppArmor (`sudo apparmor_parser -r -K ...`). This grants `userns` only to the
Codex native binary; do not disable the host-wide AppArmor userns restriction
or replace `workspace-write` with `danger-full-access`. A lane-specific Codex
config can be selected with `drivers.codex-exec.profile`.
