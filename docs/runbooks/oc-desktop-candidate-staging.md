# OC desktop candidate staging

Status: implemented source contract; no staging host or candidate has been published by this validation branch.

This runbook connects one sealed desktop candidate to public acquisition testing
without rebuilding source and without changing either production origin. It is
the bridge between `OC signed desktop release candidate` and native/human
acceptance. It is not a production promotion procedure.

## Boundaries

- The candidate producer remains the only authority for Windows/macOS bytes,
  `release.json`, the built catalog and website output.
- `publication.json` binds every staged file to the candidate source SHA,
  workflow run, version and canonical build origin.
- Staging uses `/var/www/contextoctopus-staging`, never
  `/var/www/contextoctopus`.
- `oc.enjoyapier.cloud`, `contextoctopus.com`, `www.contextoctopus.com`, the
  existing `beijing-idea-factory` SSH alias and its reviewed public IP are
  rejected as staging targets.
- Publication never invokes Vite, npm build, electron-builder, Nginx mutation
  or a production rollback script.
- The staging server is acquisition-only. `/account` and private application
  routes deliberately return 404 unless a separately reviewed full application
  staging stack is provided. Do not report Account/SSO as tested by this lane.

## One-time isolated host contract

An operator must provision a separate HTTPS hostname and machine before loading
GitHub secrets. The hostname needs a valid certificate and must not be a DNS
alias for the production host. The deployment account owns these existing
directories and no broader web or Nginx path:

```text
/var/www/contextoctopus-staging/releases/
/var/www/contextoctopus-staging/receipts/
```

The host also needs Bash, GNU coreutils (`sha256sum`, `find`, `mv`) and
util-linux `flock`. The publisher verifies the complete uploaded `dist/` tree
again on the host before it can create a release or move `current`.

The dedicated TLS `server` includes the reviewed
`official/site/operations/contextoctopus.staging.nginx.conf`. That version-independent
snippet points only to the staging `current` symlink, blocks indexing, exposes an
anonymous `/api/me` projection, serves catalog/native files with fail-closed
physical-file checks and returns 404 for unknown downloads and application
routes. Validate `nginx -t` and the certificate before enabling the workflow.
The candidate publication operation itself never installs or reloads this file.

Create the protected GitHub Environment `oc-desktop-staging`, require an
operator approval, and define only these environment secrets:

- `OC_STAGING_SSH_PRIVATE_KEY`: staging-only key restricted to that account;
- `OC_STAGING_SSH_KNOWN_HOSTS`: pinned host-key line for that exact host.

The non-secret `staging_deploy_host` dispatch input is the one explicit
resolvable hostname or `user@hostname`. It is validated before Environment
approval and then used unchanged by the approved job.

The staging SSH account must not have production web-root ownership or a
production Nginx sudo capability.

## Candidate and staging sequence

1. Run `OC signed desktop release candidate` from the exact `master` commit.
   Record its run ID, source SHA, desktop version and candidate canonical origin.
2. Review its three native evidence artifacts and the closed publication
   manifest. Public repositories also receive a GitHub provenance attestation
   for the manifest.
3. Dispatch `OC desktop candidate staging acceptance` with those exact values,
   the separate staging HTTPS origin, staging-only SSH host, its explicit
   acquisition hostname allowlist and the confirmation `STAGE-CANDIDATE`.
4. The unprivileged preflight verifies that the run is a completed successful
   `OC signed desktop release candidate` dispatch from the same master SHA, then
   downloads and hashes its exact artifact. Approve the `oc-desktop-staging`
   Environment only after this job passes and the source/run/version/targets are
   reviewed. The approved job redownloads and reverifies the immutable artifact
   before loading the SSH key.
5. The publisher copies the already-built `dist/` tree, rejects unexpected or
   linked files, rehashes every file before and after the immutable release copy,
   then atomically moves only the staging `current` symlink. A pre-commit failure
   removes only files owned by that attempt and leaves the previous `current`;
   existing staging releases remain available.
6. Three independent browser jobs start at the staging HTTPS homepage and fully
   download/hash Windows x64, Mac Intel and Mac Apple Silicon artifacts against
   the sealed candidate descriptor. A catalog, redirect, header, range, link,
   size or SHA mismatch fails the workflow.
7. Run `OC public native acquisition validation` with the same candidate run ID,
   source SHA, version, candidate canonical origin, staging origin and acquisition
   allowlist, plus confirmation `RUN-PUBLIC-NATIVE`. Its unprivileged preflight
   and every native runner reverify the candidate artifact before executing the
   browser-downloaded bytes through signature/install/first-window/removal checks.
8. Only then allocate the interactive Windows 11, Intel Mac and Apple Silicon
   Mac lanes described in the acquisition-lab document.

For a local no-network review of an extracted Actions artifact, omit
`OC_STAGING_APPLY`:

```text
OC_STAGING_CANDIDATE_ROOT=/absolute/candidate \
OC_STAGING_SOURCE_SHA=<40-char-sha> \
OC_STAGING_RUN_ID=<candidate-run-id> \
OC_STAGING_VERSION=<version> \
OC_CANDIDATE_PUBLIC_ORIGIN=https://candidate-canonical.example/ \
OC_STAGING_PUBLIC_ORIGIN=https://candidate-staging.example/ \
OC_STAGING_ALLOWED_HOSTS=candidate-staging.example \
OC_STAGING_DEPLOY_HOST=deploy@candidate-host \
official/site/operations/publish-staging-candidate.sh
```

It prints a plan and performs no SSH call. Actual publication additionally
requires `OC_STAGING_APPLY=YES` and Environment approval.

## Failure and recovery

Failed browser acquisition is a staging release failure, never permission to
publish production. Keep its immutable directory and receipt for diagnosis. The
operator may point `/var/www/contextoctopus-staging/current` back to a previously
reviewed `releases/<candidate-id>` using the staging account, then repeat the
three browser gates. Never copy a staging symlink, receipt or Nginx snippet into
the production root.

The lane is complete only when the publication workflow, all three full browser
downloads, all three native lifecycle jobs and all three interactive journeys
refer to the same version, source SHA and artifact hashes.
