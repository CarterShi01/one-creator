#!/usr/bin/env bash
# deploy-web.sh — 构建前端并发布到 nginx 的静态根。北京机上跑。
#
# ## 为什么需要这个脚本(不是"多此一举的封装")
#
# nginx worker(www-data)**穿不过 `/home/deploy`**(750, deploy:deploy),
# 所以静态根不能直接指 `/home/deploy/oc-cockpit/web-dist`。
# 2026-07-27 首次上线就撞了:`oc.enjoyapier.cloud` 返回 403。
#
# 没有放宽 `/home/deploy` 的权限 —— 那会把整个 home 暴露给 www-data,
# 为了发个前端不值得。改成把产物复制到 `/var/www/oc-cockpit`。
#
# 但"复制"如果是手工的,就成了一个**静默失败点**:
# 重新 `docker compose run --rm web` 之后忘了复制,nginx 继续发旧文件,
# 没有任何报错 —— 页面看起来正常,只是不是新版。这类 bug 最难被发现,
# 因为它不产生任何信号。所以把它固化成一条命令。
#
# ## 用法
#
#   bash deploy-web.sh            # 构建 + 发布 + reload
#   bash deploy-web.sh --no-build # 只发布已有的 ./web-dist
#
# 优先用 sudo(写 /var/www 与 reload nginx)。北京机 deploy 用户没有免密 sudo 时,
# 退回到 Docker bind mount 写静态根；静态文件替换不需要 nginx reload。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/web-dist"
DST="${OC_WEB_ROOT:-/var/www/oc-cockpit}"
ALPINE_IMAGE="${OC_DEPLOY_ALPINE_IMAGE:-alpine:3.20}"

can_sudo() {
  command -v sudo >/dev/null 2>&1 && sudo -n true >/dev/null 2>&1
}

clean_dir_with_docker() {
  local dir="$1"
  mkdir -p "$dir"
  docker run --rm -v "$dir:/target" "$ALPINE_IMAGE" sh -lc \
    'rm -rf /target/* /target/.[!.]* /target/..?* 2>/dev/null || true'
}

publish_with_docker() {
  docker run --rm -v "$SRC:/src:ro" -v "$DST:/dst" "$ALPINE_IMAGE" sh -lc '
    set -eu
    rm -rf /dst/* /dst/.[!.]* /dst/..?* 2>/dev/null || true
    cp -a /src/. /dst/
    chown -R 0:0 /dst
    find /dst -type d -exec chmod 755 {} +
    find /dst -type f -exec chmod 644 {} +
  '
}

echo "== 校验并启用 nginx 压缩 =="
bash "$HERE/operations/install-performance-nginx.sh"

if [ "${1:-}" != "--no-build" ]; then
  echo "== 构建前端(容器内,不需要宿主 node)=="
  # run 不会隐式重建镜像。先 build,否则 git pull 后可能仍拿旧 web 镜像产出旧 bundle。
  docker compose -f "$HERE/docker-compose.yml" build web
  # web-dist 由容器 root 写入,宿主 deploy 用户可能删不动；用 Docker 清空最稳。
  clean_dir_with_docker "$SRC"
  docker compose -f "$HERE/docker-compose.yml" run --rm web
fi

[ -f "$SRC/index.html" ] || { echo "✗ $SRC/index.html 不存在 —— 构建没产出,先看上一步的输出"; exit 1; }

echo "== 发布 $SRC → $DST =="
if can_sudo; then
  sudo mkdir -p "$DST"
  # 用 --delete 保证是**替换**而不是叠加:旧版残留的 assets 会让缓存行为难以推理。
  if command -v rsync >/dev/null 2>&1; then
    sudo rsync -a --delete "$SRC"/ "$DST"/
  else
    sudo find "$DST" -mindepth 1 -delete
    sudo cp -a "$SRC"/. "$DST"/
  fi

  sudo chown -R root:root "$DST"
  sudo find "$DST" -type d -exec chmod 755 {} +
  sudo find "$DST" -type f -exec chmod 644 {} +

  echo "== 校验 nginx =="
  sudo nginx -t
  sudo systemctl reload nginx
else
  echo "== sudo 不可用,用 Docker 发布静态文件(不 reload nginx)=="
  publish_with_docker
fi

# 发布后自证:比对 index.html 的哈希,防"以为发了其实没发"。
a=$(sha256sum "$SRC/index.html" | cut -c1-12)
if can_sudo; then
  b=$(sudo sha256sum "$DST/index.html" | cut -c1-12)
else
  b=$(docker run --rm -v "$DST:/dst:ro" "$ALPINE_IMAGE" sh -lc \
    'sha256sum /dst/index.html | cut -c1-12')
fi
if [ "$a" = "$b" ]; then
  echo "✓ 已发布  index.html sha=$a"
else
  echo "✗ 源与目标不一致(src=$a dst=$b)—— 发布没生效"; exit 1
fi
