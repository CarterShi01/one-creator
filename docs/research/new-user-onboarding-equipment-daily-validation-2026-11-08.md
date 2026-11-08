---
doc: research
title: "New-user onboarding: equipment-aware daily validation plan"
last_reconciled: "2026-11-08"
---

# New-user onboarding: equipment-aware daily validation plan

> 📐 **设计深挖**：本文是 `604067ad` 时点、面向当前六台机器的验证研究快照，不是产品现状权威或发布通过声明。现行产品合同以 `docs/design/`、`docs/handbook/` 和对应 runbook 为准。

Date: 2026-11-08

Repository: `CarterShi01/one-creator`

Baseline: `604067ad` (`master`, equal to `origin/master` at review time)

## 1. Objective and boundary

This plan closes only the prerequisites for a new user to reach the product. It
does not validate the business functions inside the product.

The system under test is:

```text
anonymous acquisition
  -> initialize one Linux OC center
  -> claim the first Owner
  -> connect Windows/macOS viewers with the HTTPS origin
  -> give the selected OC instruction to an existing Agent
  -> authorize MCP
  -> optionally authorize managed execution separately
  -> prove restart, reconnect, revoke and safe uninstall boundaries
```

Excluded from this validation phase:

- Message behavior;
- Team behavior;
- Project creation and content;
- Work, Task, DAG and automation behavior;
- knowledge, Notebook and information behavior;
- business-data correctness beyond the minimum account, setup and connection
  surfaces needed to prove onboarding.

Agent success in this phase is therefore limited to `/api/setup`, MCP
`initialize`, MCP `tools/list`, machine/Agent readiness, and an optional empty
managed Session start/stop. A business tool call is not required and must not be
used to hide an incomplete connection.

## 2. New-user product path

The current product contract has one center and several windows into it:

```text
                            official website
                       /          |           \
              Linux bootstrap  Windows     macOS
                    |            client      client
                    v               \         /
             private OC center <--- HTTPS origin
                    |
              Claim as Owner
                    |
        copy the selected OC Agent instruction
                    |
             existing local Agent
                    |
       MCP consent -> notification consent -> managed consent
```

The following facts are independent and must never be collapsed into one green
badge:

1. public bytes are available and verified;
2. the Linux center is installed and ready;
3. the human is authenticated and admitted by the private Account;
4. a desktop viewer has selected the center;
5. an Agent has an MCP credential;
6. notification delivery is authorized;
7. managed Session execution is authorized and ready.

## 3. Equipment inventory and assigned roles

### 3.1 Observed Linux machines

| Machine | Observed resources | Current decision |
| --- | --- | --- |
| Current Linux `VM-0-13-ubuntu` | x86_64, 2 CPU, 7.4 GiB RAM, 20 GiB free, Docker 29.5.0, Compose 5.1.3 | Meets the revised 5 GiB / 20 GiB minimum with warnings. Use for source validation and one sequential disposable onboarding stack. Do not combine heavy frontend builds, full E2E and a live stack. |
| Beijing Linux `VM-0-15-ubuntu` / `211.159.154.240` | x86_64, 4 CPU, 3.6 GiB RAM, 19 GiB free, Docker 29.6.0, Compose 5.1.4; ports 80/443 and loopback 8787 occupied | Resize has not taken effect. It is the future durable center, but it is not install-ready. Preserve the existing service and identify the current 8787 owner before any product install. |

The Beijing target should be 4 vCPU, 16 GiB RAM and at least a 100 GB disk,
with at least 40 GiB shown free by the guest filesystem after resizing. The
cloud-console allocation and the Linux filesystem are two separate checks.

### 3.2 Client machines

| Machine | Stable role | State policy |
| --- | --- | --- |
| Windows workstation 1 | clean Windows 11 acquisition and installer lab | Restore a clean snapshot/profile. Do not retain production credentials after a run. |
| Windows workstation 2 | persistent Owner and Agent-enrollment machine | Keep one Owner browser profile and one Agent/runtime profile. Do not reset daily. |
| Windows laptop | ordinary viewer | Prefer no Docker, WSL or Agent dependency. Preserve it as evidence that a viewer remains lightweight. |
| Mac laptop | ordinary macOS viewer plus its actual native architecture | Keep the primary account viewer-only. Use a second macOS user for optional Agent experiments. |

