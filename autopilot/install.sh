#!/bin/sh
# Install OC Autopilot for the current user (no root, no Docker).
#
#   curl -fsSL https://<official>/autopilot/install.sh | sh -s -- --oc https://<your-oc> --token <code>
#   sh install.sh --from ./oc-autopilot-0.1.0.tar.gz      # offline, from a downloaded release
#
# With --oc and --token (the command OC shows under "Add machine"), the
# machine registers itself with that one-time code and starts its service.
#
# Puts everything under ~/.local/share/oc-autopilot and the command at
# ~/.local/bin/oc-autopilot.  The engine is the slim Omnigent build that comes in
# the same release; it only ever listens on 127.0.0.1.
set -eu

BASE="${OC_AUTOPILOT_DOWNLOAD:-https://oc.enjoyapier.cloud/autopilot}"
HOME_DIR="${OC_AUTOPILOT_INSTALL_DIR:-$HOME/.local/share/oc-autopilot}"
BIN_DIR="${OC_AUTOPILOT_BIN_DIR:-$HOME/.local/bin}"
FROM=""
OC_URL=""
TOKEN=""

while [ $# -gt 0 ]; do
  case "$1" in
    --from) FROM="$2"; shift 2 ;;
    --from=*) FROM="${1#--from=}"; shift ;;
    --oc) OC_URL="$2"; shift 2 ;;
    --token) TOKEN="$2"; shift 2 ;;
    *) echo "oc-autopilot install: unknown option $1" >&2; exit 2 ;;
  esac
done

say() { printf '%s\n' "$*"; }
fail() { printf 'oc-autopilot install: %s\n' "$*" >&2; exit 1; }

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
  ARCHIVE="$WORK/oc-autopilot-$VERSION.tar.gz"
  say "下载 OC 自动驾驶 $VERSION …"
  curl -fsSL -o "$ARCHIVE" "$BASE/oc-autopilot-$VERSION.tar.gz"
  curl -fsSL -o "$WORK/SHA256SUMS" "$BASE/SHA256SUMS"
  EXPECTED="$(grep " oc-autopilot-$VERSION.tar.gz\$" "$WORK/SHA256SUMS" | cut -d' ' -f1)"
  [ -n "$EXPECTED" ] || fail "SHA256SUMS 里没有这个版本"
  [ "$(sha256 "$ARCHIVE")" = "$EXPECTED" ] || fail "下载的文件校验不通过"
else
  ARCHIVE="$FROM"
  [ -f "$ARCHIVE" ] || fail "找不到 $ARCHIVE"
fi

tar -xzf "$ARCHIVE" -C "$WORK"
RELEASE="$(find "$WORK" -mindepth 1 -maxdepth 1 -type d -name 'oc-autopilot-*' | head -n 1)"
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
"$VENV/bin/python" -c 'import oc_autopilot, omnigent' || fail "安装后自检失败"

ln -sfn "$VENV" "$HOME_DIR/current"
ln -sf "$HOME_DIR/current/bin/oc-autopilot" "$BIN_DIR/oc-autopilot"
cp "$RELEASE/release.json" "$HOME_DIR/release.json"

# Old versions are removed only after the new one passed its self-check.
for old in "$HOME_DIR"/venv-*; do
  [ "$old" = "$VENV" ] || rm -rf "$old"
done

say "OC 自动驾驶 $VERSION 已安装：$BIN_DIR/oc-autopilot"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) say "提示：把 $BIN_DIR 加到 PATH 里，例如在 ~/.profile 里写 export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
if [ -n "$OC_URL" ] && [ -n "$TOKEN" ]; then
  "$BIN_DIR/oc-autopilot" connect "$OC_URL" --token "$TOKEN" || fail "注册失败；请在 OC 里重新「添加机器」获取新的安装码"
  # The script itself arrives on stdin when piped, so questions go to the terminal.
  if [ -r /dev/tty ] && [ -w /dev/tty ]; then
    printf '%s\n' "现在设置这台机器为哪些项目干活（项目名 + 本机文件夹），直接回车结束：" > /dev/tty
    while :; do
      printf '项目名：' > /dev/tty; read -r PROJECT < /dev/tty || break
      [ -n "$PROJECT" ] || break
      printf '文件夹：' > /dev/tty; read -r FOLDER < /dev/tty || break
      "$BIN_DIR/oc-autopilot" project add "$PROJECT" "$FOLDER" > /dev/tty 2>&1 || true
    done
  fi
  say "完成。回到 OC 页面，这台机器应已显示为在线。"
else
  say "下一步：在 OC 的「自动驾驶」页面点「添加机器」，或运行 oc-autopilot connect https://你的-oc-地址"
fi
