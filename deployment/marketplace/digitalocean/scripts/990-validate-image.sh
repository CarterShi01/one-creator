#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

readonly MARKETPLACE_REVISION=b70878804ca27c01d5f5e882d26485defbaba210
readonly IMAGE_CHECK_SHA256=91ff2b1880439c97ccdc49554c5ed8901b89ef250c8ac5fffe52811c68abac49
readonly IMAGE_CHECK_URL="https://raw.githubusercontent.com/digitalocean/marketplace-partners/$MARKETPLACE_REVISION/scripts/99-img-check.sh"

die() {
  printf 'ContextOctopus image validation: %s\n' "$*" >&2
  exit 1
}

package_version() {
  dpkg-query -W -f='${Version}' "$1" 2>/dev/null
}

assert_mode_owner() {
  local path="$1" mode="$2" owner="$3" group="$4"
  [[ ! -L "$path" && "$(stat -c '%a:%U:%G' "$path")" = "$mode:$owner:$group" ]] || \
    die "unsafe ownership or mode: $path"
}

[[ "${EUID}" -eq 0 ]] || die 'validation must run as root'
source /etc/os-release
[[ "${ID:-}" = ubuntu && "${VERSION_ID:-}" = 24.04 ]] || die 'unexpected base OS'
[[ "$(dpkg --print-architecture)" = amd64 ]] || die 'unexpected image architecture'

[[ "$(package_version docker-ce)" = '5:29.9.3-1~ubuntu.24.04~noble' ]] || die 'docker-ce version mismatch'
[[ "$(package_version docker-ce-cli)" = '5:29.9.3-1~ubuntu.24.04~noble' ]] || die 'docker CLI version mismatch'
[[ "$(package_version containerd.io)" = '2.4.2-3~ubuntu.24.04~noble' ]] || die 'containerd version mismatch'
[[ "$(package_version docker-buildx-plugin)" = '0.38.1-1~ubuntu.24.04~noble' ]] || die 'Buildx version mismatch'
[[ "$(package_version docker-compose-plugin)" = '5.7.0-1~ubuntu.24.04~noble' ]] || die 'Compose version mismatch'
[[ "$(caddy version | cut -d' ' -f1)" = v2.11.8 ]] || die 'Caddy version mismatch'
[[ "$(certbot --version 2>&1)" = 'certbot 5.4.0' ]] || die 'Certbot version mismatch'
docker version >/dev/null
docker compose version >/dev/null

assert_mode_owner /usr/local/bin/contextoctopus 700 root root
assert_mode_owner /usr/local/sbin/contextoctopus-first-login 755 root root
assert_mode_owner /opt/contextoctopus-marketplace/bin/host-python 755 root root
assert_mode_owner /etc/contextoctopus/marketplace.json 644 root root
assert_mode_owner /opt/contextoctopus-bootstrap 700 root root
assert_mode_owner /opt/contextoctopus 700 root root
[[ "$(stat -c '%a:%U:%G' /var/lib/contextoctopus-ingress/tls)" = '750:root:caddy' ]] || \
  die 'TLS material directory permissions are invalid'

/opt/contextoctopus-marketplace/bin/host-python -B - <<'PY'
import json
from pathlib import Path

from deployment.providers.digitalocean_first_login import first_login_plan

document = json.loads(Path("/etc/contextoctopus/marketplace.json").read_text(encoding="utf-8"))
if set(document) != {"schema", "official_home", "image_version", "source_revision"}:
    raise SystemExit("Marketplace image configuration shape is invalid")
if document["schema"] != "contextoctopus.digitalocean-image-config/1":
    raise SystemExit("Marketplace image configuration schema is invalid")
plan = first_login_plan(official_home=document["official_home"])
if plan["official_home_receives_model_key"] or plan["actions_applied"]:
    raise SystemExit("Marketplace first-login plan violated its trust boundary")
PY

/usr/local/bin/contextoctopus inspect-release \
  --target recommended-cloud \
  --instance-root /opt/contextoctopus \
  --release-dir /opt/contextoctopus-bootstrap/release \
  --json >/run/contextoctopus-release-inspection.json
jq -e \
  '.installable == true and .content_valid == true and .signature_verified == true and .blockers == []' \
  /run/contextoctopus-release-inspection.json >/dev/null
[[ -z "$(find /opt/contextoctopus -mindepth 1 -print -quit)" ]] || \
  die 'build image contains private instance state'

systemctl is-enabled --quiet docker.service || die 'Docker is not enabled'
systemctl is-active --quiet docker.service || die 'Docker is not active'
[[ "$(systemctl is-enabled contextoctopus-caddy.service 2>/dev/null || true)" = disabled ]] || \
  die 'Caddy must wait for first login'
[[ "$(systemctl is-active contextoctopus-caddy.service 2>/dev/null || true)" = inactive ]] || \
  die 'Caddy started before first login'
[[ "$(systemctl is-enabled certbot.timer 2>/dev/null || true)" = disabled ]] || \
  die 'Certbot timer must wait for certificate issuance'
systemd-analyze verify \
  /etc/systemd/system/contextoctopus-caddy.service \
  /etc/systemd/system/certbot.service \
  /etc/systemd/system/certbot.timer

ufw status | grep -q '^Status: active$' || die 'UFW is inactive'
for port in 22 80 443; do
  ufw status | grep -Eq "^${port}/tcp[[:space:]]+ALLOW" || die "UFW does not allow TCP $port"
done
[[ ! -s /etc/machine-id ]] || die 'machine-id was not cleaned'
[[ -z "$(find /etc/ssh -maxdepth 1 -type f -name 'ssh_host_*' -print -quit)" ]] || \
  die 'SSH host keys remain in the image'
if [[ -e /root/.ssh/authorized_keys ]]; then
  [[ ! -s /root/.ssh/authorized_keys ]] || die 'Packer authorized key remains in the image'
fi
[[ ! -s /root/.bash_history ]] || die 'root shell history remains in the image'
[[ ! -e /root/.docker/config.json ]] || die 'Docker registry credentials remain in the image'
[[ ! -e /opt/contextoctopus-bootstrap/state/ready.json ]] || die 'image is incorrectly owner-ready'
[[ ! -e /etc/contextoctopus/Caddyfile ]] || die 'image contains instance-specific ingress config'
[[ ! -d /etc/letsencrypt/live ]] || die 'image contains a certificate lineage'

curl --fail --show-error --silent --location --proto '=https' --tlsv1.2 \
  "$IMAGE_CHECK_URL" -o /run/contextoctopus-img-check.sh
[[ "$(sha256sum /run/contextoctopus-img-check.sh | cut -d' ' -f1)" = "$IMAGE_CHECK_SHA256" ]] || \
  die 'DigitalOcean image validator checksum mismatch'
bash /run/contextoctopus-img-check.sh
printf 'ContextOctopus Marketplace image validation complete.\n'
