#!/usr/bin/env bash
# One-Creator — build + bring up the stack.
#
# Images are built in two layers (glue-only, no vendored edits):
#   1. pinned upstream BASE   ← built from vendor/ (re-clonable by pinned commit)
#   2. thin CC OVERLAY        ← docker/<svc>/, bakes in Claude Code (first hand)
# That's why this replaces a bare `docker compose up -d --build`.
#
# Usage:  ./ops/deploy/up.sh            (or: sudo ./ops/deploy/up.sh)
#         HANDS_WORKSPACE=/path ./ops/deploy/up.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

# Docker creates a missing bind source as root. The Runner deliberately runs
# as the host UID/GID, so an unprepared ``oc-runner-home`` makes Prefect result
# persistence and per-Card worktree creation fail with EACCES. Resolve the same
# UID/GID Compose reads from .env without sourcing it (UID is readonly in Bash).
runner_home="${OC_RUNNER_HOME:-./oc-runner-home}"
runner_uid="${SUDO_UID:-$(id -u)}"
runner_gid="${SUDO_GID:-$(id -g)}"
if [[ -f .env ]]; then
  declared_uid="$(sed -nE 's/^UID=([0-9]+)$/\1/p' .env | tail -1)"
  declared_gid="$(sed -nE 's/^GID=([0-9]+)$/\1/p' .env | tail -1)"
  [[ -n "$declared_uid" ]] && runner_uid="$declared_uid"
  [[ -n "$declared_gid" ]] && runner_gid="$declared_gid"
fi
runner_home_abs="$(realpath -m "$runner_home")"
if [[ "$runner_home_abs" == / ]]; then
  echo "[up] refusing OC_RUNNER_HOME=/" >&2
  exit 1
fi
mkdir -p "$runner_home_abs/workspaces" "$runner_home_abs/prefect-client/storage" \
         "$runner_home_abs/runlogs"
if [[ "$(id -u)" == 0 ]]; then
  chown -R "$runner_uid:$runner_gid" "$runner_home_abs"
fi
chmod u+rwx "$runner_home_abs" "$runner_home_abs/workspaces" \
      "$runner_home_abs/prefect-client" "$runner_home_abs/prefect-client/storage" \
      "$runner_home_abs/runlogs"

# Apply OC's tracked patches to the (re-clonable) vendor checkout BEFORE building the base image,
# so the patch is baked into the image (the container reads hermes_cli from the image, not the host
# vendor). "No vendored edits" above = no AD-HOC edits; these are tracked, reviewable, upstream-PR-
# ready patches under hermes/patches/agent/, applied idempotently so re-runs / already-patched trees are safe.
echo "[up] 0/3 applying tracked hermes patches to vendor/ ..."
for p in hermes/patches/agent/*.patch; do
  [ -e "$p" ] || continue
  # `--unidiff-zero` also accepts patches whose only surrounding blank
  # context was normalized to -/+ lines so the tracked .patch itself stays
  # free of trailing whitespace.  Ordinary contextual patches retain their
  # normal safety checks.
  if git apply --unidiff-zero --directory=vendor/hermes-agent --reverse --check "$p" 2>/dev/null; then
    echo "  already applied: $p"
  elif git apply --unidiff-zero --directory=vendor/hermes-agent "$p" 2>/dev/null; then
    echo "  applied: $p"
  else
    echo "  ERROR: $p neither applies nor is already applied (vendor drift?)" >&2
    exit 1
  fi
done

# webui-vendor patches use webui-ROOT-relative paths (a/api/..., a/static/...), so they
# can't be git-applied from repo root like hermes/patches/agent/. They live under
# hermes/build/webui/patches/ and must be applied INTO vendor/hermes-webui via --directory.
# (Before this loop nothing consumed them → the pure-chat brain-bypass dispatch never made
#  it into the built image even though the chip rendered → BUG-3. Idempotent + graceful-skip.)
echo "[up] 0b/3 applying webui patches into vendor/hermes-webui/ ..."
for p in hermes/build/webui/patches/*.patch; do
  [ -e "$p" ] || continue
  if git apply --directory=vendor/hermes-webui --reverse --check "$p" 2>/dev/null; then
    echo "  already applied: $p"
  elif git apply --directory=vendor/hermes-webui "$p" 2>/dev/null; then
    echo "  applied: $p"
  else
    echo "  ⚠ $p neither applies nor is already applied (vendor drift? refresh patch vs current vendor) — skipping" >&2
  fi
done

echo "[up] 1/3 building pinned upstream bases from vendor/ ..."
docker build -t one-creator/hermes-agent:base ./vendor/hermes-agent
docker build -t one-creator/hermes-webui:base ./vendor/hermes-webui

echo "[up] 2/3 building CC overlays + starting stack ..."
docker compose up -d --build "$@"

echo "[up] 3/3 status:"
docker compose ps
echo "[up] reconciling core Resident Hermes system schedules ..."
docker exec --user "$(id -u):$(id -g)" oc-hermes-agent /opt/hermes/.venv/bin/python \
  /one-creator/hermes/scheduling/system_jobs/reconcile.py
python3 ops/deploy/reconcile_host_cron.py
echo
echo "下一步 1) 接通 gateway 健康探针(消除假 'Gateway not running');幂等,新机器必跑一次:"
echo "  ./hermes/operations/ensure_api_server.sh"
echo "下一步 2)(可选,暂不接入 Claude Code 可跳过)接第一只手 Claude Code:"
echo "  无头 VPS 别在容器内 OAuth(回调够不到);拷宿主已登录凭证进容器,见 docs/claude-code.md"
