# Task Protocol Domain

`task/` defines the system-level Task contract. It does not store Task
instances and does not host a service.

The public Python boundary will be `task.materialize.api`. Runtime consumers
must not import modules below `task/materialize/model` directly.

Current implementation phase: P1 contract and conformance only. The Task Store,
Brain MCP tools, backend adapters, and Cockpit projections are implemented in
later phases.

Run the contract gate from the repository root:

```powershell
python task/materialize/model/validate_task_plane.py
python task/materialize/tests/selftest_task_contract.py
```

Refresh generated artifacts only from the pinned proto and verify the hash:

```powershell
python task/materialize/compile/gen-contracts.py --fetch
python task/materialize/compile/gen-contracts.py --fetch --check
```

The optional official SDK oracle runs under Python 3.10+ with exactly
`a2a-sdk==1.1.2`. It is a build-time conformance check, not a Brain dependency.
