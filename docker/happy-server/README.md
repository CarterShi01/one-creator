# `docker/happy-server/` —— Happy 自托管 relay(手机操控 CC 的中继)

落地 ADR [0018](../../docs/adr/0018-mobile-cc-feishu-notify-vs-interactive-remote-drive.md) 的"交互式远程驱动"那一侧:把 [Happy](https://happy.engineering)
的 relay 自托管在本机(新加坡 Ubuntu),手机经 Tailscale 连它来操控宿主上的 CC 交互会话。
**计费=订阅**(happy-cli 包的是已登录的交互式 `claude`,非 headless),不触发 6-15 计量池。

## 拓扑(谁在哪)
```
宿主 VM-0-13-ubuntu
├─ claude-user
│   ├─ claude (CC)              ← 已有,不动
│   └─ happy (happy-cli)        ← 已装;用 `happy` 代替 `claude` 起"可手机操控"的会话
│        └─ 连 HAPPY_SERVER_URL=http://127.0.0.1:3005(本机 relay)
│
└─ docker (docker-compose.happy.yml,自有 happy-net,不碰主栈)
    ├─ oc-happy-postgres   ├─ oc-happy-redis   ├─ oc-happy-minio(+init 建桶)
    └─ oc-happy-server     ← relay 本体,绑 127.0.0.1:3005
                              手机 ← Tailscale(`tailscale serve` 代理 3005,带 TLS)
```
**为什么 relay 单独一张网**:它只需被宿主 happy-cli 和手机够到,不和大脑通信 → 解耦、零风险、可独立 up/down/删。

## 一、起 relay(需 docker 权限)
claude-user 当前**不在 docker 组**(`/var/run/docker.sock` 660 root:docker)。二选一:
- 一次性授权(推荐):`sudo usermod -aG docker claude-user` → 重新登录 → 之后免 sudo。
- 或每条命令前加 `sudo`。

```bash
cd ~/workspace/one-creator-work2
# 1) 准备 env(.env.happy 已生成强密钥并 gitignore;参考 .env.happy.example)
# 2) 构建并启动(首次会 git clone+yarn build happy-server,几分钟)
docker compose -f docker-compose.happy.yml --env-file .env.happy up -d --build
# 3) 看日志确认迁移+启动
docker compose -f docker-compose.happy.yml --env-file .env.happy logs -f oc-happy-server
#    期望:prisma migrate deploy 成功 → "starting … on PORT=3005"
# 4) 健康探针
curl -fsS http://127.0.0.1:3005/ && echo OK   # 或看 server 暴露的健康路由
```
停止:`… down`(留卷);抹库重来:`… down -v`。

## 二、happy-cli(已装在 claude-user,无需 docker)
- 依赖 **Node ≥ 20**(已用 nvm 装 v20,`nvm alias default 20`)。新开 shell 若 `happy` 报 string-width 正则错=落回 node18,先 `nvm use 20`。
- 包名已从 `happy-coder` 更名 `happy`;已装,`which happy` → `~/.npm-global/bin/happy`。

```bash
nvm use 20
export HAPPY_SERVER_URL=http://127.0.0.1:3005   # 指向本机自托管 relay
happy auth login                                # 出二维码 → 手机 Happy App 扫码配对(E2E 密钥不过 server)
happy                                            # 代替 `claude` 起会话;之后手机即可接管
happy auth status                                # 查认证态
happy doctor                                     # 诊断
```
⚠️ **计费护栏**:确保该 shell 无 `ANTHROPIC_API_KEY`(否则 claude 优先走 API 计费)。

## 三、手机经 Tailscale 连(中国手机用 iPhone)
relay 只绑 127.0.0.1,用 Tailscale 出网更干净(不上公网):
```bash
tailscale serve --bg --https=443 http://127.0.0.1:3005   # 给 relay 一个 tailnet HTTPS 地址
```
- 手机:装官方 Happy(**iPhone**——安卓 FCM 推送墙内不可达)→ 加入同一 tailnet → App 设置里
  把 **Relay Server URL** 填成上面 `tailscale serve` 给出的 https 地址 → 扫 `happy auth login` 的码配对。
- 取附件需把 `.env.happy` 的 `S3_PUBLIC_URL` 改成手机够得到的 minio 地址(tailnet/域名);纯文本会话不依赖。

## 状态与未验证项(诚实清单)
- ✅ **已验证**:happy-cli 装好、node20 下正常运行、识别 `HAPPY_SERVER_URL`、`auth status` 可用。
- ✅ **已写好待 build**:relay 全套 compose + Dockerfile(修了官方 runner 不拷 prisma 的缺口,补自动迁移)。
- ⛔ **claude-user 无 docker 权限,以下未能我侧 build/起验证**,需授权后跑通:
  1. 镜像能否 build 成功(happy-server commit `922a62f` + tsx 启动)。
  2. **中国 iPhone → 新加坡 relay 经 Tailscale 的连通性**(全方案唯一硬不确定点,先打这关)。
  3. **自托管推送是否真响**(归档版 server 只见 push token 注册路由,投递逻辑或在主仓;不响则用脑侧 Hermes/飞书通知兜底)。
- ☐ **上线前 TODO**:把 postgres/redis/minio/mc 四个第三方镜像钉 `@sha256`(本仓不漂移约定)。
