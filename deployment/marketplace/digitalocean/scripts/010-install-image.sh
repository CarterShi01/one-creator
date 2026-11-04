#!/usr/bin/env bash
set -Eeuo pipefail
umask 027

readonly INPUT_ROOT=/tmp/contextoctopus-image-inputs
readonly HOST_ROOT=/opt/contextoctopus-marketplace
readonly BOOTSTRAP_ROOT=/opt/contextoctopus-bootstrap
readonly INSTANCE_ROOT=/opt/contextoctopus
readonly DOCKER_KEY_SHA256=1500c1f56fa9e26b9b8f42452a553675796ade0807cdce11975eb98170b3a570
readonly HOST_REQUIREMENTS_SHA256=065a71e1883580a68e1d2191b8adc0cf21ba0eec65aa18f5ea865619bdbf229b
readonly CADDY_VERSION=2.11.8
readonly CADDY_DEB_SHA256=95e1478b8fd23c7dec9d8d043246fd0d5daca5e2a2bce29de2c52db5bba98e08
readonly CADDY_DEB_URL=https://github.com/caddyserver/caddy/releases/download/v2.11.8/caddy_2.11.8_linux_amd64.deb
readonly DOCKER_CE_VERSION='5:29.9.3-1~ubuntu.24.04~noble'
readonly CONTAINERD_VERSION='2.4.2-3~ubuntu.24.04~noble'
readonly BUILDX_VERSION='0.38.1-1~ubuntu.24.04~noble'
readonly COMPOSE_VERSION='5.7.0-1~ubuntu.24.04~noble'

die() {
  printf 'ContextOctopus image build: %s\n' "$*" >&2
  exit 1
}

require_environment() {
  local name="$1"
  [[ -n "${!name:-}" ]] || die "missing required build input: $name"
}

regular_input() {
  local path="$1"
  [[ -f "$path" && ! -L "$path" && "$(stat -c %u "$path")" = 0 ]] || \
    die "unsafe build input: $path"
}

verify_sha256() {
  local path="$1" expected="$2"
  [[ "$expected" =~ ^[0-9a-f]{64}$ ]] || die "invalid SHA-256 for $path"
  [[ "$(sha256sum "$path" | cut -d' ' -f1)" = "$expected" ]] || \
    die "SHA-256 mismatch for $path"
}

[[ "${EUID}" -eq 0 ]] || die 'installer must run as root'
[[ "$(dpkg --print-architecture)" = amd64 ]] || die 'first Marketplace image supports amd64 only'
source /etc/os-release
[[ "${ID:-}" = ubuntu && "${VERSION_ID:-}" = 24.04 ]] || \
  die 'image base must be Ubuntu 24.04'

for variable in SOURCE_REVISION IMAGE_VERSION OFFICIAL_HOME HOST_BUNDLE_SHA256 INSTALLER_SHA256 RELEASE_SHA256; do
  require_environment "$variable"
