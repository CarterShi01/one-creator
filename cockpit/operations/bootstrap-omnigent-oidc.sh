#!/usr/bin/env bash
# Generate a new first-party Cockpit → Omnigent OIDC configuration bundle.
set -euo pipefail
umask 077

output_dir=""
cockpit_origin="https://oc.enjoyapier.cloud"
omnigent_origin="https://studio.enjoyapier.cloud"
identity_domain="accounts.one-creator.local"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir) output_dir="${2:-}"; shift 2 ;;
    --cockpit-origin) cockpit_origin="${2:-}"; shift 2 ;;
    --omnigent-origin) omnigent_origin="${2:-}"; shift 2 ;;
    --identity-domain) identity_domain="${2:-}"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done

[[ -n "$output_dir" ]] || {
  echo "usage: $0 --output-dir <new-private-directory> [--cockpit-origin URL] [--omnigent-origin URL]" >&2
  exit 2
}
[[ "$output_dir" != "/" && "$output_dir" != "/home" && "$output_dir" != "/root" ]] || {
  echo "refusing unsafe output directory" >&2; exit 2;
}
[[ "$cockpit_origin" =~ ^https://[^/?#]+$ && "$omnigent_origin" =~ ^https://[^/?#]+$ ]] || {
  echo "origins must be bare HTTPS origins" >&2; exit 2;
}
[[ "$identity_domain" =~ ^[a-z0-9.-]+$ ]] || {
  echo "identity domain must be lowercase DNS-like text" >&2; exit 2;
}
command -v openssl >/dev/null 2>&1 || { echo "openssl is required" >&2; exit 1; }
command -v base64 >/dev/null 2>&1 || { echo "base64 is required" >&2; exit 1; }

if [[ -e "$output_dir" ]]; then
  echo "refusing existing output directory: $output_dir" >&2
  exit 1
fi
mkdir -p "$output_dir"
private_key="$output_dir/oidc-signing-key.pem"
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$private_key" 2>/dev/null
private_key_b64="$(base64 -w 0 "$private_key")"
client_secret="$(openssl rand -hex 32)"

cat >"$output_dir/cockpit-oidc.env" <<EOF
OC_OIDC_PROVIDER_ENABLED=1
OC_OIDC_ISSUER=${cockpit_origin}/api/oidc
OC_OIDC_IDENTITY_DOMAIN=${identity_domain}
OC_OIDC_SIGNING_PRIVATE_KEY_B64=${private_key_b64}
OC_OMNIGENT_WORKBENCH_URL=${omnigent_origin}
OC_OMNIGENT_OIDC_CLIENT_ID=omnigent-cockpit
OC_OMNIGENT_OIDC_CLIENT_SECRET=${client_secret}
OC_OMNIGENT_OIDC_REDIRECT_URI=${omnigent_origin}/auth/callback
EOF

cat >"$output_dir/omnigent-oidc.env" <<EOF
# Keep accounts until the identity-migration dry run and backup both pass.
OC_OMNIGENT_AUTH_PROVIDER=accounts
OC_OMNIGENT_OIDC_ISSUER=${cockpit_origin}/api/oidc
OC_OMNIGENT_OIDC_CLIENT_ID=omnigent-cockpit
OC_OMNIGENT_OIDC_CLIENT_SECRET=${client_secret}
OC_OMNIGENT_OIDC_REDIRECT_URI=${omnigent_origin}/auth/callback
# Copy the existing OC_OMNIGENT_ACCOUNTS_COOKIE_SECRET value here at cutover.
OC_OMNIGENT_OIDC_COOKIE_SECRET=
OC_OMNIGENT_OIDC_ALLOWED_DOMAINS=${identity_domain}
OC_OMNIGENT_OIDC_LOGOUT_REDIRECT_URI=${cockpit_origin}/
OC_OMNIGENT_OIDC_SESSION_TTL_HOURS=1
EOF

chmod 600 "$private_key" "$output_dir/cockpit-oidc.env" "$output_dir/omnigent-oidc.env"
printf 'OIDC bundle created in %s\nMerge each .env fragment only into its named deployment; keep this directory private.\n' "$output_dir"
