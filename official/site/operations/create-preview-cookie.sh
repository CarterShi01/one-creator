#!/usr/bin/env bash
# Exchange the operator-held preview code for an outer-website smoke session.
# Product installers and update clients must never consume this file.
# The cleartext code is read from /dev/tty and never enters argv, environment,
# shell history, repository files or command output.
set -euo pipefail

OUTPUT="${HOME}/.local/share/contextoctopus-preview/preview.cookies"
DIRECTORY="$(dirname "$OUTPUT")"
install -d -m 0700 "$DIRECTORY"
umask 077
STAGING="$(mktemp "$DIRECTORY/.preview.cookies.XXXXXX")"

cleanup() {
  if [[ -f "$STAGING" && ! -L "$STAGING" ]]; then
    : >"$STAGING"
    rm -f -- "$STAGING"
  fi
}
trap cleanup EXIT

IFS= read -r -s -p '官网内测码: ' CODE </dev/tty
printf '\n' >/dev/tty
[[ "$CODE" =~ ^[A-Za-z0-9-]{20,128}$ ]] || {
  unset CODE
  echo '内测码格式不正确。' >&2
  exit 2
}

STATUS="$(printf '{"code":"%s"}' "$CODE" | curl --silent --show-error --max-time 20 \
  --output /dev/null --write-out '%{http_code}' \
  --cookie-jar "$STAGING" \
  --header 'Content-Type: application/json' \
  --data-binary @- \
  https://oc.enjoyapier.cloud/api/preview/access)"
unset CODE
[[ "$STATUS" == 204 ]] || {
  printf '官网内测码验证失败（HTTP %s）。\n' "$STATUS" >&2
  exit 1
}
grep -Fq $'\toc_preview_access\t' "$STAGING" || {
  echo '官网没有返回内测会话。' >&2
  exit 1
}
chmod 0600 "$STAGING"
mv -f -- "$STAGING" "$OUTPUT"
trap - EXIT
printf '已创建安全内测会话：%s\n' "$OUTPUT"
