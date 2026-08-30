# OC Runner

> Compatibility lane: new Project Task automation is implemented by
> `automation.prefect_flows` and the opt-in `oc-work-automation` service.  This
> Runner remains for pre-migration WorkItem/Execution boards and must not be
> used by new `<project>/_work` boards.

This top-level component is the implementation authority for `oc run`.

- `oc_runner/` owns the hand-neutral runner and ACP drivers.
- `oc_runner.py` is the stable launcher installed at `~/.oc/runner/oc_runner.py`.
- `service/` contains the systemd and Windows service templates.
- `hands/runner/package/build_release.py` publishes the self-contained component;
  Distribution only transports it. The user manages it through Agent `/runner`;
  `oc runner install|authorize|configure|enable|disable|status` are Agent/Client
  protocol primitives (legacy `oc run install` remains an internal alias).

The runner is an outbound-only pull consumer of OC App's authenticated REST
machine contract. It owns no WorkItem/Card/DAG truth, publishes no service, and
remains disabled by default after installation. Starting it is a three-part
Agent transaction: Client privately issues a credential scoped to reviewed
Projects, Runner atomically writes explicit `runner_id`/Hand/workdir config,
then the service is enabled. Stopping persists `enabled:false` before stopping
the service, so a supervisor cannot silently restart an authorized worker.

It now provides:

- server-side `mode-a`/execution-policy claim gates and Prefect-serialized claims;
- credential-bound Activity heartbeat with health/capacity/active reporting;
- pre-claim Driver and workspace readiness checks plus stale-flow convergence;
- Prefect deployment workers, durable results and restart-safe HITL suspend/resume;
- per-Card Git worktree isolation by default;
- one ACP driver serving Hermes, Claude Code and Codex Gateway lanes. Vendor
  lanes remain fail-closed until their local machine explicitly enables them.

Card/DAG truth is stored in internal-only Kanboard; Prefect owns flow/run/HITL
truth. Their bundled web UIs are not exposed—Cockpit remains the user surface.

## Core-container deployment

`ops/compose/stack.yml` defines `oc-runner-hermes` as a process isolated from the
resident Hermes Agent while sharing its private Gateway network. Copy
`hands/runner/config/hermes-runner.example.yaml` to
`oc-runner-home/runner.yaml`, set `enabled: true`, configure a safe full clone
under `HANDS_WORKSPACE`, issue `OC_RUNNER_TOKEN`, then start/recreate that
service. Installation and authorization are separate; the committed default
does not claim work.

The Account Runner credential label must exactly equal the configured
`runner_id`. Configure a declared `hand_ref` as well: OC App uses both facts,
plus Activity freshness and the credential's Project list, for server-side
placement. The Worker reports every 30 seconds by default, below Activity's
90-second freshness window. A blocked Driver or workspace is reported with zero
claim readiness and no Card is acquired.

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
`claude-code-acp` or `codex-acp` and point `drivers.<name>.gateway.url` at an
ACP endpoint running beside that machine's official CLI login state. Runner
never reads or copies either credential store. Each config must still set a
distinct stable `runner_id` and remains `enabled:false` until its owner opts in.
