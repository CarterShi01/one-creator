# `infra/build/happy-server/` —— Happy 自托管 relay(standalone 单容器)

让【中国手机】经 Tailscale 私域操控【新加坡 Ubuntu 上的 Claude Code】。relay 是 E2E 加密的哑中继:
所有消息在你设备上加密后才到 relay,relay(以及官方云)都解不开。落地 ADR
[0018](../../docs/adr/0018-mobile-cc-feishu-notify-vs-interactive-remote-drive.md) 的"交互式远程驱动"侧。
**计费=订阅**(happy-cli 包的是已登录的交互式 `claude`,非 headless),不触发 6-15 计量池。

## 架构(2026-06 换成 standalone)

```
手机 Happy app ──Tailscale(直连优先 / 自建 DERP 兜底)──> 新加坡 Ubuntu
                                                          ├─ tailscale serve :443 → 127.0.0.1:3005
                                                          └─ oc-happy-server(standalone:PGlite 内嵌 + 本地文件 + 内存事件总线)
宿主 happy-cli ──HAPPY_SERVER_URL=http://127.0.0.1:3005──┘   绑 127.0.0.1:3005 + tailnet 100.80.85.62:3005
```

**单容器、无外部依赖**——不再需要 postgres / redis / minio(旧多容器栈备份在仓库根
`infra/compose/docker-compose.happy.yml.multistack-bak`,git 历史亦留旧版)。relay 自有 `happy-net`,不碰主栈。

## 为什么换:旧版只有 /v1,手机 /v3 全 404

旧镜像从 `slopus/happy-server` build(该 repo 已于 2026-02 archived,开发并入 monorepo
`slopus/happy`)。archived 版**没有 `/v3` API**,而现在的手机 app(1.7)/ cli(1.1.8)发消息走
`POST /v3/sessions/<id>/messages` → 旧 server 一律 **404**,表现为"手机发消息没反应"。
新版从 monorepo 的 **standalone server** build,自带 `/v3`,问题消失。

## 构建

```bash
infra/build/happy-server/build-standalone.sh        # 钉死 monorepo commit,可复现
# 产出镜像:one-creator/happy-server:v3
```

脚本做三件事:① clone `slopus/happy` 到钉死 commit;② 把 monorepo Dockerfile 里 `pnpm --filter
happy-server build` 这步设为 no-op(运行时用 `tsx standalone.ts` 直跑源码,不需 build 产物,且该
build 步的 typecheck 会因 spec 引用未拷入的 happy-app 而挂);③ `docker build` 出 `:v3`。

## 起停

```bash
ENV=/home/claude-user/workspace/one-creator-work2/.env.happy   # 内含 HANDY_MASTER_SECRET
docker compose -f infra/compose/docker-compose.happy.yml --env-file "$ENV" up -d
docker compose -f infra/compose/docker-compose.happy.yml --env-file "$ENV" logs -f oc-happy-server
docker compose -f infra/compose/docker-compose.happy.yml --env-file "$ENV" down
```

> ⚠️ 起停时会有 "orphan containers" 警告(主栈容器与本 compose 同 project 名),**无害**;
> 绝不要加 `--remove-orphans`(会误删在跑的主栈)。

## 环境变量(standalone)

| 变量 | 必需 | 说明 |
|------|------|------|
| `HANDY_MASTER_SECRET` | 是 | auth/加密主密钥(从 `.env.happy` 注入) |
| `PUBLIC_URL` | 否 | 发给客户端的文件 URL 基址;设为手机够得到的 `https://vm-0-13-ubuntu.tailc5ed2d.ts.net`(经 tailscale serve) |
| `PORT` / `DATA_DIR` / `PGLITE_DIR` | 否 | 默认 3005 / /data / /data/pglite |

数据持久化在 docker 卷 `happy-data`(PGlite 在 `/data/pglite`,文件上传在 `/data/files`)。

## 配对(换库后需重扫一次)

PGlite 是新空库,旧 server 上建的 session 不在新库 → 重新配对:

```bash
hcc auth login --force     # 在【真终端】跑(Ink TUI 出二维码);--force 清旧凭证重新出码
# 手机 Happy app 扫码 → 终端显示 ✓ Authentication successful
hcc                        # 在要干活的目录起会话 → 手机下拉刷新会话列表 → 点新 session 发消息
```

`~/.happy/access.key` 是账号身份(主密钥只在手机上),换 server 不受影响;首次连新库会自动
重建账号(零注册模型:keypair 即账号)。`hcc` = 任意目录可用的便捷脚本(`~/.npm-global/bin/hcc`,
内含 node20 + `HAPPY_SERVER_URL`)。

## 维护

- 升级:改 `build-standalone.sh` 的 `PIN` 重跑脚本 → `up -d`(compose 会用新 `:v3`)。
- DERP 中继(墙内兜底)见 `infra/build/derper/`;tailscale serve 由宿主侧维护(claude-user 跑不了,需宿主 root)。
- ⚠️ 计费护栏:起 `happy`/`hcc` 的 shell 不能有 `ANTHROPIC_API_KEY`(否则 claude 优先走 API 计费)。
