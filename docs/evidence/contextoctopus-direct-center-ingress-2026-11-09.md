# ContextOctopus direct customer-center ingress acceptance

Date: 2026-11-09

Status: the Linux customer center is reachable through customer-owned DNS and
TLS without the historical Beijing relay. Tencent Cloud control-plane evidence
for the public IP allocation and security-group rule IDs, the first Owner
claim, and native Windows/macOS acceptance remain open.

Design authority:

- [Local-first Personal product](../design/50-delivery/local-first-personal-product.md)
- [Local-first Personal delivery execution plan](../briefs/contextoctopus-local-first-personal-delivery-execution-plan.md)
- [Linux center acquisition](../design/50-delivery/linux-center-acquisition.md)

## Accepted topology

The official product plane and a user's center are independent deployments.
The Beijing release host owns only the website, Account and claim flow,
download catalog, immutable release files, and official OCI registry. It does
not proxy a customer's Workspace, Workbench, data, databases, or backups.

```text
official operator plane                         customer-controlled plane

oc.enjoyapier.cloud                             carter-oc.enjoyapier.cloud
website + Account + downloads + OCI             carter-studio.enjoyapier.cloud
          |                                                  |
          | signed release / identity handoff                | DNS A + TLS
          +------------------------------------------------->| current CVM
                                                             v
                                                    nginx on ports 80/443
                                                       |             |
                                                       v             v
                                                127.0.0.1:8787  127.0.0.1:6767
                                                   Workspace       Workbench
```

The current customer host is Tencent Cloud instance `ins-7p9z1sy6` in
`ap-singapore`, with private address `10.3.0.13` and observed public address
`43.156.82.236`. Public resolvers returned that address for both customer
hostnames. The allocation type and stable EIP resource ID cannot be proved
from inside the guest; the Tencent Cloud control-plane receipt remains a
required durability check.

## Direct-ingress evidence

The customer host runs a dedicated Nginx ingress named
`contextoctopus-direct-ingress`. It uses host networking but binds only
`10.3.0.13:80` and `10.3.0.13:443`. Product services remain loopback-only:

- `carter-oc.enjoyapier.cloud` proxies to the Workspace on
  `127.0.0.1:8787`;
- `carter-studio.enjoyapier.cloud` proxies to the Workbench on
  `127.0.0.1:6767`; and
- port 80 serves the ACME HTTP-01 path and redirects all other requests to
  HTTPS.

Let's Encrypt issued one SAN certificate for both names. Its validity is from
`2026-11-09 01:50:29 UTC` through `2027-02-07 01:50:28 UTC`. A user-level
systemd timer renews it. The temporary ACME bootstrap container was removed
after the final TLS ingress became healthy.

Independent requests from the Beijing host proved that DNS did not resolve to
the release host and that traffic reached the customer CVM directly:

| Check | Accepted result |
| --- | --- |
| `carter-oc.enjoyapier.cloud/healthz` | HTTP 200, `ok` |
| `carter-studio.enjoyapier.cloud/health` | HTTP 200, `{"status":"ok"}` |
| `carter-oc.enjoyapier.cloud/cockpit` | HTTP 200 |
| Workspace sign-in start | HTTP 302 to the official Account identity-handoff endpoint |

The sign-in redirect is an identity-plane relationship, not a data relay. The
Workspace and Workbench responses are served directly by the customer host.

## Release and installed-center evidence

The host runs the signed and website-published release
`0.2.2-rc.9-e42b6417c53d`, built from source revision
`db7118b478b3197a4c4c0707e90d6e0059faea31`. Its publication evidence is:

| Item | Value |
| --- | --- |
| Manifest SHA-256 | `e42b6417c53d2bd270da0bc318f2b4038a4a5f178f804fabce4252c9140995ec` |
| Manifest signature SHA-256 | `86fea26b7dca44596e5a10d1a05837467f66da5377874d768bce147b525375a7` |
| Installer launcher SHA-256 | `d07306c07eab0194cf16ec19f81381fdd798724f6054332c4bbe5f4fad6da9c8` |
| Linux release archive SHA-256 | `d2a00bec97a140a8fc1352d8f766d396bf988f030ee6d53ec87e93e1f16d9299` |
| Publication package SHA-256 | `35c9c4ef9cd9144ddd6f8e25b008abcd46a12e4bb216b9b4d8d099efdb58fa94` |

The public five-file check matched the exact bytes with no redirect and with
immutable cache headers. Anonymous exact-digest pulls verified all eight
release images from `oc.enjoyapier.cloud`; GHCR is not in the release chain.
The public catalog advertises rc.9 for Linux while correctly keeping Windows
and macOS unavailable.

All nine implementation containers are healthy. The stable connection
contract returns:

- endpoint `https://carter-oc.enjoyapier.cloud`;
- Workspace `https://carter-oc.enjoyapier.cloud/cockpit`;
- no embedded credential; and
- `owner_setup=required`.

The public-origin migration operation was
`9f6e7fe61785a34596e5309736e986ac`. It changed only the permitted host and
public-origin settings from the legacy relay names to the customer names; both
public preflights returned HTTP 200 and rollback was not required. The rc.8 to
rc.9 update operation was `10256aefe14f227cd7acfccea9f00f89`, also without
restore.

The post-migration backup operation was
`1557d378dcf12c938372c9d294fc8510`. Its all-service archive has SHA-256
`34cf28bf6b5bf42944bbbf4b8f3a95818a6c44e91d637ca627bcf7573129d151`,
contains 7,537 files and 315,455,025 payload bytes, and passed verification and
resume.

## Relay retirement and isolation evidence

The customer host's historical reverse-SSH unit
`contextoctopus-personal-ingress.service` is disabled and inactive. The Beijing
Nginx site now contains only `oc.enjoyapier.cloud`; its separate Omnigent relay
site is disabled. The exact pre-change Beijing configuration backup is:

`/home/deploy/contextoctopus-release-host-backups/20261109T025600Z-relay-retirement`

After retirement, the official health endpoint and release catalog remained
healthy, both new direct customer endpoints remained healthy, and the legacy
center hostnames no longer terminated valid TLS on the Beijing host. Their DNS
records should be deleted after the Tencent Cloud Agent identifies their exact
record IDs and confirms that they have no non-relay consumer.

The host also contains no running Hermes or OpenViking container, image,
volume, or systemd unit. OpenViking is intentionally outside the base Personal
runtime; the default local content adapter is used instead.

## Open acceptance items

1. Tencent Cloud must return the stable EIP resource ID for
   `43.156.82.236` and the exact security-group rule IDs proving that only
   TCP 80/443 are public for product ingress. Product ports and SSH must not be
   opened merely for ContextOctopus.
2. The first human Owner must complete the time-bounded Account claim. A claim
   is deliberately not pre-generated because it expires and must not create a
   second product credential.
3. The two legacy relay DNS names must be removed after their exact records and
   ownership are checked.
4. Signed Windows x64 and notarized macOS x64/arm64 packages still require
   native-machine publication and acceptance. Browser access to the center is
   available now; native desktop GA is not claimed.
