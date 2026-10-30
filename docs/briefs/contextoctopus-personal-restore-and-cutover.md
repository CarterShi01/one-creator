# ContextOctopus Personal restore and cutover

Status: implementation contract

## The one user flow

Personal recovery has two actions and no operator-authored Docker commands:

1. **Restore** — select a verified backup. ContextOctopus restores every data
   owner into an isolated runtime, starts the exact signed release images, and
   checks Account, Project, Work, Experts, and OpenViking through the running
   product.
2. **Switch to verified restore** — shown only after every check passes. One
   confirmation performs a short maintenance cutover. A failed start or probe
   automatically puts the original data back and restarts the original
   Instance.

“Restore preview” is a status, not a new product object. The durable objects
remain Account, Instance, Plan, and Component.

## Why owner verification is not enough

The Personal data plane has three independent recovery owners:

| Owner | Authority restored | Runtime proof |
| --- | --- | --- |
| `oc-owned` | Account, Project, Team/Experts, plan and other OC SQLite state | authenticated Account session; Project and Experts queries |
| `kanboard-owned` | Work projects, tasks, comments and attachments | Work board query through OC App and Kanboard JSON-RPC |
| `openviking-content` | Project resources and Task context | fresh provider binding plus root read and, when a Project exists, Project Resource query |

A checksum proves bytes, not that the release can compose them. Therefore a
restore cannot be switchable until the exact release images have passed the
runtime probes above.

## Isolated runtime

The restore operation creates one mode-0700 operation directory. It starts a
temporary private Docker network with the signed OpenViking, Kanboard and OC
App images. It publishes no host port and opens no LAN or public listener; the
user-controlled host remains inside the trusted Instance boundary.
OpenViking retains outbound access to the model endpoint that the owner already
configured, because content readiness cannot be verified without it. The
candidate has no restart policy.

OpenViking recovery is special. Its coordination binding intentionally pins
endpoint, root and credential. The restore runtime therefore:

1. starts an empty OpenViking data root with the Instance's reviewed server
   configuration;
2. provisions the same Instance account inside that isolated provider;
3. derives the existing offline destination-approval digest from the trusted
   capture receipt and frozen source declaration;
4. imports and reads back the backup through the public OpenViking API;
5. mounts the newly generated isolated coordination binding into OC App.

No source credential is reused as a destination credential, no binding JSON is
edited, and no live data directory is mounted into the candidate runtime.

The probe runs inside OC App. Its short-lived Account token never leaves the
container. The retained receipt contains only pass/fail, schema versions and
bounded counts—never names, content, credentials, response bodies, container
logs or absolute paths.

After probing, all temporary containers and the network are removed. Restored
data and evidence remain stopped in the operation directory.

## Explicit cutover and automatic rollback

Cutover accepts only the exact successful restore operation ID as confirmation.
Under the Instance maintenance lock it:

1. stops and drains the five-service Personal stack;
2. returns Kanboard data to the non-root Instance owner;
3. durably moves the three live roots into the operation's rollback directory;
4. moves the three verified roots into the canonical data locations;
5. starts only OpenViking, provisions the Instance user, and creates a **new**
   coordination binding for the canonical `172.30.0.3` endpoint;
6. starts the complete stack and repeats the same business probes.

If any step after the first move fails, the installer stops the partial stack,
retains the failed candidate roots, restores all original roots and the prior
OpenViking client credential, then starts and probes the original stack. A
cutover is reported as rolled back only if that final original-runtime probe
passes. Otherwise it reports `manual-recovery-required`; it never claims that
the Instance is healthy.

Success retains the former live roots in the private operation directory. Their
removal is a separate retention-policy action, never part of cutover.

## State machine

```text
verified backup
  -> restoring owners
  -> isolated runtime starting
  -> business probes passed
  -> awaiting one confirmation
  -> maintenance cutover
       -> live probes passed -> switched
       -> any failure -> automatic rollback -> original probes passed
                                         \-> manual recovery required
```

Only `business probes passed` permits cutover. A process crash, missing receipt,
changed release, changed Instance, unsafe directory, incomplete owner set, or
stale confirmation fails closed.

## Security and custody

- Business data stays on the user's machine and selected backup target.
- All images come from the verified, digest-pinned Personal release.
- Candidate services use an operation-owned private network and publish no
  host port. Outbound access remains available only for configured provider
  dependencies such as the owner's model endpoint.
- Secrets are passed through mode-0600 files, never command arguments or
  receipts.
- The candidate is read-only at the product API. Restore import is the only
  business-data mutation before confirmation.
- The official Home may display status and entitlement, but does not receive
  backup data, probe bodies, private paths or credentials.

## Acceptance gates

- Unit tests cover destination approval, command boundaries, receipt
  redaction, candidate failure, cutover success and every rollback phase.
- The complete deployment self-test remains green.
- A Linux Docker test restores real SQLite/Kanboard attachment/OpenViking
  content, runs the exact images, performs business probes, cuts over, and
  verifies the original runtime can be restored after an injected failure.
- The Personal release gate removed `restore-business-probes` only after the
  non-empty runtime, successful cutover and injected-failure rollback drills
  above became executable evidence. Remote ingress and the first official
  signed release remain independent blockers.
