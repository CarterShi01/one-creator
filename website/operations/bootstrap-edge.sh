#!/usr/bin/env bash
# First-time Nginx and TLS bootstrap for contextoctopus.com.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOY_HOST="${CONTEXTOCTOPUS_DEPLOY_HOST:-beijing-idea-factory}"
ALPINE_IMAGE="${CONTEXTOCTOPUS_ALPINE_IMAGE:-alpine:3.20}"
REMOTE_DIR="/home/deploy/contextoctopus-edge-bootstrap"

command -v ssh >/dev/null 2>&1 || { echo "ssh is required" >&2; exit 1; }
command -v scp >/dev/null 2>&1 || { echo "scp is required" >&2; exit 1; }

ssh "$DEPLOY_HOST" "mkdir -p '$REMOTE_DIR'"
scp "$HERE/contextoctopus.bootstrap.nginx.conf" "$HERE/contextoctopus.nginx.conf" "$DEPLOY_HOST:$REMOTE_DIR/"

ssh "$DEPLOY_HOST" "ALPINE_IMAGE='$ALPINE_IMAGE' REMOTE_DIR='$REMOTE_DIR' bash -s" <<'REMOTE_SCRIPT'
set -euo pipefail

test -f /var/www/contextoctopus/current/index.html || {
  echo "publish a static release before bootstrapping the edge" >&2
  exit 1
}

host_root() {
  docker run --rm --privileged --pid=host --network host -v /:/host "$ALPINE_IMAGE" chroot /host "$@"
}

install_site() {
  local source="$1"
  docker run --rm \
    -v "$source:/source:ro" \
    -v /etc/nginx:/etc/nginx \
    "$ALPINE_IMAGE" sh -ec '
      install -D -m 0644 /source /etc/nginx/sites-available/contextoctopus
      ln -sfn /etc/nginx/sites-available/contextoctopus /etc/nginx/sites-enabled/contextoctopus
    '
}

if docker run --rm -v /etc/nginx:/etc/nginx:ro "$ALPINE_IMAGE" \
  test -e /etc/nginx/sites-enabled/contextoctopus; then
  docker run --rm -v /etc/nginx:/etc/nginx:ro "$ALPINE_IMAGE" \
    grep -Fq "Managed by one-creator/website/operations/bootstrap-edge.sh" \
      /etc/nginx/sites-enabled/contextoctopus || {
        echo "an unmanaged contextoctopus Nginx site already exists; refusing to replace it" >&2
        exit 2
      }
fi

install_site "$REMOTE_DIR/contextoctopus.bootstrap.nginx.conf"
host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload

host_root /usr/bin/certbot certonly \
  --webroot -w /var/www/html \
  --cert-name contextoctopus.com \
  -d contextoctopus.com -d www.contextoctopus.com \
  --non-interactive --agree-tos

install_site "$REMOTE_DIR/contextoctopus.nginx.conf"
host_root /usr/sbin/nginx -t
host_root /usr/sbin/nginx -s reload

echo "ContextOctopus edge and TLS are ready."
REMOTE_SCRIPT

curl --fail --silent --show-error --location --max-time 20 https://contextoctopus.com/ >/dev/null
curl --fail --silent --show-error --location --max-time 20 https://www.contextoctopus.com/ >/dev/null
printf 'edge smoke passed: https://contextoctopus.com/\n'
