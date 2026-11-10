# OC Autopilot 官网获取、认证与 Onboarding 设计

Date: 2026-11-10
Status: implementing on the deployment-test machine
Related: [ADR 0155](../adr/0155-oc-autopilot-on-agent-machines.md) ·
[Autopilot handoff](oc-autopilot-handoff.md) ·
[private-preview acquisition](../adr/0152-public-acquisition-stays-closed-until-protected-release.md)

## 1. Product boundary

OC now has two independent downloads from the product's own official website:

| Product | Runs where | Official entry | Authority after installation |
| --- | --- | --- | --- |
| OC center | the user's computer or Linux cloud server | `/install.sh` | that OC's own Owner, session and data |
| OC Autopilot | a developer machine where Code Agents are already signed in | `/autopilot/install.sh` | one machine credential issued by the selected OC |

The official website distributes bytes and owns the temporary preview gate. It
does not proxy a customer's OC and never becomes Autopilot's task authority.
Autopilot is optional and is not embedded into the center runtime. Its slim
Omnigent is loopback-only on the developer machine; it is not a central service.
Prefect and retired Hermes do not return.

The customer install path has no GHCR, GitHub Release, container registry,
Docker or Nginx dependency. A pinned upstream source may be fetched on the
controlled build machine, but every customer byte comes from
`https://oc.enjoyapier.cloud`.

## 2. Two separate credentials

The two gates must not be confused or merged:

1. **Official-site preview admission.** The public bootstrap contains no product
   archive. It reads the shared preview code silently from `/dev/tty`, posts it
   to `/api/preview/access` over HTTPS, stores the signed HttpOnly-equivalent
   download cookie only in a mode-0700 temporary directory and deletes it on
   exit. Manifest and archive requests require that cookie.
2. **Selected-OC machine registration.** A signed-in OC Owner creates a
   single-use, one-hour Autopilot install code. The installer spends it once at
   that OC's `/v1/account/autopilot/register`; the machine then stores a
   revocable long-lived machine credential with owner-only permissions. The
   official website never sees this code or machine credential.

The registration code may appear in the copied one-line command, like a
self-hosted CI runner registration token. It is not a reusable password: the
first successful exchange consumes it, replay returns 401, and removing the
machine revokes the resulting credential. A future UI may move it to a second
hidden terminal prompt without changing the server protocol.

## 3. Publication layout

```text
https://oc.enjoyapier.cloud/autopilot/install.sh        public bootstrap only
https://oc.enjoyapier.cloud/autopilot/release.json      preview session required
https://oc.enjoyapier.cloud/autopilot/release.json.sig  preview session required
https://oc.enjoyapier.cloud/autopilot/oc-autopilot-<version>.tar.gz
                                                        preview session required
```

`release.json` binds the semantic version, full one-creator source revision,
pinned Omnigent revision, archive filename, size and SHA-256. The controlled
release key signs it. The bootstrap pins the public key, verifies the detached
Ed25519 signature before using manifest fields, then verifies the complete
archive size and digest before extraction. Unknown files, directory listing,
incoming staging paths and mutable version aliases fail closed.

Production storage uses an immutable release directory and one atomic `current`
symlink. Nginx serves the exact bootstrap separately and lets the existing
server-level preview `auth_request` protect metadata and archive bytes. Removing
the preview code later is an explicit release decision; no package rebuild or
Autopilot registration redesign is needed.

## 4. End-to-end onboarding

```text
official preview code
  -> official website
  -> install/upgrade center OC
  -> Owner signs in to that OC through official identity handoff
  -> Agent / Autopilot / Add machine
  -> OC issues one-time registration code
  -> developer machine runs official Autopilot bootstrap
  -> official preview cookie authorizes signed archive download
  -> selected OC consumes registration code and issues machine credential
  -> Autopilot starts as the user's service and reports machine + ready Agents
  -> Owner creates an unattended Task
  -> matching Agent claims, reports, submits
  -> Owner can stop work or remove machine; credential then fails closed
```

Normal MCP enrollment remains independent: a developer who wants only an Agent
to use OC does not install Autopilot.

## 5. Delivery plan and acceptance

1. Rebase on final `master`; run OC Autopilot, account-registration, work lease,
   frontend and official-site gates.
2. Make the Autopilot bootstrap use the official preview session; seal the
   archive with source-bound signed metadata; add tamper, replay and route tests.
3. Add an atomic official-host publisher and preview-gated Nginx routes. Publish
   no source bytes before these checks pass.
4. Publish the newest protected center release; deploy it to the test center and
   confirm `/api/setup.autopilot` names only supported non-retired Agents.
5. From a clean user home, acquire Autopilot from the official URL, spend a real
   one-time code, confirm service/doctor/machine-online, replay rejection and
   credential revocation.
6. Run at least one real Claude or Codex unattended Task through claim, progress,
   acceptance and submit; also exercise stop/restart. If an Agent login or paid
   quota is unavailable, record that as an external gate and still complete the
   real registration, engine-health and scripted real-OC contract.
7. Re-run the original newcomer path from website preview through center claim,
   workspace sign-in, Autopilot add-machine and first Task. Record versions,
   sizes, elapsed times, hashes and rollback points in one evidence document.

The private-preview channel is acceptable only when anonymous requests cannot
obtain product bytes, the shared preview code never appears in committed files
or access URLs, the selected-OC token is single-use, and every installed byte is
bound to the final master revision.