One Mac covers only one architecture. Run `uname -m`: `arm64` proves Apple
Silicon and `x86_64` proves Intel. The other architecture still requires a
hosted, rented or borrowed real Mac before public native promotion.

If only one Windows device is Windows 11, that device owns the clean acquisition
lane. A Windows Server machine is not a substitute for the visible normal-user
installer journey.

## 4. Baseline observed at this snapshot

- The public homepage returns HTML successfully.
- `/downloads/catalog.json` returns `application/json`, version `0.2.1`, but all
  three native entries report `available: false` and `artifact-missing`.
- `/server/catalog.json` returns `application/json` with `status: unavailable`.
- `/install.sh` returns `text/x-shellscript` and exits nonzero after explaining
  that no Linux center release is published. It makes no changes.
- `deployment/personal-runtime.json` remains blocked on the official release and
  live ingress evidence.
- The complete local deployment suite passed at `604067ad`.
- Website validation passed 32 tests with one explicit native-artifact skip.

This is an honest acquisition state. The expected result today is a visible,
non-actionable unavailable state, not a successful installation. When signed
artifacts are published, the same daily path must change its expected state to
available and execute the remaining gates; no checklist text should be edited to
manufacture a pass.

## 5. The clear daily path

Every daily run uses one immutable identity:

```text
date + source SHA + website origin + server release/version + desktop version
```

A run stops at the first red gate. Later gates are `blocked`, not `passed` or
silently skipped.

### D0 — synchronize and record the candidate

Owner: current Linux.

```bash
git fetch origin master
git status --short --branch
git pull --ff-only origin master
git rev-parse HEAD
```

Pass:

- `master` equals `origin/master`;
- no tracked local change is mixed into the candidate;
- ignored or untracked artifacts are recorded and left untouched;
- the SHA is copied to the daily scorecard.

### D1 — anonymous public acquisition

Owner: current Linux for deterministic checks; Windows workstation 1 and Mac
laptop for the visible browser check.

Automated source gate:

```bash
npm --prefix website test
npm --prefix website run verify
```

Live endpoints:

```text
https://oc.enjoyapier.cloud/
https://oc.enjoyapier.cloud/downloads/catalog.json
https://oc.enjoyapier.cloud/server/catalog.json
https://oc.enjoyapier.cloud/install.sh
```

Visible checks:

1. open the homepage without a session;
2. confirm Windows, Mac Apple Silicon, Mac Intel and Linux-center states agree
   exactly with their catalogs;
3. confirm unavailable entries have no usable download/copy action;
4. confirm a catalog or installer path never returns an Account page or SPA
   fallback;
5. after publication, browser-download the machine's exact artifact and verify
   filename, size and SHA-256 before execution.

Pass in unavailable mode: the UI and scripts fail closed and make no change.

Pass in available mode: the exact signed release and native artifacts are
anonymously retrievable from approved same-origin routes.

### D2 — Linux initialization contract

Owner: current Linux. Run sequentially because it is a minimum-size host.

```bash
.venv/bin/python deployment/tests/test_server_acquisition.py
.venv/bin/python deployment/tests/test_server_bootstrap.py
.venv/bin/python deployment/tests/check_browser_onboarding.py
.venv/bin/python deployment/tests/selftest_deployment.py
```

When all exact Personal images are already present, the disposable live oracle
may run with its explicit guard:

```bash
OC_PERSONAL_COMPOSE_LIVE=1 \
  .venv/bin/python deployment/tests/live_personal_compose.py
```

The live oracle owns a unique Compose project and temporary instance and removes
only its own resources. It does not prove public acquisition, TLS, WorkOS or a
real Owner claim.

Pass:

- wrong platform, missing terminal, bad checksum, bad signature, mutable image,
  bad config and occupied owned port all fail before business state is written;
- a valid candidate creates only its explicit instance root and five-service
  project;
- model-provider secrets stay out of argv, logs and official Home;
- interruption is resumable rather than creating a second instance;
- the completion card contains address, Workspace, sign-in and Owner-setup
  status without credentials.

### D3 — durable center readiness

Owner: Beijing Linux after resizing and a pre-change snapshot.

