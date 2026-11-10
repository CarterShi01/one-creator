#!/bin/sh
# Install OC Sprite for the current user (no root, no Docker).
#
#   curl -fsSL https://<official>/sprite/install.sh | sh
#   sh install.sh --from ./oc-sprite-0.1.0.tar.gz        # offline, from a downloaded release
#
# Puts everything under ~/.local/share/oc-sprite and the command at
# ~/.local/bin/oc-sprite.  The engine is the slim Omnigent build that comes in
# the same release; it only ever listens on 127.0.0.1.
set -eu

BASE="${OC_SPRITE_DOWNLOAD:-https://oc.enjoyapier.cloud/sprite}"
HOME_DIR="${OC_SPRITE_INSTALL_DIR:-$HOME/.local/share/oc-sprite}"
BIN_DIR="${OC_SPRITE_BIN_DIR:-$HOME/.local/bin}"
FROM=""

while [ $# -gt 0 ]; do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    --from=*) FROM="${1#--from=}"; shift ;;
    *) echo "oc-sprite install: unknown option $1" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
fail() { printf 'oc-sprite install: %s\n' "$*" >&2; exit 1; }

case "$(uname -s)" in
  Linux|Darwin) ;;
  *) fail "只支持 Linux 和 macOS" ;;
esac

PYTHON=""
for candidate in python3.13 python3.12 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    PYTHON="$(command -v "$candidate")"; break
  fi
done
[ -n "$PYTHON" ] || fail "需要 Python 3.12 或更新版本（python3.12）"

sha256() {
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
  else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

if [ -z "$FROM" ]; then
  command -v curl >/dev/null 2>&1 || fail "需要 curl"
  VERSION="$(curl -fsSL "$BASE/LATEST" | tr -d '[:space:]')"
  [ -n "$VERSION" ] || fail "无法读取最新版本"
  ARCHIVE="$WORK/oc-sprite-$VERSION.tar.gz"
  say "下载 OC 小精灵 $VERSION …"
  curl -fsSL -o "$ARCHIVE" "$BASE/oc-sprite-$VERSION.tar.gz"
  curl -fsSL -o "$WORK/SHA256SUMS" "$BASE/SHA256SUMS"
  EXPECTED="$(grep " oc-sprite-$VERSION.tar.gz\$" "$WORK/SHA256SUMS" | cut -d' ' -f1)"
  [ -n "$EXPECTED" ] || fail "SHA256SUMS 里没有这个版本"
  [ "$(sha256 "$ARCHIVE")" = "$EXPECTED" ] || fail "下载的文件校验不通过"
else
  ARCHIVE="$FROM"
  [ -f "$ARCHIVE" ] || fail "找不到 $ARCHIVE"
fi

tar -xzf "$ARCHIVE" -C "$WORK"
RELEASE="$(find "$WORK" -mindepth 1 -maxdepth 1 -type d -name 'oc-sprite-*' | head -n 1)"
[ -n "$RELEASE" ] || fail "发布包内容不完整"
VERSION="$(cat "$RELEASE/VERSION")"

mkdir -p "$HOME_DIR" "$BIN_DIR"
VENV="$HOME_DIR/venv-$VERSION"
rm -rf "$VENV"
say "安装到 $HOME_DIR …"
if command -v uv >/dev/null 2>&1; then
  uv venv -q -p "$PYTHON" "$VENV"
  VIRTUAL_ENV="$VENV" uv pip install -q --require-hashes -r "$RELEASE/requirements.lock"
  VIRTUAL_ENV="$VENV" uv pip install -q --no-deps "$RELEASE"/wheels/*.whl
else
  "$PYTHON" -m venv "$VENV" || fail "无法创建虚拟环境（Debian/Ubuntu 请先装 python3.12-venv）"
  "$VENV/bin/python" -m pip install -q --upgrade pip >/dev/null 2>&1 || true
  "$VENV/bin/python" -m pip install -q --require-hashes -r "$RELEASE/requirements.lock"
  "$VENV/bin/python" -m pip install -q --no-deps "$RELEASE"/wheels/*.whl
fi
"$VENV/bin/python" -c 'import oc_sprite, omnigent' || fail "安装后自检失败"

ln -sfn "$VENV" "$HOME_DIR/current"
ln -sf "$HOME_DIR/current/bin/oc-sprite" "$BIN_DIR/oc-sprite"
cp "$RELEASE/release.json" "$HOME_DIR/release.json"

# Old versions are removed only after the new one passed its self-check.
for old in "$HOME_DIR"/venv-*; do
  [ "$old" = "$VENV" ] || rm -rf "$old"
done

say "OC 小精灵 $VERSION 已安装：$BIN_DIR/oc-sprite"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) say "提示：把 $BIN_DIR 加到 PATH 里，例如在 ~/.profile 里写 export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
say "下一步：oc-sprite connect https://你的-oc-地址"
