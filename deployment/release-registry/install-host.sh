#!/usr/bin/env bash
# Install the OC-owned OCI byte store on the official release host.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus release registry: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_INSTALL_RELEASE_REGISTRY:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_INSTALL_RELEASE_REGISTRY=YES for this production mutation'
[[ "$(id -u)" == 0 ]] || die 'run as root'
[[ $# == 1 ]] || die 'usage: install-host.sh /absolute/path/to/staged/release-registry'

source_root="$1"
[[ "$source_root" == /* && "$source_root" != / && -d "$source_root" && ! -L "$source_root" ]] || \
  die 'source root must be one absolute real directory'
for name in config.yml contextoctopus-release-registry.service nginx-after-release-registry.conf; do
  [[ -f "$source_root/$name" && ! -L "$source_root/$name" ]] || die "missing $name"
done
for command in curl docker systemctl; do
  command -v "$command" >/dev/null 2>&1 || die "$command is required"
done

install -d -o root -g root -m 0755 /etc/contextoctopus-release-registry
install -d -o root -g root -m 0755 /var/lib/contextoctopus-registry
install -o root -g root -m 0644 \
  "$source_root/config.yml" \
  /etc/contextoctopus-release-registry/config.yml
install -o root -g root -m 0644 \
  "$source_root/contextoctopus-release-registry.service" \
  /etc/systemd/system/contextoctopus-release-registry.service
install -d -o root -g root -m 0755 /etc/systemd/system/nginx.service.d
install -o root -g root -m 0644 \
  "$source_root/nginx-after-release-registry.conf" \
  /etc/systemd/system/nginx.service.d/contextoctopus-release-registry.conf

docker pull \
  registry:3.1.2@sha256:38907510915c3f1604c7e83d6ab602ab3020d092f73bdaed8696773693ff768c
systemctl daemon-reload
systemctl enable --now contextoctopus-release-registry.service

for attempt in 1 2 3 4 5 6; do
  if curl --fail --silent --show-error --max-time 5 http://127.0.0.1:5000/v2/ >/dev/null; then
    printf 'ContextOctopus release registry is ready on 127.0.0.1:5000\n'
    exit 0
  fi
  sleep 2
done
die 'registry did not become ready'
