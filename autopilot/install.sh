#!/bin/sh
# Install OC Autopilot for the current user (no root, no Docker).
#
#   curl -fsSL https://<official>/autopilot/install.sh | sh -s -- --oc https://<your-oc> --token <code>
#   sh install.sh --from ./oc-autopilot-0.1.0.tar.gz      # offline, from a downloaded release
#
# With --oc and --token (the command OC shows under "Add machine"), the
# machine registers itself with that one-time code and starts its service.
# During private preview, the official-site code is read silently from the
# terminal and exchanged for a temporary download cookie. It is separate from
# the selected OC's single-use machine registration token.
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
  command -v openssl >/dev/null 2>&1 || fail "需要 OpenSSL 来验证官方发布签名"
  COOKIE_JAR="$WORK/preview.cookies"
  if [ -n "${OC_PREVIEW_ACCESS_CODE_FILE:-}" ]; then
    [ "${OC_PREVIEW_ACCESS_CODE_FILE#/}" != "$OC_PREVIEW_ACCESS_CODE_FILE" ] && \
      [ -f "$OC_PREVIEW_ACCESS_CODE_FILE" ] && [ ! -L "$OC_PREVIEW_ACCESS_CODE_FILE" ] || \
      fail "OC_PREVIEW_ACCESS_CODE_FILE 必须是绝对路径的普通文件"
    IFS= read -r PREVIEW_CODE < "$OC_PREVIEW_ACCESS_CODE_FILE" || true
  elif [ -r /dev/tty ] && [ -w /dev/tty ]; then
    printf 'OC 自动驾驶：请输入官网内测码（输入不会显示）：' > /dev/tty
    stty -echo < /dev/tty 2>/dev/null || true
    READ_STATUS=0
    IFS= read -r PREVIEW_CODE < /dev/tty || READ_STATUS=$?
    stty echo < /dev/tty 2>/dev/null || true
    printf '\n' > /dev/tty
    [ "$READ_STATUS" -eq 0 ] || fail "未能读取内测码"
  else
    fail "当前内测版需要内测码；请在交互式终端运行，或设置 OC_PREVIEW_ACCESS_CODE_FILE"
  fi
  case "$PREVIEW_CODE" in *[!A-Za-z0-9-]*|'') fail "内测码格式不正确" ;; esac
  [ "${#PREVIEW_CODE}" -ge 20 ] && [ "${#PREVIEW_CODE}" -le 128 ] || fail "内测码格式不正确"
  printf '{"code":"%s"}' "$PREVIEW_CODE" | curl -fsS --proto '=https' --tlsv1.2 \
    --max-time 30 --cookie-jar "$COOKIE_JAR" --header 'Content-Type: application/json' \
    --data-binary @- "${BASE%/autopilot}/api/preview/access" >/dev/null || fail "官网内测码未通过验证"
  unset PREVIEW_CODE
  grep -Fq 'oc_preview_access' "$COOKIE_JAR" || fail "官网没有签发下载凭证"

  curl -fsS --proto '=https' --tlsv1.2 --cookie "$COOKIE_JAR" \
    -o "$WORK/release.json" "$BASE/release.json"
  curl -fsS --proto '=https' --tlsv1.2 --cookie "$COOKIE_JAR" \
    -o "$WORK/release.json.sig" "$BASE/release.json.sig"
  cat > "$WORK/release-public.pem" <<'PUBLIC_KEY'
-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEArpO/4qFr05C2WiIrf0uznnhW2jDxe2r2rEqXHGzrZVo=
-----END PUBLIC KEY-----
PUBLIC_KEY
  openssl pkeyutl -verify -pubin -inkey "$WORK/release-public.pem" -rawin \
    -in "$WORK/release.json" -sigfile "$WORK/release.json.sig" >/dev/null 2>&1 || \
    fail "官方发布签名校验失败"
  METADATA="$($PYTHON - "$WORK/release.json" <<'PY'
import json, re, sys
value = json.load(open(sys.argv[1], encoding="utf-8"))
if (not isinstance(value, dict) or set(value) != {"schema", "version", "source_revision", "created_at", "archive", "installer", "engine"}
        or value.get("schema") != "oc.autopilot-publication/1"
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z]+(?:\.[0-9A-Za-z]+)*)?", str(value.get("version") or ""))
        or not re.fullmatch(r"[0-9a-f]{40}", str(value.get("source_revision") or ""))):
    raise SystemExit("invalid publication")
row = value.get("archive")
if (not isinstance(row, dict) or set(row) != {"file", "size", "sha256"}
        or row.get("file") != f"oc-autopilot-{value['version']}.tar.gz"
        or not isinstance(row.get("size"), int) or not 0 < row["size"] <= 536870912
        or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256") or ""))):
    raise SystemExit("invalid archive")
print(value["version"]); print(row["file"]); print(row["size"]); print(row["sha256"])
PY
)" || fail "官方发布清单格式不正确"
  VERSION="$(printf '%s\n' "$METADATA" | sed -n '1p')"
  FILE="$(printf '%s\n' "$METADATA" | sed -n '2p')"
  SIZE="$(printf '%s\n' "$METADATA" | sed -n '3p')"
  EXPECTED="$(printf '%s\n' "$METADATA" | sed -n '4p')"
  ARCHIVE="$WORK/$FILE"
  say "下载 OC 自动驾驶 $VERSION …"
  curl -fS --progress-bar --proto '=https' --tlsv1.2 --max-filesize "$SIZE" \
    --retry 5 --retry-delay 2 --retry-connrefused --cookie "$COOKIE_JAR" \
    -o "$ARCHIVE" "$BASE/$FILE" || fail "下载失败；请检查网络或内测资格后重试"
  [ "$(wc -c < "$ARCHIVE" | tr -d '[:space:]')" = "$SIZE" ] || fail "下载文件大小不正确"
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
