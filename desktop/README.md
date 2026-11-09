# OC host-control facade (`desktop`)

This Python package is the local control facade that the OC desktop client
ships inside its installer and that the headless installer uses on servers:
it checks prerequisites, establishes or connects an OC, starts and stops the
local server, and prepares uninstall. It never serves a user interface.

| File | Role |
|---|---|
| `runtime.py` | The facade: a closed JSON-over-stdio action set (`status`, `doctor`, `create`, `connect-view`, `start`, `stop`, `disconnect-view`, `owner-continue`, `prepare-uninstall`, `account-service`) |
| `build_runtime.py` | Freezes the facade with PyInstaller into `<build-root>/runtime/oc-runtime` (the Electron host passes `frontend/client/host/build`) |
| `bundle_check.py` | Self-check of a frozen bundle |
| `verify_personal_release.py` | Verifies approved Personal release inputs |
| `runtime_tests/` | Python tests (`python -m unittest discover -s desktop/runtime_tests -t .`) |

The Electron host that calls this facade over stdio lives at
[`frontend/client/host`](../frontend/client/host/README.md); the interface it
shows is [`frontend/client`](../frontend/client/README.md).

Server payloads never import this package (`payload_forbidden_import_roots` in
`deployment/product-source-manifest.json`).