This is a read-only daily test. Fresh install belongs to the first approved
release and later release candidates, not to every production morning.

Pass:

- guest reports at least 5 GiB RAM and 20 GiB free; the operating target is
  16 GiB and 40 GiB free;
- the existing `127.0.0.1:8787` owner is known before installation;
- HTTPS certificate and origin are valid;
- only HTTPS 443 is public; product 8787 is loopback and 8932 is private;
- the five declared services are healthy;
- status and diagnostics name the installed immutable release;
- Owner setup is `complete` before a viewer is called ready;
- the most recent backup receipt is present, without performing a destructive
  restore in the daily path.

### D4 — first Owner and viewer separation

Owners: Windows workstation 2 for Owner; Windows workstation 1 for clean viewer;
Windows and Mac laptops for durable ordinary viewers.

Owner path, executed for each disposable first-run candidate and once for the
production center:

1. open the fragment-based claim URL;
2. authenticate with the intended Owner identity;
3. review instance name, placement, version and key fingerprint;
4. claim exactly once;
5. enter through the private sign-in URL;
6. sign out, reload, and sign in again;
7. verify a second identity cannot repeat first-Owner bootstrap.

Clean Windows viewer path:

1. restore the clean Windows 11 snapshot/profile;
2. acquire the exact Windows artifact through Edge;
3. retain Mark-of-the-Web and review signer/SmartScreen;
4. install and choose **Connect existing OC**;
5. paste only the Beijing HTTPS origin;
6. verify reachability does not grant membership;
7. sign in, close, relaunch and recover the selected center;
8. uninstall and verify the remote center remains running.

Durable viewer path on Windows laptop and Mac:

1. launch the installed client;
2. verify the Beijing origin is restored;
3. verify server-offline state is retryable and never creates another center;
4. switch network, reconnect, sign out and sign in;
5. verify sign-out does not stop the center or revoke an independent Agent.

Viewer pass requires no Docker, WSL, local Agent, Provider credential or
workload token on the ordinary-user device.

### D5 — Agent-led enrollment

Owner: Windows workstation 2. Secondary POSIX coverage: current Linux. Optional
macOS coverage uses a second macOS account, not the clean viewer account.

Automated gate:

```bash
.venv/bin/python distribution/tests/selftest_agent_enrollment.py
.venv/bin/python distribution/tests/selftest_agent_adapters.py
.venv/bin/python distribution/tests/selftest_mcp_registration.py
.venv/bin/python distribution/tests/selftest_credential_lifecycle.py
.venv/bin/python distribution/tests/selftest_managed_unit_lifecycle.py
.venv/bin/python distribution/tests/selftest_oc_agent_cli.py
```

Human path:

1. in the selected private OC, open **System -> Access and permissions ->
   Connect Agent**;
2. copy the complete instruction and give it to an existing Codex or Claude
   Agent on Windows workstation 2;
3. require the Agent to retrieve the selected OC's `/api/setup` contract and
   repeat the normalized origin before doing anything;
4. complete device authorization in the browser and review machine, Agent and
   requested MCP scope;
5. verify MCP `initialize` and `tools/list` in a new Agent Session;
6. record `connected` independently from notification and managed readiness;
7. rerun enrollment and prove it reuses owned files, the admitted machine and an
   online Host instead of creating duplicates;
8. request managed execution separately, approve it separately, then start and
   stop one empty declared Session;
9. revoke the test machine and prove its subsequent access fails while the
   human viewer remains usable.

No Project, Work, Message or Team tool call is part of this gate.

### D6 — restart and ownership boundaries

Owners: all six machines, each only within its assigned role.

Daily non-destructive checks:

- restart/relaunch Windows and Mac viewers;
- restart a test Agent Session, not the production center;
- temporarily make the Beijing origin unreachable from a client and verify a
  retry state;
- reconnect and verify the exact selected center returns;
- verify viewer uninstall does not stop Beijing;
- verify viewer sign-out does not revoke Agent MCP;
- verify Agent revocation does not delete the viewer selection or private
  Account;
- verify repeated enrollment is idempotent.

Backup restore, release rollback, certificate renewal, production reboot and
native upgrade/uninstall evidence are weekly or release-candidate gates. Running
them destructively against the durable center every day would reduce iteration
speed and create unnecessary availability risk.

