# OC host-control facade (`desktop`)

This Python package is the local control facade that the OC desktop client
ships inside its installer and that the headless installer uses on servers:
it checks prerequisites, establishes or connects an OC, starts and stops the
local server, and prepares uninstall. It never serves a user interface.

| File | Role |
|---|---|
| `runtime.py` | The facade: a closed JSON-over-stdio action set (`status`, `doctor`, `create`, `connect-view`, `start`, `stop`, `disconnect-view`, `owner-continue`, `prepare-uninstall`, `account-service`). The local center is driven through [`deployment.native`](../deployment/native/__init__.py); creating it needs only consent and is resumable |
| `bundle_check.py` | Self-check used by the legacy WSL product bridge |
| `runtime_tests/` | Python tests (`python -m unittest desktop.runtime_tests.test_runtime`, one module at a time) |

The packaged application runs this facade with its bundled interpreter
(`resources/runtime/python`, see `deployment/native/build_bundle.py`); there is
no frozen executable any more.

The Electron host that calls this facade over stdio lives at
[`frontend/client/host`](../frontend/client/host/README.md); the interface it
shows is [`frontend/client`](../frontend/client/README.md).

Server payloads never import this package (`payload_forbidden_import_roots` in
`deployment/product-source-manifest.json`).
