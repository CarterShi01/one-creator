#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus image cleanup: %s\n' "$*" >&2
  exit 1
}

[[ "${EUID}" -eq 0 ]] || die 'cleanup must run as root'
[[ "${CONTEXTOCTOPUS_PACKER_BUILD:-}" = 1 ]] || \
  die 'refusing cleanup outside an explicitly marked disposable Packer build host'

systemctl disable --now contextoctopus-caddy.service certbot.timer 2>/dev/null || true
if dpkg-query -W -f='${db:Status-Status}' droplet-agent 2>/dev/null | grep -qx installed; then
  apt-get purge -y droplet-agent
fi
apt-get autoremove -y
apt-get clean

cloud-init clean --logs --machine-id
truncate -s 0 /etc/machine-id
find /var/lib/cloud/instances -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
find /etc/ssh -maxdepth 1 -type f -name 'ssh_host_*' -delete
if [[ -d /root/.ssh ]]; then
  find /root/.ssh -maxdepth 1 -type f -name 'authorized_keys' -delete
  find /root/.ssh -mindepth 1 -maxdepth 1 -type f -delete
  chmod 0700 /root/.ssh
fi
for private_root in /root/.cache /root/.docker; do
  if [[ -d "$private_root" ]]; then
    find "$private_root" -mindepth 1 -delete
    rmdir "$private_root" 2>/dev/null || true
  fi
done
find /root -maxdepth 1 -type f \( -name '.bash_history' -o -name '.wget-hsts' \) -delete
find /tmp/contextoctopus-image-inputs -mindepth 1 -delete
rmdir /tmp/contextoctopus-image-inputs 2>/dev/null || true
find /var/log -type f -exec truncate -s 0 {} +
journalctl --rotate
journalctl --vacuum-time=1s
find /var/log/journal -type f -delete 2>/dev/null || true

passwd -l root >/dev/null
sync
if command -v fstrim >/dev/null 2>&1; then
  fstrim -av || true
fi
printf 'ContextOctopus Marketplace image cleanup complete.\n'
