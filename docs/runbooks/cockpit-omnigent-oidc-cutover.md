# Cockpit → Omnigent OIDC 生产切换 Runbook

> 状态：代码和自动化门禁已就绪；本文动作尚未在生产执行
>
> **2026-11-08 更新：** Panel 已移除，OIDC provider 现在由 OC App 提供（`oc_app/http_api/oidc/provider.py`），
> issuer 为 `<origin>/v1/oidc`。Personal 部署由安装器本地生成 signing key 与 Client secret，并在
> `deployment/personal/compose.yaml` 中为 `oc-app` 与 `omnigent-server` 写入对应变量，因此新 Instance 不需要第 2、4 节的手工步骤。
> 原 `cockpit/operations/bootstrap-omnigent-oidc.sh` 与北京公网 Panel 部署已删除；第 5–8 节的 Omnigent 侧迁移、
> 验收与回滚仍适用于把既有 Omnigent `accounts` 用户迁到 OC OIDC。
>
> 适用：三人阶段，从 Omnigent `accounts` 登录切到 Cockpit Account 无感 OIDC

## 1. 边界与停止条件

本切换只统一可见登录，不改变 terminal/files/WS/SSE 数据路径，也不自动扩大 Omnigent 历史 Session ACL。任一条件不满足就停止：

- Cockpit 与 Omnigent 两个公网 origin 没有有效 HTTPS，或不属于同一 registrable site（OC Session 为 `SameSite=Lax`，写请求另有 Origin 校验）；
- 无法先完成 Omnigent 数据库备份；
- 当前 Founder 的 OC Account ID 或待迁移的 Omnigent username 未经只读核对；
- issuer discovery/JWKS 不能从 Omnigent 宿主访问；
- Nginx 固定 completion route 未生效；
- 需要把 private key/client secret 放进前端、Git 或 URL 才能继续。

当前已核对的迁移示例是 OC Founder Account `carter` 对应 Omnigent human user `root`。`host-beijing`、`host-singapore`、`local` 是服务/保留身份，不得纳入 human identity migration。

## 2. 生成和分发秘密

在受信任运维机选择一个尚不存在的专用目录：

原 bootstrap 脚本已随 Panel 删除。Personal 安装器在首次启动时本地生成 RSA signing key（`OC_OIDC_SIGNING_PRIVATE_KEY_B64`）
与 Client secret（`OC_OMNIGENT_OIDC_CLIENT_SECRET`），只注入 `oc-app` 与 `omnigent-server` 容器；前端构建不接收任何 secret。
手工准备时保持 secret 目录 `0700`、文件 `0600`。

首次准备时先令 `OC_OIDC_PROVIDER_ENABLED=0`，完成下面的路由和只读检查后再启用。

## 3. 安装固定返回路由

北京 Studio 使用：

```text
hands/providers/omnigent/operations/omnigent-studio.nginx.conf
```

其他环境按：

```text
hands/providers/omnigent/operations/omnigent-ingress.nginx.example.conf
```

验证 Nginx 配置后 reload。`/auth/oc-complete` 必须固定 302 到
`https://oc.enjoyapier.cloud/cockpit?omnigent_auth=complete`，不能接受调用方提供的目标地址。

## 4. 启用并验证 Cockpit issuer

在 `oc-app` 环境中设置 `OC_OIDC_PROVIDER_ENABLED=1`（Personal compose 默认开启，issuer 为 `${OC_PRIVATE_PUBLIC_ORIGIN}/v1/oidc`），重启 `oc-app`。随后验证（`<origin>` 为私有 Instance 的 HTTPS origin）：

```bash
curl -fsS https://<origin>/v1/oidc/.well-known/openid-configuration
curl -fsS https://<origin>/v1/oidc/jwks
```

检查 discovery 中 issuer、authorization endpoint、token endpoint、JWKS URI 均为精确 Cockpit HTTPS origin；JWKS 只含公钥。错误 `client_id`、callback、非 S256 challenge 必须 fail closed。