### D7 — publish one daily scorecard

Store local evidence under an ignored path such as:

```text
output/onboarding-daily/<YYYY-MM-DD>-<short-sha>/
```

Minimum scorecard:

| Field | Required value |
| --- | --- |
| source | full SHA and clean/dirty observation |
| acquisition | homepage, desktop catalog, server catalog and installer state |
| Linux contract | pass/fail plus first failed check |
| Beijing | resources, release, HTTPS and five-service readiness |
| Windows clean | unavailable or download/install/connect/relaunch result |
| Windows Agent | setup schema, MCP, notification and managed states separately |
| Windows laptop | viewer reconnect and sign-out boundary |
| Mac | architecture, acquisition and viewer reconnect |
| blocked | every downstream gate not executed because of an earlier red gate |
| duration | automated elapsed time and human elapsed time |

Daily green means every currently available gate passed and every unavailable or
blocked gate was reported truthfully. It does not mean the overall onboarding
pipeline is complete while public artifacts remain unavailable.

## 6. Parallel schedule for fast iteration

The daily path is parallelized by stable equipment role:

| Lane | Machine | Target human time |
| --- | --- | ---: |
| source/acquisition/deployment contracts | current Linux | automated, 10-20 min elapsed |
| durable-center readiness | Beijing Linux | 3 min |
| clean Windows acquisition | Windows workstation 1 | 10-15 min when artifacts exist; 3 min unavailable check today |
| Owner and Agent enrollment | Windows workstation 2 | 5-10 min |
| ordinary Windows viewer | Windows laptop | 5 min |
| ordinary Mac viewer | Mac laptop | 5 min |

The target wall-clock time is about 20 minutes because the hardware lanes run in
parallel. The current Linux machine must remain sequential internally because it
has only two CPUs and little disk headroom.

## 7. Release-candidate-only depth

The following are required before public promotion but are deliberately outside
the daily durable-center path:

- real fresh Linux install from the public command on amd64 and arm64;
- visible Windows NSIS, SmartScreen, upgrade and data-preserving uninstall;
- visible Safari/Finder, quarantine, Gatekeeper, upgrade and uninstall on Intel
  and Apple Silicon Macs;
- first-Owner interruption and `finish-setup` recovery against a disposable
  instance;
- backup, isolated restore, explicit cutover and rollback rehearsal;
- certificate issuance/renewal and host reboot;
- signed candidate staging plus full browser download and hash on all three
  native targets.

Windows workstation 1 is the owned interactive Windows lane. The Mac laptop is
the owned lane for its architecture. A second real Mac architecture remains an
external lab requirement.

## 8. Exit criteria before internal product testing

This onboarding prerequisite phase is complete only when one exact release has
all of the following evidence:

1. public Linux and native catalogs are available and byte-verifiable;
2. a clean Linux host initializes one center from the public command;
3. first-Owner claim and repeat login pass;
4. Beijing runs the same immutable release at the required capacity;
5. clean Windows and Mac viewers connect using only the HTTPS origin;
6. Windows and Mac durable viewers survive relaunch, network loss and sign-out;
7. an existing Agent completes `/api/setup`, device authorization, MCP
   `initialize` and `tools/list`;
8. managed execution, when requested, is a separate approved and observable
   state;
9. retry, duplicate enrollment, disconnect, revoke and uninstall boundaries are
   correct;
10. the missing Mac architecture and Windows 11 OS-security journeys pass;
11. the daily scorecard has no unexplained skip, false green or downstream test
    run after an upstream red gate.

Only after these gates are green should validation move to Message, Team,
Project, Work or any other internal business function.

## 9. Canonical references

- `docs/design/50-delivery/linux-center-acquisition.md`
- `docs/design/50-delivery/instance-deployment.md`
- `docs/design/50-delivery/hand-installation.md`
- `docs/briefs/oc-agent-led-entry-design.md`
- `docs/handbook/00-start-here.md`
- `docs/handbook/01-account.md`
- `docs/handbook/02-connect-machine.md`
- `deployment/README.md`
- `desktop/README.md`
- `distribution/README.md`
- `website/README.md`
- `docs/runbooks/oc-linux-center-publication.md`
- `docs/runbooks/oc-desktop-interactive-acceptance.md`
