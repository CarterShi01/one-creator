# OC deployment

One product, one runtime, two placements (ADR 0150,
[end-state design](../docs/briefs/oc-commercial-end-state-design.md)).

| | Local | Private cloud |
|---|---|---|
| Where | the person's own computer | the person's own Linux server |
| Reachable by | apps and Agents on that computer only (`127.0.0.1`) | any device or Agent the person authorizes (HTTPS) |
| Started by | the desktop application | systemd |
| Address | fixed loopback | the server's public IP, or the person's own domain — their choice |
| Needs | nothing else installed | a Linux server with systemd; ports 80/443 |

Both run the same bundle and the same data format; a backup made in one
restores in the other. There is no Docker, WSL, Nginx, PostgreSQL or Kanboard
in either. The OC provider only supplies account sign-in, membership and the
signed installer/update bytes; it never stores or relays a person's data or
traffic.

## The runtime (`native/`)

```text
supervisor ─┬─ oc-app            domain authority, /v1 human API, MCP, Web Workspace (SQLite)
            └─ edge              HTTPS on 443 — private cloud only (bundled Caddy)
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
| `native/protect.py` | compile the product into one native library per platform; no Python source ships |
| `native/native_loader.py` | the entry module of that library: resolves product module names to the code inside it |

Shared with both placements: `instance.py` (owner-private layout and identity),
`pairing.py` and `first_boot.py` (official account claim), `portable.py`
(POSIX/Windows file and lock rules), `product_sources.py` (which sources may
ship).

## Using it

Desktop: the application drives everything through `desktop/runtime.py`.

For a server, open the official website's `/#linux-headless` guide, select your
own machine/provider and supported Linux architecture, and supply its public
IPv4 or DNS name. A domain is optional. This deploys the private OC instance,
**not local Agent hosting**; the website does not purchase a VM or ask for cloud
AK/SK or a long-lived SSH private key.

The guide requires the live catalog to match the verified publication and
generates a bootstrap-checksummed command that invokes
`sudo bash -s -- --host '<validated-public-host>'`. It preserves the exact
bootstrap bytes, verifies SHA-256 before elevation and explicitly forwards the
chosen host through the existing installer to native `create --public-host`.
Do not substitute the catalog's legacy bare `curl | sudo bash` base command.
Native server installation currently has address discovery/prompt fallback, but
the website must not rely on it or confuse a local-only placement with a
publicly reachable server.

Installation asks for OS elevation because it creates the dedicated service
account, `/opt` runtime, systemd service and port-443 capability. Inbound TCP
80/443 must be available in both the security group and OS firewall; do not open
8787/8443 to the public. A started service is not proof of external TLS
reachability. Test the chosen IP/DNS from another machine with normal certificate
validation before treating installation as usable. IP issuance and short-lived
renewal remain real-cloud acceptance gates, not guarantees made by this guide.

The terminal shows the current official claim link; `sudo contextoctopus
finish-setup` resumes it after expiration, interruption or an official-service
outage without reinstalling. The website can also resume an already-installed
instance when no new installer catalog is available. The final client link
passes the exact HTTPS origin; the instance still performs its own
authentication. See the [private-cloud handbook](../docs/handbook/16-private-cloud.md)
for stage checks and failure recovery.

After that the product checks for updates every six hours with a randomized
delay. An account manager may also use System → 设置 → 版本更新 →
立即检查并更新. Both paths use the same root-owned updater: it accepts no URL,
path or command from the browser, fetches only the fixed official catalog,
verifies its pinned Ed25519 signature and digests, prepares while OC stays
online, performs a short switch, health-checks and rolls back on failure.
There is no repeated `sudo` step and no runtime path in the normal product
journey.

The `contextoctopus` command remains an administrator/recovery interface for
status, address, backup/restore, logs and uninstall; it is not part of normal
onboarding or routine updates.

After an address change, Agents and devices connected through the old address
must connect again with the new one.

