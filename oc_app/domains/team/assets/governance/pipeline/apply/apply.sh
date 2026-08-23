#!/usr/bin/env bash
# Team business truth release pipeline. Team owns only source; Agent Profile and
# Distribution own compilation and installation respectively.
set -euo pipefail

if [ "${1:-}" = "" ]; then
  echo "用法:apply.sh \"<commit message>\" | --deploy-only" >&2
  exit 2
fi

REPO="$(cd "$(dirname "$0")/../../../../../../.." && pwd)"
cd "$REPO"
GIT="git -C $REPO -c safe.directory=$REPO -c safe.directory=* -c user.name=team-builder -c user.email=team-builder@one-creator.local"
MODE_COMMIT=1
[ "$1" = "--deploy-only" ] && { MODE_COMMIT=0; shift || true; }
MSG=""
[ "$MODE_COMMIT" = 1 ] && { MSG="$1"; shift || true; }

echo "▶ validate Team business truth"
uv run python oc_app/domains/team/assets/team-ops/validate.py
uv run python oc_app/domains/team/assets/team-ops/check_doc_drift.py

echo "▶ compile AgentProfileRelease"
uv run python distribution/profiles/ops/compile.py

echo "▶ verify OC App capability manifest is current"
uv run python oc_app/ops/compile_capability_manifest.py --check

echo "▶ package Distribution targets"
uv run python distribution/package/build_release.py

if [ "$MODE_COMMIT" = 1 ]; then
  $GIT add -- oc_app/domains/team/ distribution/.gen/profiles/ distribution/.gen/releases/
  if $GIT diff --cached --quiet -- oc_app/domains/team/ distribution/.gen/profiles/ distribution/.gen/releases/; then
    echo "▶ 无改动 → 跳过提交"
  else
    $GIT diff --cached --stat -- oc_app/domains/team/ distribution/.gen/profiles/ distribution/.gen/releases/
    $GIT commit -m "$MSG" -- oc_app/domains/team/ distribution/.gen/profiles/ distribution/.gen/releases/
    echo "✓ 已本地提交 $($GIT rev-parse --short HEAD)；push 仍由创始人控制。"
  fi
fi

# Resident Hermes is a target adapter application, not Team deployment logic.
HHOME="${HERMES_HOME:-$(ls -d /home/*/.hermes 2>/dev/null | head -1)}"
HHOME="${HHOME:-$HOME/.hermes}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
python3 - "$REPO/distribution/.gen/releases/hermes.tar.gz" "$TMP" <<'PY'
import pathlib,sys,tarfile
archive,destination=map(pathlib.Path,sys.argv[1:])
with tarfile.open(archive) as tar:
    for item in tar.getmembers():
        p=pathlib.PurePosixPath(item.name)
        if p.is_absolute() or ".." in p.parts or item.issym() or item.islnk():
            raise SystemExit("unsafe package member: "+item.name)
    tar.extractall(destination,filter="data")
PY
HERMES_PYTHON="${OC_HERMES_PYTHON:-python3}"
[ -x /opt/hermes/.venv/bin/python ] && HERMES_PYTHON=/opt/hermes/.venv/bin/python
"$HERMES_PYTHON" "$TMP/apply.py" --root "$HHOME" \
  --state "${OC_HERMES_INSTALL_STATE:-$HHOME/.oc/installations/hermes/user.json}" \
  --adopt
echo "✓ Hermes 已按 Distribution ledger 收敛；其他 Hand 运行 oc sync。"