done
[[ "$SOURCE_REVISION" =~ ^[0-9a-f]{40}$ ]] || die 'source revision is invalid'
[[ "${#IMAGE_VERSION}" -le 32 ]] || die 'image version is too long'
[[ "$IMAGE_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$ ]] || \
  die 'image version is invalid'

readonly HOST_BUNDLE="$INPUT_ROOT/contextoctopus-host.tar.gz"
readonly INSTALLER="$INPUT_ROOT/contextoctopus-installer"
readonly RELEASE_ARCHIVE="$INPUT_ROOT/contextoctopus-personal.tar.gz"
readonly REQUIREMENTS_LOCK="$INPUT_ROOT/host-requirements.lock"
readonly BUNDLE_TOOL="$INPUT_ROOT/host_bundle.py"
readonly IMAGE_FILES="$INPUT_ROOT/files"
for path in "$HOST_BUNDLE" "$INSTALLER" "$RELEASE_ARCHIVE" "$REQUIREMENTS_LOCK" "$BUNDLE_TOOL"; do
  regular_input "$path"
done
verify_sha256 "$HOST_BUNDLE" "$HOST_BUNDLE_SHA256"
verify_sha256 "$INSTALLER" "$INSTALLER_SHA256"
verify_sha256 "$RELEASE_ARCHIVE" "$RELEASE_SHA256"
verify_sha256 "$REQUIREMENTS_LOCK" "$HOST_REQUIREMENTS_SHA256"
launcher_version=$(
  sed -n "s/^readonly CONTEXTOCTOPUS_INSTALLER_VERSION='\\([^']*\\)'$/\\1/p" "$INSTALLER"
)
[[ "$launcher_version" = "$IMAGE_VERSION" ]] || die 'launcher and image versions do not match'

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get -y dist-upgrade
apt-get install -y --no-install-recommends \
  ca-certificates curl gnupg jq python3 python3-venv tar ufw

conflicts=()
for package in docker.io docker-compose docker-compose-v2 docker-doc docker-buildx podman-docker containerd runc; do
  if dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null | grep -qx installed; then
    conflicts+=("$package")
  fi
done
if ((${#conflicts[@]})); then
  apt-get remove -y "${conflicts[@]}"
fi

install -d -m 0755 /etc/apt/keyrings
curl --fail --show-error --silent --location --proto '=https' --tlsv1.2 \
  https://download.docker.com/linux/ubuntu/gpg -o /run/contextoctopus-docker.asc
verify_sha256 /run/contextoctopus-docker.asc "$DOCKER_KEY_SHA256"
install -o root -g root -m 0644 /run/contextoctopus-docker.asc /etc/apt/keyrings/docker.asc
cat >/etc/apt/sources.list.d/docker.sources <<'EOF'
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: amd64
Signed-By: /etc/apt/keyrings/docker.asc
EOF
chmod 0644 /etc/apt/sources.list.d/docker.sources
apt-get update
apt-get install -y --no-install-recommends \
  "docker-ce=$DOCKER_CE_VERSION" \
  "docker-ce-cli=$DOCKER_CE_VERSION" \
  "containerd.io=$CONTAINERD_VERSION" \
  "docker-buildx-plugin=$BUILDX_VERSION" \
  "docker-compose-plugin=$COMPOSE_VERSION"
systemctl enable --now docker.service
docker version
docker compose version

curl --fail --show-error --silent --location --proto '=https' --tlsv1.2 \
  "$CADDY_DEB_URL" -o /run/contextoctopus-caddy.deb
verify_sha256 /run/contextoctopus-caddy.deb "$CADDY_DEB_SHA256"
systemctl mask caddy.service caddy-api.service
apt-get install -y --no-install-recommends /run/contextoctopus-caddy.deb
systemctl disable --now caddy.service caddy-api.service 2>/dev/null || true
id caddy >/dev/null 2>&1 || die 'Caddy service account was not installed'
[[ "$(caddy version | cut -d' ' -f1)" = "v$CADDY_VERSION" ]] || die 'Caddy version mismatch'

install -d -o root -g root -m 0755 "$HOST_ROOT" "$HOST_ROOT/bin" "$HOST_ROOT/share"
python3 -m venv "$HOST_ROOT/venv"
"$HOST_ROOT/venv/bin/python" -m pip install \
  --disable-pip-version-check --no-deps --require-hashes \
  -r "$REQUIREMENTS_LOCK"
python3 "$BUNDLE_TOOL" extract \
  --archive "$HOST_BUNDLE" \
  --destination "$HOST_ROOT/app" \
  --archive-sha256 "$HOST_BUNDLE_SHA256" \
  --source-revision "$SOURCE_REVISION"
install -o root -g root -m 0444 "$REQUIREMENTS_LOCK" "$HOST_ROOT/share/host-requirements.lock"
install -o root -g root -m 0444 "$INPUT_ROOT/image-contract.json" "$HOST_ROOT/share/image-contract.json"
install -o root -g root -m 0755 \
  "$IMAGE_FILES/opt/contextoctopus-marketplace/bin/host-python" \
  "$HOST_ROOT/bin/host-python"
install -o root -g root -m 0755 "$IMAGE_FILES/usr/bin/certbot" /usr/bin/certbot
"$HOST_ROOT/bin/host-python" -B -c \
  'import deployment.providers.digitalocean_first_login, cryptography, yaml'
certbot --version

install -d -o root -g root -m 0755 /etc/contextoctopus
image_config=$(
  "$HOST_ROOT/bin/host-python" -B - "$OFFICIAL_HOME" "$IMAGE_VERSION" "$SOURCE_REVISION" <<'PY'
import json
import sys
from deployment.providers.digitalocean_first_login import _official_origin

document = {
    "schema": "contextoctopus.digitalocean-image-config/1",
    "official_home": _official_origin(sys.argv[1]),
    "image_version": sys.argv[2],
    "source_revision": sys.argv[3],
}
print(json.dumps(document, indent=2, sort_keys=True))
PY
)
printf '%s\n' "$image_config" >/run/contextoctopus-marketplace.json
install -o root -g root -m 0644 \
  /run/contextoctopus-marketplace.json /etc/contextoctopus/marketplace.json

install -o root -g root -m 0700 "$INSTALLER" /usr/local/bin/contextoctopus
install -d -o root -g root -m 0700 "$BOOTSTRAP_ROOT"
/usr/local/bin/contextoctopus acquire-release \
  --target recommended-cloud \
  --instance-root "$INSTANCE_ROOT" \
  --release-archive "$RELEASE_ARCHIVE" \
  --release-destination "$BOOTSTRAP_ROOT/release" \
  --apply --json
[[ "$(jq -r '.version // empty' "$BOOTSTRAP_ROOT/release/release.json")" = "$IMAGE_VERSION" ]] || \
  die 'signed release and image versions do not match'

install -o root -g root -m 0755 \
  "$IMAGE_FILES/usr/local/sbin/contextoctopus-first-login" \
  /usr/local/sbin/contextoctopus-first-login
install -o root -g root -m 0644 \
  "$IMAGE_FILES/etc/profile.d/contextoctopus-first-login.sh" \
  /etc/profile.d/contextoctopus-first-login.sh
for unit in contextoctopus-caddy.service certbot.service certbot.timer; do
  install -o root -g root -m 0644 \
    "$IMAGE_FILES/etc/systemd/system/$unit" "/etc/systemd/system/$unit"
done
install -o root -g root -m 0755 \
  "$IMAGE_FILES/etc/update-motd.d/99-contextoctopus" \
  /etc/update-motd.d/99-contextoctopus

install -d -o caddy -g caddy -m 0750 /var/lib/caddy
install -d -o root -g caddy -m 0750 /var/lib/contextoctopus-ingress/tls
install -d -o root -g root -m 0755 /etc/letsencrypt /var/lib/letsencrypt /var/log/letsencrypt
systemctl daemon-reload
systemctl disable --now contextoctopus-caddy.service certbot.timer 2>/dev/null || true
systemd-analyze verify \
  /etc/systemd/system/contextoctopus-caddy.service \
  /etc/systemd/system/certbot.service \
  /etc/systemd/system/certbot.timer

ufw --force reset
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment 'SSH'
ufw allow 80/tcp comment 'ACME HTTP validation'
ufw allow 443/tcp comment 'ContextOctopus HTTPS'
ufw --force enable

apt-get clean
printf 'ContextOctopus Marketplace image installation complete.\n'
