# ContextOctopus Marketplace setup runs only in an interactive root SSH shell.
[ "$(id -u)" -eq 0 ] || return 0
case $- in
  *i*) ;;
  *) return 0 ;;
esac
[ -t 0 ] && [ -t 1 ] || return 0
[ -n "${SSH_CONNECTION:-}" ] || return 0
[ "${CONTEXTOCTOPUS_FIRST_LOGIN_ACTIVE:-0}" = 0 ] || return 0
[ ! -f /opt/contextoctopus-bootstrap/state/ready.json ] || return 0

CONTEXTOCTOPUS_FIRST_LOGIN_ACTIVE=1
export CONTEXTOCTOPUS_FIRST_LOGIN_ACTIVE
printf '\nContextOctopus private instance setup\n'
printf 'Your model credential stays on this Droplet and is entered in a hidden prompt.\n\n'
if ! /usr/local/sbin/contextoctopus-first-login; then
  printf '\nSetup did not finish. Fix the reported issue, then reconnect or run:\n'
  printf '  sudo /usr/local/sbin/contextoctopus-first-login\n\n'
fi
unset CONTEXTOCTOPUS_FIRST_LOGIN_ACTIVE
