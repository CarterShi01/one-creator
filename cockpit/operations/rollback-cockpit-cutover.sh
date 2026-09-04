#!/usr/bin/env bash
set -euo pipefail

BACKUP="${2:-}"
[ "${1:-}" = "--approve-rollback" ] || { echo "pass --approve-rollback and an exact backup path" >&2; exit 2; }
[ "$(id -u)" -eq 0 ] || { echo "run as root on the public host" >&2; exit 1; }
case "$BACKUP" in /var/backups/oc-cockpit-cutover/oc-cockpit.*.conf) ;; *) echo "refusing unexpected backup: $BACKUP" >&2; exit 2;; esac
[ -f "$BACKUP" ] || { echo "backup does not exist: $BACKUP" >&2; exit 2; }
cp -a "$BACKUP" /etc/nginx/sites-available/oc-cockpit
nginx -t
systemctl reload nginx
curl -fsS https://oc.enjoyapier.cloud/ | grep -Fq '<title>oc-cockpit</title>'
curl -fsS https://oc.enjoyapier.cloud/api/health | grep -Fq '"ok":true'
printf 'canonical origin rolled back from %s\n' "$BACKUP"
