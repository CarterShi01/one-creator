#!/usr/bin/env bash
# Founder-gated canonical switch. Never run without explicit approval.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_SOURCE="$HERE/oc-cockpit-next-app.conf"
SITE_SOURCE="$HERE/cockpit-canonical-next.nginx.conf"
SITE="/etc/nginx/sites-available/oc-cockpit"
BACKUP_ROOT="/var/backups/oc-cockpit-cutover"
EXPECTED_REVISION="${OC_NEXT_EXPECTED_REVISION:-}"
WEB_ROOT="/var/www/oc-cockpit-next"

[ "${1:-}" = "--approve-canonical" ] || { echo "Founder approval required: pass --approve-canonical" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "run as root on the public host" >&2; exit 1; }
[ -n "$EXPECTED_REVISION" ] || { echo "set OC_NEXT_EXPECTED_REVISION to the locked candidate" >&2; exit 2; }
case "$EXPECTED_REVISION" in *[!A-Za-z0-9._-]*|'') echo "invalid locked candidate revision" >&2; exit 2;; esac
CANDIDATE="$WEB_ROOT/releases/$EXPECTED_REVISION"
[ -f "$CANDIDATE/index.html" ] || { echo "locked candidate does not exist: $CANDIDATE" >&2; exit 2; }
grep -R -Fql "$EXPECTED_REVISION" "$CANDIDATE" || { echo "locked candidate does not contain its revision" >&2; exit 2; }
grep -R -Fql 'https://oc-legacy.enjoyapier.cloud' "$CANDIDATE" || { echo "locked candidate is not configured for the Legacy fallback origin" >&2; exit 2; }
PREVIOUS_POINTER="$(readlink "$WEB_ROOT/current")"
case "$PREVIOUS_POINTER" in releases/*) ;; *) echo "refusing unexpected current pointer: $PREVIOUS_POINTER" >&2; exit 2;; esac
curl -fsS https://oc-legacy.enjoyapier.cloud/ | grep -Fq '<title>oc-cockpit</title>' || { echo "Legacy fallback is not ready" >&2; exit 2; }
curl -fsS https://oc-legacy.enjoyapier.cloud/api/health | grep -Fq '"ok":true' || { echo "Legacy API fallback is not healthy" >&2; exit 2; }

mkdir -p "$BACKUP_ROOT"
BACKUP="$BACKUP_ROOT/oc-cockpit.$(date -u +%Y%m%dT%H%M%SZ).conf"
cp -a "$SITE" "$BACKUP"

rollback() {
  local status=$?
  trap - ERR
  set +e
  ln -sfn "$PREVIOUS_POINTER" "$WEB_ROOT/current.rollback"
  mv -Tf "$WEB_ROOT/current.rollback" "$WEB_ROOT/current"
  cp -a "$BACKUP" "$SITE"
  nginx -t
  systemctl reload nginx
  echo "canonical smoke failed; restored $BACKUP and Next pointer $PREVIOUS_POINTER" >&2
  exit "$status"
}
trap rollback ERR

install -D -m 0644 "$APP_SOURCE" /etc/nginx/snippets/oc-cockpit-next-app.conf
install -m 0644 "$SITE_SOURCE" "$SITE"
ln -sfn "releases/$EXPECTED_REVISION" "$WEB_ROOT/current.next"
mv -Tf "$WEB_ROOT/current.next" "$WEB_ROOT/current"
nginx -t
systemctl reload nginx
curl -fsS https://oc.enjoyapier.cloud/ | grep -Fq "$EXPECTED_REVISION"
curl -fsS https://oc.enjoyapier.cloud/api/health | grep -Fq '"ok":true'
curl -fsS 'https://oc.enjoyapier.cloud/?v=map&kind=projects&obj=project%3Aalgorithm_practice&ptab=work&task=305' | grep -Fq "$EXPECTED_REVISION"
curl -sS -X POST -o /dev/null -w '%{http_code}' https://mcp.enjoyapier.cloud/ | grep -Eq '^(400|401|405)$'
trap - ERR
printf 'canonical Next active revision=%s previous_pointer=%s rollback=%s\n' "$EXPECTED_REVISION" "$PREVIOUS_POINTER" "$BACKUP"
