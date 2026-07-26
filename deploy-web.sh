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
# 需要 sudo(写 /var/www 与 reload nginx)。deploy 用户若无免密 sudo,会提示输密码。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/web-dist"
DST="${OC_WEB_ROOT:-/var/www/oc-cockpit}"

if [ "${1:-}" != "--no-build" ]; then
  echo "== 构建前端(容器内,不需要宿主 node)=="
  docker compose -f "$HERE/docker-compose.yml" run --rm web
fi

[ -f "$SRC/index.html" ] || { echo "✗ $SRC/index.html 不存在 —— 构建没产出,先看上一步的输出"; exit 1; }

echo "== 发布 $SRC → $DST =="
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

echo "== 校验 =="
sudo nginx -t
sudo systemctl reload nginx

# 发布后自证:比对 index.html 的哈希,防"以为发了其实没发"。
a=$(sha256sum "$SRC/index.html" | cut -c1-12)
b=$(sudo sha256sum "$DST/index.html" | cut -c1-12)
if [ "$a" = "$b" ]; then
  echo "✓ 已发布  index.html sha=$a"
else
  echo "✗ 源与目标不一致(src=$a dst=$b)—— 发布没生效"; exit 1
fi