此时 Omnigent 仍为 `accounts`，用户流量不受影响。

## 5. 备份优先迁移 human identity

先 dry-run：

```bash
hands/providers/omnigent/operations/migrate-accounts-to-oc-oidc.sh \
  --founder-account carter \
  --omnigent-user root \
  --identity-domain accounts.one-creator.local
```

确认只出现一条 `root -> carter@accounts.one-creator.local`，且服务身份完全不变，再执行：

```bash
hands/providers/omnigent/operations/migrate-accounts-to-oc-oidc.sh \
  --founder-account carter \
  --omnigent-user root \
  --identity-domain accounts.one-creator.local \
  --commit
```

`--commit` 会先调用现有 verified backup，再运行上游事务型 identity migration，成功后才更新 Omnigent admins 文件。保留脚本输出的备份位置，但不要把数据库 URL 复制到工单或聊天。

Partner 首次经 OIDC 登录会按 Omnigent 原生规则创建对应 human user。Partner 能否看到历史 Omnigent Session 仍由 Omnigent ACL 决定；本切换不以 admin 权限模拟“数据暂不隔离”。

## 6. 切换 Omnigent provider

将 Omnigent fragment 合入核心机 `.env`：

```dotenv
OC_OMNIGENT_AUTH_PROVIDER=oidc
OC_OMNIGENT_OIDC_SESSION_TTL_HOURS=1
```

首期让 `OC_OMNIGENT_OIDC_COOKIE_SECRET` 沿用现有 accounts cookie secret，避免无关服务/device grant 因切换被同时打断。然后只重建 Omnigent Server：

```bash
./ops/deploy/up.sh --image ghcr.io/omnigent-ai/omnigent-server:v0.14.0@sha256:9a964b9eb9c60122faf4f1fbbcd8e4284029978467dd3056871828c5df5e042f
docker compose ps omnigent-server
curl -fsS http://127.0.0.1:6767/health
```

## 7. 验收

用 Founder 和 Partner 各执行一次：

1. 只在 Cockpit 登录；
2. 从带 `session/project/task` 的链接进入执行台；
3. 确认没有 Omnigent 用户名/密码页，自动回到同一个 deep-link；
4. 刷新和再次进入不重复顶层跳转；
5. 独立打开仍可用，但不承担认证步骤；
6. 一次 Cockpit 退出后，Omnigent cookie 被 `/auth/logout` 清除；
7. 浏览器 URL、sessionStorage 和静态 JS 中没有 bearer、Client secret 或 private key。

同时验证 Host/Runner 仍在线。当前 Gate C 限制必须记入上线记录：OC suspend 不能保证 60 秒内主动断开既有 Omnigent WS；现阶段 human Session 绝对 TTL 为 1 小时，完成上游 epoch/back-channel/disconnect 前不能宣称 60 秒撤销 SLA。

## 8. 回滚

若无感 handoff 失败但 Omnigent 本身健康，先将 Web 的 SSO 开关关闭并重新部署，停止自动跳转。

若必须回到 `accounts`：

1. 停止新增 human 登录；
2. 备份当前数据库；
3. 使用 Omnigent 上游 identity migration 做显式反向映射 `carter@accounts.one-creator.local -> root`，先 dry-run 后 commit；
4. 恢复 `OC_OMNIGENT_AUTH_PROVIDER=accounts` 并重建 Omnigent Server；
5. 在 `oc-app` 环境中设置 `OC_OIDC_PROVIDER_ENABLED=0` 并重启 `oc-app`；
6. 验证 Founder、服务身份、Host/Runner 和历史 Session；记录切换期间新建的 Partner identity，逐条裁决，不批量猜测反向用户名。

不要直接恢复旧数据库覆盖切换后的新 Session 数据，除非已明确接受该时间点之后的数据丢失。