An account manager can also see the address and the certificate, and move a
private-cloud OC to another IP or domain, in the product itself: System →
设置 → 访问地址 (`GET|POST /v1/system/address`). The running supervisor
applies that request by stopping its services, switching the address and
starting them again in the same process, so systemd sees no restart. Turning
an OC local-only, or a local one public, stays a decision made on the machine
with the `address` command.

The adjacent version page uses `GET|POST /v1/system/update`. POST writes only
an argument-free marker into a service-owned inbox. A root-owned systemd path
unit consumes it; the App cannot select or execute privileged bytes.

Development, from a checkout:

```bash
python ops/source_manager.py prepare --id contexture && uv sync
export PYTHONPATH=vendor/contexture:.
python -m deployment.native create --root /tmp/oc/instance
python -m deployment.native start  --root /tmp/oc/instance
```

## The product ships without source

A bundle never carries the product's Python sources (ADR 0153,
[design and measurements](../docs/briefs/protected-release-design.md)).
`build_bundle.py` stages the reviewed sources (`product_sources.py`) and then
`native/protect.py` replaces them:

```text
product/_oc_native.so (.pyd)     every natively compiled product module
product/<package>/__init__.pyc   placeholder that loads the library on first import
product/**/<module>.pyc          the few modules that must stay interpreted (no source)
product/product-protection.json  receipt: source digests, tiers, library digest, toolchain
```

Each module is translated to C by Cython and compiled by the pinned Zig
toolchain (`native/locks/protect.lock`), which cross-compiles all five
platforms from any build machine; no system compiler is needed. Results are
cached by content under `<cache>/protect/` (default `.gen/native-cache`), so a
release recompiles only the modules that changed: about 2–15 seconds for a
routine release, about five minutes per platform after a toolchain or Python
change. Which modules stay interpreted, which must be native, and the Plan
enforcement stamp are the `protection` section of
`product-source-manifest.json`.

`--source-product` keeps the sources for development; every release path
refuses such a bundle. In a protected build the Plan is always enforced and a
paid lease is accepted only when signed by an official key pinned in
`oc_app/modules/system/plan/application/access.py`. The key pair exists for paid
plans only: the official service signs a lease after payment, the product
verifies it; Free never involves it. `protect.py new-activation-key` creates a
key outside the repository and prints its entry; `protect.py pin` prints the
entry of an existing public key.

The bundled dependency environments sit on `PYTHONPATH`, where Python reads no
`.pth` files; `bundle.site_paths` adds the directories those files name
(pywin32 needs them, and the MCP SDK imports pywin32 on Windows).

## Releases

`official/build-official-release.sh` builds both Linux bundles, packages and
signs them; `official/publish-package.sh` sends the publication to the release
host (`release_host.py`, standard library only); `official/publish-personal-offer.sh`
verifies the public bytes and produces the official site's `install.sh` and
catalog. See [`official/README.md`](official/README.md). Desktop installers are
built by `frontend/client/host` and embed the same bundle.

## Tests

```bash
python -m unittest deployment.tests.test_native_runtime deployment.tests.test_native_release \
    deployment.tests.test_protect
python deployment/tests/check_product_staging.py --contexture-source "$PWD/vendor/contexture"
python -m unittest tools.verification.test_product_artifact_gate
# after changing the protection rules or the toolchain (both bundles for this machine):
python deployment/tests/check_protected_equivalence.py --protected <bundle> --source <source bundle>
# will the target system's loader accept the library? (any platform's bundle; needs `lief`)
python deployment/tests/check_native_linkage.py --bundle <bundle>
# everything above plus a live Instance, on one real machine, with a report:
python deployment/tests/validate_protected_bundle.py --work <dir> --report report.json
```

The build tests in `test_protect` compile a small product and run only where
`uv` is available and the pinned CPython archive of this platform is already
in the build cache.

What could not be verified on the development machine (Windows, real
certificates, systemd, front-end builds) is listed in the
[handoff checklist](../docs/briefs/local-native-runtime-handoff.md).
