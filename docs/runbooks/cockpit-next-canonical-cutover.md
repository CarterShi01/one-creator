---
name: cockpit-next-canonical-cutover
description: Dormant 的 Cockpit Next canonical 切换与静态回退资料；当前产品入口保持 oc-next
status: dormant
date: 2026-09-04
---

# Cockpit Next canonical 切换

> **Dormant · 不执行：** Founder 于 2026-09-04 通过 ADR-0132 决定保持
> `oc-next.enjoyapier.cloud` 为独立产品入口，不切换 `oc.enjoyapier.cloud`，也不创建 `oc-legacy` 或退役
> Legacy。本页只保留为未来若重新立项时的审计资料；下面的参数和脚本不构成当前授权。

## 不可越过的门

`oc.enjoyapier.cloud` 切换只在以下条件同时成立后执行：M12 release gate 全绿、P0/P1 为 0、Founder 明确
批准、锁定候选 revision、`oc-legacy.enjoyapier.cloud` 已有指向北京公网机的 DNS 且 HTTPS/登录/API/深链
smoke 通过。没有 Founder 批准时，`cutover-cockpit-next.sh` 的必需参数也不得代替授权。

当前产品范围依 ADR-0131 是桌面 Web 与可安装移动 Web；iOS/Windows 原生容器不属于本次门槛。

## 1. 锁定候选与备份

统一候选先以正式 origin 配置构建到 immutable release 目录，但不改动 `current` 指针，因此 Founder 批准前
`oc-next` 仍提供已验证的 M12 preview。记录 revision、Git commit、`index.html` SHA-256、SBOM 和 M12
回退演练收据。不要删除当前 M8 或旧 Legacy 静态产物。

```bash
OC_NEXT_BUILD_REVISION=m13-YYYYMMDDa \
OC_NEXT_APP_ORIGIN=https://oc.enjoyapier.cloud \
OC_NEXT_LEGACY_ORIGIN=https://oc-legacy.enjoyapier.cloud \
OC_NEXT_ACTIVATE=0 \
bash cockpit/deploy-web-next.sh

readlink /var/www/oc-cockpit-next/current
sha256sum /var/www/oc-cockpit-next/releases/m13-YYYYMMDDa/index.html
cp -a /etc/nginx/sites-available/oc-cockpit /var/backups/oc-cockpit-before-next.conf
```

## 2. 先建立 Legacy 回退域名

先在 DNS Provider 创建 `oc-legacy.enjoyapier.cloud` 指向与 `oc.enjoyapier.cloud` 相同的北京入口。等待公网
解析后，在已同步本仓库 `cockpit/` 的北京机以 root 执行：

```bash
OC_LEGACY_REVISION=pre-next-YYYYMMDDa bash cockpit/operations/prepare-cockpit-legacy.sh
curl -fsS https://oc-legacy.enjoyapier.cloud/api/health
curl -fsS 'https://oc-legacy.enjoyapier.cloud/?v=map&kind=projects' >/dev/null
```

使用独立浏览器会话验证登录；旧域名的 host-scoped cookie 不会也不应复制。确认完整 Legacy title、API、
Project 深链和静态资源后，才可进入 canonical 门。

## 3. Founder 批准后的原子切换

脚本保留合并在原 Nginx 文件里的 `mcp.enjoyapier.cloud` server，先备份 live 文件，再把 `current` 原子指向
已锁定且包含 `oc-legacy` 回退 origin 的 M13 artifact，执行 `nginx -t` 后 reload；任一 smoke 失败会自动恢复
Nginx 备份和此前的 `current` 指针。只切静态前端/origin，业务 Authority 和数据库不迁移，因此数据库无需回滚。

```bash
export OC_NEXT_EXPECTED_REVISION=m13-YYYYMMDDa
sudo -E bash cockpit/operations/cutover-cockpit-next.sh --approve-canonical
```

完成后验证六入口、Account 登录/退出、Today 写收据、Project→Task→Attempt→Session、Assistant SSE、
Automation 确认、Team/Infra/System、Knowledge/Files、Omnigent iframe/独立打开、390px PWA、缓存和 revision。
保留 `oc-next` 作为 preview channel，不做丢弃 path/query/hash 的重定向。

## 4. 立即回退条件

无法登录、核心写入错误/重复、Project 执行链中断、大面积深链失效、Omnigent 不可进入、Authority 表达错误
或不能现场修复的 P0/P1，均立即静态回退。使用切换收据输出的精确 backup 路径：

```bash
sudo bash cockpit/operations/rollback-cockpit-cutover.sh \
  --approve-rollback /var/backups/oc-cockpit-cutover/oc-cockpit.<timestamp>.conf
```

回退后复验 Legacy title、`/api/health`、登录和一条 Project 深链。不得回滚数据库。

## 5. 观察与最终退役

至少完成一个约定的完整自用周期且无 P0/P1 后，才删除 canonical 中的 Legacy 引导、旧自动发布和
Legacy-only UI/CSS。先收割仍有价值的 Contract/test/fixtures，再下线 `oc-legacy`；退役是独立、可审计的
最后动作，不能与首次切换同批删除。
