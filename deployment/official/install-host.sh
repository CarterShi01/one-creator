#!/usr/bin/env bash
# Install the standard-library receiver and one restricted OpenSSH publication key.
set -Eeuo pipefail
umask 077

die() {
  printf 'ContextOctopus release host install: %s\n' "$*" >&2
  exit 1
}

[[ "${CONTEXTOCTOPUS_INSTALL_RELEASE_HOST:-}" == YES ]] || \
  die 'set CONTEXTOCTOPUS_INSTALL_RELEASE_HOST=YES for this host mutation'
[[ "$(id -u)" == 0 ]] || die 'run as root on the release host'
[[ $# == 1 ]] || die 'usage: install-host.sh /absolute/path/to/publisher-key.pub'

key_file="$1"
[[ "$key_file" == /* && "$key_file" != / && -f "$key_file" && ! -L "$key_file" ]] || \
  die 'publisher public key must be one absolute real file'
mapfile -t key_lines < "$key_file"
[[ "${#key_lines[@]}" == 1 ]] || die 'publisher key file must contain only one key'
key="${key_lines[0]}"
[[ "$key" =~ ^ssh-ed25519[[:space:]][A-Za-z0-9+/=]+([[:space:]][^[:cntrl:]]+)?$ ]] || \
  die 'publisher key must be one OpenSSH Ed25519 public key'

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
receiver="$here/../release_host.py"
if [[ ! -f "$receiver" ]]; then
  receiver="$here/release_host.py"
fi
[[ -f "$receiver" ]] || die 'release_host.py is unavailable next to this installer'

user=contextoctopus-release
home=/var/lib/contextoctopus-release
release_root=/var/www/contextoctopus-releases
receiver_target=/usr/local/libexec/contextoctopus-release-receiver

if ! getent group "$user" >/dev/null; then
  groupadd --system "$user"
fi
if ! getent passwd "$user" >/dev/null; then
  useradd --system --gid "$user" --home-dir "$home" --create-home --shell /bin/sh "$user"
fi
passwd -l "$user" >/dev/null

actual_home="$(getent passwd "$user" | cut -d: -f6)"
actual_shell="$(getent passwd "$user" | cut -d: -f7)"
[[ "$actual_home" == "$home" && "$actual_shell" == /bin/sh ]] || \
  die 'existing release publisher account has an unexpected home or shell'

install -d -o "$user" -g "$user" -m 0700 "$home" "$home/.ssh"
install -d -o root -g root -m 0755 /usr/local/libexec /var/www
install -d -o "$user" -g "$user" -m 0755 "$release_root"
install -o root -g root -m 0755 "$receiver" "$receiver_target"

forced_command=(
  "$receiver_target" receive
  --release-root "$release_root"
  --public-base-url https://oc.enjoyapier.cloud/releases
  --require-original-command publish-personal-release
)
printf -v command_string '%q ' "${forced_command[@]}"
command_string="${command_string% }"
authorized="restrict,command=\"$command_string\" $key"
authorized_tmp="$home/.ssh/authorized_keys.tmp"
printf '%s\n' "$authorized" > "$authorized_tmp"
chown "$user:$user" "$authorized_tmp"
chmod 0600 "$authorized_tmp"
mv -f "$authorized_tmp" "$home/.ssh/authorized_keys"

python3 "$receiver_target" --help >/dev/null
printf 'Release receiver installed for %s at %s\n' "$user" "$receiver_target"
printf 'Static release root ready at %s; install TLS/Nginx only after DNS and certificate review.\n' "$release_root"
