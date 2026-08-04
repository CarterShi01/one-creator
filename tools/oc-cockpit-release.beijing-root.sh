#!/usr/bin/env bash
# oc-cockpit-release — legacy root-owned release wrapper for the Beijing machine.
#
# 2026-08-04 起,日常发布已改为核心机 rsync `one-creator/cockpit/` 到
# /home/deploy/oc-cockpit 后,由该目录内的 `release-remote.sh` 以 deploy 身份执行。
# 本文件只为历史兼容保留,不再是正式发布入口。
#
# Install this file as:
#   /usr/local/sbin/oc-cockpit-release
#   owner=root:root mode=755
#
# It is intentionally parameterless. Do not execute deploy-writable repo scripts
# as root; only the fixed logic in this root-owned file runs with root privileges.
set -euo pipefail

APP_DIR="/home/deploy/oc-cockpit"
DEPLOY_USER="deploy"
WEB_SRC="$APP_DIR/web-dist"
WEB_DST="/var/www/oc-cockpit"

log() {
  printf '\n== %s ==\n' "$*"
}

die() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

need() {
  command -v "$1" >/dev/null 2>&1 || die "missing command: $1"
}

as_deploy() {
  runuser -u "$DEPLOY_USER" -- bash -lc "cd '$APP_DIR' && $*"
}

as_deploy_capture() {
  runuser -u "$DEPLOY_USER" -- bash -lc "cd '$APP_DIR' && $*"
}

expect_code() {
  local want="$1" url="$2" method="${3:-GET}" got
  got="$(curl -sS -o /dev/null -w '%{http_code}' -X "$method" "$url")"
  [ "$got" = "$want" ] || die "$url returned $got, expected $want"
  printf '✓ %s %s -> %s\n' "$method" "$url" "$got"
}

[ "$(id -u)" = "0" ] || die "must run as root"
[ -d "$APP_DIR/.git" ] || die "missing repo: $APP_DIR"
need runuser
need git
need docker
need curl
need nginx
need systemctl
need sha256sum

log "preflight"
dirty="$(as_deploy_capture "git status --porcelain")"
if [ -n "$dirty" ]; then
  printf '%s\n' "$dirty"
  die "oc-cockpit working tree is dirty"
fi
old_head="$(as_deploy_capture "git rev-parse --short HEAD")"
printf 'old oc-cockpit=%s\n' "$old_head"

log "pull latest oc-cockpit"
as_deploy "git fetch origin"
as_deploy "git pull --ff-only"
new_head="$(as_deploy_capture "git rev-parse --short HEAD")"
printf 'new oc-cockpit=%s\n' "$new_head"

changed_env="$(as_deploy_capture "git diff --name-only '$old_head' '$new_head' -- .env.example docker-compose.yml 2>/dev/null || true")"
if [ -n "$changed_env" ]; then
  printf 'WARNING: deployment/config template changed; verify /home/deploy/oc-cockpit/.env after this release:\n%s\n' "$changed_env"
fi

log "build web image as deploy"
# docker compose run does not rebuild an existing oneshot image; rebuild after pull.
as_deploy "docker compose build web"

log "build web as deploy"
as_deploy "docker compose run --rm web"
[ -f "$WEB_SRC/index.html" ] || die "$WEB_SRC/index.html was not produced"

log "publish static files to $WEB_DST"
mkdir -p "$WEB_DST"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete "$WEB_SRC"/ "$WEB_DST"/
else
  find "$WEB_DST" -mindepth 1 -delete
  cp -a "$WEB_SRC"/. "$WEB_DST"/
fi
chown -R root:root "$WEB_DST"
find "$WEB_DST" -type d -exec chmod 755 {} +
find "$WEB_DST" -type f -exec chmod 644 {} +

log "reload nginx"
nginx -t
systemctl reload nginx

log "rebuild gateway and panel as deploy"
as_deploy "docker compose up -d --build"
as_deploy "docker compose ps"

log "local smoke"
curl -fsS http://127.0.0.1:8790/health
printf '\n'
panel="$(curl -fsS http://127.0.0.1:8787/api/health)"
printf '%s\n' "$panel"
printf '%s\n' "$panel" | grep -q '"dev":false' || die "panel health is not dev:false"
printf '%s\n' "$panel" | grep -q '"login_bypass":false' || die "panel login_bypass is not false"
expect_code 401 "http://127.0.0.1:8790/mcp" POST

log "static publish proof"
src_hash="$(sha256sum "$WEB_SRC/index.html" | cut -c1-12)"
dst_hash="$(sha256sum "$WEB_DST/index.html" | cut -c1-12)"
[ "$src_hash" = "$dst_hash" ] || die "index.html hash mismatch src=$src_hash dst=$dst_hash"
printf '✓ published index.html sha=%s\n' "$src_hash"

log "public smoke from Beijing"
expect_code 200 "https://oc.enjoyapier.cloud"
curl -fsS https://oc.enjoyapier.cloud/api/health | grep -q '"dev":false' || die "public panel health failed"
gateway="$(curl -fsS https://mcp.enjoyapier.cloud/health)"
[ "$gateway" = "ok" ] || die "public gateway health returned: $gateway"
expect_code 401 "https://mcp.enjoyapier.cloud/mcp" POST

log "done"
printf 'released oc-cockpit=%s\n' "$new_head"
