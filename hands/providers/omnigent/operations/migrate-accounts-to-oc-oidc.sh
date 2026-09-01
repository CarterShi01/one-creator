#!/usr/bin/env bash
# Remap the existing Omnigent founder principal to the stable OC OIDC identity.
set -euo pipefail

founder_account=""
omnigent_user=""
identity_domain="accounts.one-creator.local"
commit=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --founder-account) founder_account="${2:-}"; shift 2 ;;
    --omnigent-user) omnigent_user="${2:-}"; shift 2 ;;
    --identity-domain) identity_domain="${2:-}"; shift 2 ;;
    --commit) commit=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

[[ "$founder_account" =~ ^[a-z0-9][a-z0-9-]{0,30}[a-z0-9]$ ]] || {
  echo "--founder-account must be a valid active OC Account id" >&2; exit 2;
}
[[ "$omnigent_user" =~ ^[A-Za-z0-9._@+-]+$ ]] || {
  echo "--omnigent-user must name the current Omnigent founder principal" >&2; exit 2;
}
[[ "$identity_domain" =~ ^[a-z0-9.-]+$ ]] || {
  echo "--identity-domain must be lowercase DNS-like text" >&2; exit 2;
}

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$repo_root"
docker inspect oc-omnigent-server >/dev/null 2>&1 || {
  echo "oc-omnigent-server is not running" >&2; exit 1;
}

target="${founder_account}@${identity_domain}"
if [[ $commit -eq 1 ]]; then
  backup="$(hands/providers/omnigent/operations/omnigent-backup.sh)"
  printf 'Verified pre-migration backup: %s\n' "$backup"
fi

docker exec \
  -e "OC_OIDC_OLD_ID=$omnigent_user" \
  -e "OC_OIDC_NEW_ID=$target" \
  -e "OC_OIDC_COMMIT=$commit" \
  oc-omnigent-server sh -eu -c '
    set -- debug migrate-accounts-to-oidc "$DATABASE_URL" --map "$OC_OIDC_OLD_ID=$OC_OIDC_NEW_ID"
    if [ "$OC_OIDC_COMMIT" = 1 ]; then set -- "$@" --commit; fi
    exec omnigent "$@"
  ' | sed -E 's#(database: ).*#\1[redacted]#'

if [[ $commit -eq 1 ]]; then
  docker exec -e "OC_OIDC_ADMIN_ID=$target" oc-omnigent-server sh -eu -c '
    umask 077
    touch /data/admins
    grep -Fqx "$OC_OIDC_ADMIN_ID" /data/admins || printf "%s\n" "$OC_OIDC_ADMIN_ID" >>/data/admins
    chmod 600 /data/admins
  '
  printf 'Founder admin roster updated for %s. Set OC_OMNIGENT_AUTH_PROVIDER=oidc and restart only after the Cockpit issuer is live.\n' "$target"
else
  printf 'Dry run only. Review every changed table, then rerun with --commit.\n'
fi
