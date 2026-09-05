#!/usr/bin/env bash
# Publish the retained Legacy artifact behind its rollback-only hostname.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE="${OC_LEGACY_SOURCE_ROOT:-/var/www/oc-cockpit}"
ROOT="${OC_LEGACY_WEB_ROOT:-/var/www/oc-cockpit-legacy}"
REVISION="${OC_LEGACY_REVISION:-pre-next-$(date -u +%Y%m%dT%H%M%SZ)}"
SITE="/etc/nginx/sites-available/oc-cockpit-legacy"
ENABLED="/etc/nginx/sites-enabled/oc-cockpit-legacy"
SNIPPET="/etc/nginx/snippets/oc-cockpit-legacy-app.conf"
SETUP_SNIPPET="/etc/nginx/snippets/oc-device-setup.conf"
HOST="oc-legacy.enjoyapier.cloud"
CANONICAL_HOST="oc.enjoyapier.cloud"
BACKUP_ROOT="/var/backups/oc-cockpit-legacy"

[ "$(id -u)" -eq 0 ] || { echo "run as root on the public host" >&2; exit 1; }
case "$SOURCE" in /var/www/oc-cockpit|/var/www/oc-cockpit/*) ;; *) echo "refusing unexpected Legacy source: $SOURCE" >&2; exit 2;; esac
case "$ROOT" in /var/www/oc-cockpit-legacy) ;; *) echo "refusing unexpected Legacy root: $ROOT" >&2; exit 2;; esac
[ -f "$SOURCE/index.html" ] || { echo "missing Legacy artifact: $SOURCE/index.html" >&2; exit 1; }
grep -Fq '<title>oc-cockpit</title>' "$SOURCE/index.html" || { echo "source is not the retained Legacy artifact" >&2; exit 2; }
case "$REVISION" in *[!A-Za-z0-9._-]*|'') echo "invalid revision" >&2; exit 2;; esac

EXPECTED_IPV4="${OC_LEGACY_EXPECTED_IPV4:-$(getent ahostsv4 "$CANONICAL_HOST" 2>/dev/null | awk '$2 == "STREAM" { print $1; exit }' || true)}"
[ -n "$EXPECTED_IPV4" ] || { echo "cannot resolve the canonical ingress IPv4" >&2; exit 2; }
LEGACY_IPV4S="$(getent ahostsv4 "$HOST" 2>/dev/null | awk '$2 == "STREAM" { print $1 }' | sort -u || true)"
printf '%s\n' "$LEGACY_IPV4S" | grep -Fxq "$EXPECTED_IPV4" || {
  echo "$HOST must resolve to canonical ingress $EXPECTED_IPV4 before certificate/deployment" >&2
  exit 2
}

if [ -e "$ROOT/current" ] && [ ! -L "$ROOT/current" ]; then
  echo "refusing unexpected non-symlink Legacy pointer: $ROOT/current" >&2
  exit 2
fi
PREVIOUS_POINTER="$(readlink "$ROOT/current" 2>/dev/null || true)"
case "$PREVIOUS_POINTER" in ''|releases/*) ;; *) echo "refusing unexpected Legacy pointer: $PREVIOUS_POINTER" >&2; exit 2;; esac
ENABLED_TARGET=""
if [ -L "$ENABLED" ]; then
  ENABLED_TARGET="$(readlink "$ENABLED")"
elif [ -e "$ENABLED" ]; then
  echo "refusing unexpected non-symlink enabled site: $ENABLED" >&2
  exit 2
fi

[ ! -e "$ROOT/releases/$REVISION" ] || { echo "refusing to overwrite immutable Legacy release: $REVISION" >&2; exit 2; }
mkdir -p "$ROOT/releases/$REVISION"
cp -a "$SOURCE"/. "$ROOT/releases/$REVISION"/
chown -R root:root "$ROOT/releases/$REVISION"
find "$ROOT/releases/$REVISION" -type d -exec chmod 755 {} +
find "$ROOT/releases/$REVISION" -type f -exec chmod 644 {} +

mkdir -p "$BACKUP_ROOT"
BACKUP="$BACKUP_ROOT/preparation.$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$BACKUP"
SITE_EXISTED=0
SNIPPET_EXISTED=0
if [ -e "$SITE" ]; then cp -a "$SITE" "$BACKUP/site.conf"; SITE_EXISTED=1; fi
if [ -e "$SNIPPET" ]; then cp -a "$SNIPPET" "$BACKUP/snippet.conf"; SNIPPET_EXISTED=1; fi

rollback() {
  local status=$?
  trap - ERR
  set +e
  if [ -n "$PREVIOUS_POINTER" ]; then
    ln -sfn "$PREVIOUS_POINTER" "$ROOT/current.rollback"
    mv -Tf "$ROOT/current.rollback" "$ROOT/current"
  else
    rm -f -- "$ROOT/current" "$ROOT/current.rollback"
  fi
  if [ "$SITE_EXISTED" = 1 ]; then cp -a "$BACKUP/site.conf" "$SITE"; else rm -f -- "$SITE"; fi
  if [ "$SNIPPET_EXISTED" = 1 ]; then cp -a "$BACKUP/snippet.conf" "$SNIPPET"; else rm -f -- "$SNIPPET"; fi
  if [ -n "$ENABLED_TARGET" ]; then ln -sfn "$ENABLED_TARGET" "$ENABLED"; else rm -f -- "$ENABLED"; fi
  nginx -t
  systemctl reload nginx
  echo "Legacy preparation failed; restored prior Nginx state and pointer ${PREVIOUS_POINTER:-<absent>}; staged release retained at $ROOT/releases/$REVISION" >&2
  exit "$status"
}
trap rollback ERR

install -D -m 0644 "$HERE/oc-cockpit-legacy-app.conf" "$SNIPPET"
install -D -m 0644 "$HERE/oc-device-setup.conf" "$SETUP_SNIPPET"
if [ -f "/etc/letsencrypt/live/$HOST/fullchain.pem" ]; then
  install -m 0644 "$HERE/cockpit-legacy.nginx.tls.conf.example" "$SITE"
else
  install -m 0644 "$HERE/cockpit-legacy.nginx.conf.example" "$SITE"
  ln -sfn "$SITE" "$ENABLED"
  nginx -t
  systemctl reload nginx
  certbot --nginx --non-interactive --redirect --agree-tos --register-unsafely-without-email -d "$HOST"
  install -m 0644 "$HERE/cockpit-legacy.nginx.tls.conf.example" "$SITE"
fi
ln -sfn "$SITE" "$ENABLED"
ln -sfn "releases/$REVISION" "$ROOT/current.next"
mv -Tf "$ROOT/current.next" "$ROOT/current"
nginx -t
systemctl reload nginx

curl -fsS "https://$HOST/" | grep -Fq '<title>oc-cockpit</title>'
curl -fsS "https://$HOST/api/health" | grep -Fq '"ok":true'
curl -fsS "https://$HOST/?v=map&kind=projects" >/dev/null
trap - ERR
INDEX_SHA="$(sha256sum "$ROOT/releases/$REVISION/index.html" | cut -d' ' -f1)"
printf 'Legacy rollback origin ready revision=%s host=%s index_sha=%s backup=%s\n' "$REVISION" "$HOST" "$INDEX_SHA" "$BACKUP"
