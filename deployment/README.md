# OC deployment

One product, one runtime, two placements (ADR 0150,
[end-state design](../docs/briefs/oc-commercial-end-state-design.md)).

| | Local | Private cloud |
|---|---|---|
| Where | the person's own computer | the person's own Linux server |
| Reachable by | apps and Agents on that computer only (`127.0.0.1`) | any device or Agent the person authorizes (HTTPS) |
| Started by | the desktop application | systemd |
| Address | fixed loopback | the server's public IP, or the person's own domain — their choice |
| Needs | nothing else installed | a Linux server with systemd; ports 80/443, plus 8443 unless Workbench uses a second DNS name on 443 |

Both run the same bundle and the same data format; a backup made in one
restores in the other. There is no Docker, WSL, Nginx, PostgreSQL or Kanboard
in either. The OC provider only supplies account sign-in, membership and the
signed installer/update bytes; it never stores or relays a person's data or
traffic.

## The runtime (`native/`)

```text
supervisor ─┬─ oc-app            domain authority, /v1 human API, MCP, Web Workspace
            ├─ omnigent-server   Workbench and execution sessions      (SQLite)
            ├─ prefect-server    automation orchestration              (SQLite)
            ├─ work-automation   product automation worker
            └─ edge              HTTPS on 443 + Workbench on 8443 or a second DNS name on 443 — private cloud only (bundled Caddy)
```

Every service listens on loopback. In a private-cloud placement the edge is the
only public listener; it obtains and renews its certificate directly from the
certificate authority (a short-lived IP certificate for a bare IP, default
automatic HTTPS for a domain). On a NAT-ed server it binds only the concrete
host interface detected during installation, so an unrelated Tailscale Serve
listener can keep the same port on its own interface.

| Module | Role |
|---|---|
| `native/bundle.py` | locate the bundled runtime (interpreter, environments, web builds, edge) |
| `native/state.py` | Instance placement, ports, public address, machine secrets |
| `native/services.py` | the exact process environment of every service; the edge configuration |
| `native/supervisor.py` | start order, health, crash restart, stop; single-instance lock |
| `native/control.py` | create / start / stop / status / doctor / address / first-Owner claim |
| `native/lifecycle.py` | backup, restore, uninstall |
| `native/server.py` | the root-side server command: service user, systemd unit, update with rollback |
| `native/release.py` | signed runtime releases, `install.sh`, the updater |
| `native/build_bundle.py` | assemble a bundle for one platform from hash-locked inputs (`native/locks/`) |

Shared with both placements: `instance.py` (owner-private layout and identity),
`pairing.py` and `first_boot.py` (official account claim), `portable.py`
(POSIX/Windows file and lock rules), `product_sources.py` (which sources may
ship).

## Using it

Desktop: the application drives everything through `desktop/runtime.py`.

Server (installed by `curl -fsSL https://oc.enjoyapier.cloud/install.sh | sudo bash`):

```bash
contextoctopus status                 # is it running, at which address
contextoctopus address                # show the address
sudo contextoctopus address oc.example.com   # switch to a domain (or to an IP)
sudo contextoctopus backup            # one archive with everything
sudo contextoctopus restore --archive <file> --confirm
sudo contextoctopus update            # fetch, verify and switch; rolls back on failure
sudo contextoctopus uninstall --confirm      # keeps data unless --delete-data
```

After an address change, Agents and devices connected through the old address
must connect again with the new one.

An account manager can also see the address and the certificate, and move a
private-cloud OC to another IP or domain, in the product itself: System →
接入与权限 → 访问地址 (`GET|POST /v1/system/address`). The running supervisor
applies that request by stopping its services, switching the address and
starting them again in the same process, so systemd sees no restart. Turning
an OC local-only, or a local one public, stays a decision made on the machine
with the `address` command.

Development, from a checkout:

```bash
python ops/source_manager.py prepare --id contexture && uv sync
export PYTHONPATH=vendor/contexture:. OC_NATIVE_OMNIGENT_PYTHON=<python with the Omnigent wheel>
python -m deployment.native create --root /tmp/oc/instance
python -m deployment.native start  --root /tmp/oc/instance
```

## Releases

`official/build-official-release.sh` builds both Linux bundles, packages and
signs them; `official/publish-package.sh` sends the publication to the release
host (`release_host.py`, standard library only); `official/publish-personal-offer.sh`
verifies the public bytes and produces the official site's `install.sh` and
catalog. See [`official/README.md`](official/README.md). Desktop installers are
built by `frontend/client/host` and embed the same bundle.

## Tests

```bash
python -m unittest deployment.tests.test_native_runtime deployment.tests.test_native_release
python deployment/tests/check_product_staging.py --contexture-source "$PWD/vendor/contexture"
python -m unittest tools.verification.test_product_artifact_gate
```

What could not be verified on the development machine (Windows, real
certificates, systemd, front-end builds) is listed in the
[handoff checklist](../docs/briefs/local-native-runtime-handoff.md).
