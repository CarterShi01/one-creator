#!/usr/bin/env bash
# Publish only a previously sealed candidate to an isolated, pre-provisioned
# staging document root. This script never rebuilds source or changes Nginx.
set -euo pipefail

WEBSITE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NODE="${OC_STAGING_NODE:-node}"
CANDIDATE_ROOT="${OC_STAGING_CANDIDATE_ROOT:?OC_STAGING_CANDIDATE_ROOT is required}"
DEPLOY_HOST="${OC_STAGING_DEPLOY_HOST:?OC_STAGING_DEPLOY_HOST is required}"
MANIFEST="$CANDIDATE_ROOT/test-results/release-candidate/publication.json"

for command in "$NODE" ssh scp tar; do
  command -v "$command" >/dev/null 2>&1 || { echo "$command is required" >&2; exit 1; }
done

PLAN="$($NODE "$WEBSITE_ROOT/scripts/check-staging-candidate.mjs")"
CANDIDATE_ID="$(PLAN="$PLAN" "$NODE" -e '
const plan = JSON.parse(process.env.PLAN);
if (plan.schema !== "oc.desktop-staging-publication-plan/1" || !/^[A-Za-z0-9._-]+$/.test(plan.candidate_id)) process.exit(2);
process.stdout.write(plan.candidate_id);
')"

if [[ "${OC_STAGING_APPLY:-}" != "YES" ]]; then
  printf 'PLAN: verified %s for isolated staging; no network or remote state changed\n' "$CANDIDATE_ID"
  exit 0
fi

REMOTE_STAGE="$(ssh "$DEPLOY_HOST" 'mktemp -d /home/deploy/contextoctopus-staging-upload.XXXXXX')"
if [[ ! "$REMOTE_STAGE" =~ ^/home/deploy/contextoctopus-staging-upload\.[A-Za-z0-9]+$ ]]; then
  echo "unexpected remote staging path: $REMOTE_STAGE" >&2
  exit 3
fi

cleanup() {
  ssh "$DEPLOY_HOST" "find '$REMOTE_STAGE' -mindepth 1 -delete && rmdir '$REMOTE_STAGE'" >/dev/null 2>&1 || true
}
trap cleanup EXIT

tar -C "$CANDIDATE_ROOT/dist" -czf - . | ssh "$DEPLOY_HOST" "tar -xzf - -C '$REMOTE_STAGE'"
scp "$MANIFEST" "$DEPLOY_HOST:$REMOTE_STAGE/.oc-publication.json"
OC_DESKTOP_CANDIDATE_ROOT="$CANDIDATE_ROOT" \
OC_DESKTOP_CANDIDATE_SOURCE_SHA="$OC_STAGING_SOURCE_SHA" \
OC_DESKTOP_CANDIDATE_RUN_ID="$OC_STAGING_RUN_ID" \
OC_DESKTOP_CANDIDATE_VERSION="$OC_STAGING_VERSION" \
OC_DESKTOP_CANDIDATE_PUBLIC_ORIGIN="$OC_CANDIDATE_PUBLIC_ORIGIN" \
  "$NODE" "$WEBSITE_ROOT/scripts/release-candidate-publication.mjs" dist-checksums \
  | ssh "$DEPLOY_HOST" "umask 077 && cat > '$REMOTE_STAGE/.oc-dist.sha256'"

ssh "$DEPLOY_HOST" "CANDIDATE_ID='$CANDIDATE_ID' REMOTE_STAGE='$REMOTE_STAGE' bash -s" \
  < "$WEBSITE_ROOT/operations/install-staging-candidate.sh"

printf 'published sealed candidate %s to isolated staging host %s\n' "$CANDIDATE_ID" "$DEPLOY_HOST"
printf 'run the public acquisition gate against %s before any native installation\n' "$OC_STAGING_PUBLIC_ORIGIN"
