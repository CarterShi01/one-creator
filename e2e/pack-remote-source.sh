#!/usr/bin/env bash
# Emit an archive containing exactly the tracked files from one committed
# revision. Pipe it to a remote tar process; credentials and ignored artifacts
# can never enter the archive.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
REVISION="${1:-HEAD}"

git -C "$REPO" cat-file -e "${REVISION}^{commit}"
git -C "$REPO" archive --format=tar "$REVISION"
