#!/usr/bin/env bash
set -euo pipefail

# Run inside the resident Hermes environment after the shared storage adapter
# can export one Project graph as JSON. This script intentionally refuses to
# create a cron against a missing/unreadable export.

usage() {
  echo "usage: $0 [--dry-run] <project-slug> <absolute-graph-export.json> [schedule]" >&2
}

DRY_RUN=0
if [[ "${1:-}" == "--dry-run" ]]; then
  DRY_RUN=1
  shift
fi

PROJECT="${1:-}"
GRAPH_EXPORT="${2:-}"
SCHEDULE="${3:-0 3 * * *}"
if [[ -z "$PROJECT" || -z "$GRAPH_EXPORT" ]]; then
  usage
  exit 2
fi
if [[ ! "$PROJECT" =~ ^[a-z0-9]$|^[a-z0-9][a-z0-9._-]{0,62}[a-z0-9]$ ]]; then
  echo "invalid project slug: $PROJECT" >&2
  exit 2
fi
if [[ "$GRAPH_EXPORT" != /* || ! -r "$GRAPH_EXPORT" ]]; then
  echo "project-intent storage/export is not ready: $GRAPH_EXPORT" >&2
  echo "No cron was created. Finish the shared WorkItem/Backlog storage migration first." >&2
  exit 3
fi
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
PROMPT_FILE="$REPO_ROOT/distribution/lifecycle/hermes/resources/project_intent_dream.md"
PYTHONPATH="$REPO_ROOT" python3 -m oc_app.hosts.cli.project_intent_dream \
  --project "$PROJECT" --input "$GRAPH_EXPORT" >/dev/null
PROMPT="$(<"$PROMPT_FILE")"
PROMPT="${PROMPT//\{\{PROJECT\}\}/$PROJECT}"
PROMPT="${PROMPT//\{\{GRAPH_EXPORT\}\}/$GRAPH_EXPORT}"
JOB_NAME="project-intent-dream:$PROJECT"

if [[ "$DRY_RUN" == "1" ]]; then
  echo "ready: hermes cron create <schedule> <prompt> --profile project-intent-manager --name $JOB_NAME --workdir $REPO_ROOT"
  echo "schedule: $SCHEDULE"
  exit 0
fi

if ! command -v hermes >/dev/null 2>&1; then
  echo "hermes CLI is required; run this inside the resident Hermes environment" >&2
  exit 4
fi
if ! hermes profile list | grep -Eq "(^|[[:space:]*])project-intent-manager([[:space:]]|$)"; then
  echo "Hermes profile project-intent-manager is not installed; sync the Distribution release first" >&2
  exit 5
fi
if hermes cron list | grep -Fq "$JOB_NAME"; then
  echo "cron already exists: $JOB_NAME"
  exit 0
fi

hermes cron create "$SCHEDULE" "$PROMPT" \
  --profile project-intent-manager \
  --name "$JOB_NAME" \
  --workdir "$REPO_ROOT"
