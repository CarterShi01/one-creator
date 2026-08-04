---
doc: runbook
title: "隧道网关部署 runbook — 核心机 tag:brain + 北京机 tag:public-gw(ADR 0072)"
status: current
summary: "把跨域主路从 bus 邮筒切到 tailnet 隧道:核心机打 tag:brain 只开 :8932,北京机以容器内 userspace tailscaled 加入 tailnet 做网关。含 ACL 快照/回滚与一键掐断。"
design_ref: cross-domain-data-plane
last_reconciled: "2026-07-26"
---

# 隧道网关部署 runbook

> 跨域主路从「bus 异步邮筒」换成「tailnet 隧道直连」(ADR-0072)。
> **不引入任何新组件** —— 复用已在跑的 tailnet(brain-mcp 早绑 `${OC_TS_IP}:8930/:8932`、
> `tailscale serve` 已用于 :9445、自建 derper 在册)。
>
> ⚠️ **两侧操作物理分开**(CLAUDE.md 跨机文档铁律):Part A 只在核心机跑,
> Part B 只在北京机跑。**别混着贴。**

## 0. 部署前必读:先存一份现状,能回滚

隧道方案唯一破的是 ADR-0062 内核第四条(「无任何连进私域的连接」)。
**可逆性**:ACL 一行可掉断。但注意 2026-07-26 终态后回滚到邮筒模式需要 revert 代码(见末尾「回滚」)。

⚠️ **打 tag 前先存 ACL 快照** —— 你现在 tailnet 里 brain-mcp 是靠 IP 直连的
(`OC_TS_IP:8930`)。若 ACL 从默认全通改成显式白名单,**可能切断现有的手**。

```bash
# 在 Tailscale 后台 Access Controls 页,整段复制当前 ACL 存成文件备份
# 回滚 = 把这份贴回去
```

---

# Part A — 核心机(私域大脑机,Ubuntu)

> 只在核心机执行。这台是**唯一真相源**。

## A1. 拉取代码 + 起 brain-mcp + 生成装备

```bash
cd ~/one-creator && git pull

# ★ 公网网关连的是 `:8932` —— 那是 **brain-mcp-orchestrator**,不是 brain-mcp。
#   两者同代码同镜像、只换 persona 与端口:brain-mcp = :8930 打工面
#                                     brain-mcp-orchestrator = :8932 座舱面
#   只重启前者,新路由不会生效。
docker compose up -d brain-mcp brain-mcp-orchestrator
docker compose restart brain-mcp-orchestrator

# ★ 生成手的装备(oc join 拉的就是它)—— 不能省
python3 team/materialize/serve/build_bundle.py
ls -la team/.gen/bundles/     # 必须看到 cc.tar.gz / codex.tar.gz + 各自的 .manifest.json

# 自检(离线,不需要网络)
python3 brain-mcp/serve/cockpit_routes.py      # 快照构建器 + 9 个源
python3 brain-mcp/serve/admission_routes.py   # 准入清单端点
python3 brain-mcp/gate/audit.py               # 审计旁路
python3 brain-mcp/intent/control/declare_api.py   # 声明层写工具
```

> ⚠️ **代码拉了不等于路由生效。** 2026-07-27 实测:仓已到最新,但 `:8932/cockpit/health`
> 仍返回 `Not Found`、`/admission` 仍 404 —— 因为跑的是旧进程(已 Up 12 天)。
> 而 `:8932/bundle/cc` 却是 200(旧进程就有那条路由),**这种"一半好一半坏"最容易误判**。

> ⚠️ **`team/.gen/bundles/` 在 `.gitignore` 里 —— 产物不入库,`git pull` 拉不来。**
> 不生成的话 `/bundle/<hand>` 永远 404,接入页第 2 步 `oc join` 直接死在拉装备。
> 而 `install-team.sh` 里这一步是 `|| echo "⚠️ …(非致命)"` —— **失败只打一行警告**,
> 于是一切看起来正常,直到第一个人接入才炋。所以这里显式跑并 `ls` 确认。

> ⚠️ **`git pull` 报 `unable to unlink ... Permission denied` —— 先看 `team/.gen/` 的属主。**
>
> ```text
> error: unable to unlink old 'team/.gen/hands/codex/global-resources.json': Permission denied
> ```
>
> 原因:`hermes-webui` 容器**以 root 跑**(上游 init 需要 root,靠 `WANTED_UID/WANTED_GID`
> 内部降权),且 RW 挂着 `./team`。降权若没覆盖到某次写,产物就落成 `root:root`,
> 于是宿主用户既不能删也不能替换 —— **`git pull` 会半途失败,仓停在半拉取状态**。
>
> 这不是偶发:2026-07-27 部署时 `.gen/hands/*` 撞了一次;
> [`docs/TODO.md`](TODO.md) 里还记着更早的一次 `.gen/profiles/security`。**同一个病,两处。**
>
> 恢复(不需要宿主 sudo —— 借已在跑的 root 容器):
>
> ```bash
> docker compose exec -T -u root hermes-webui chown -R "$(id -u):$(id -g)" /one-creator/team/.gen
> git reset --mixed origin/master     # 收敛半拉取状态
> git restore team/.gen               # 丢掉属主变更引起的伪 diff
> git status --short --branch         # 确认干净且与 origin 平齐
> ```
>
> **不要 `sudo chown`** —— 核心机的 deploy 用户没有免密 sudo,而上面这条借的是
> 已经以 root 运行、且已挂载该路径的容器,不需要任何新权限。

## A2. 确认端点活着 —— 用**实际绑定地址**

```bash
TS=$(tailscale ip -4)
curl -s http://$TS:8932/cockpit/health          # → ok
curl -s http://$TS:8932/cockpit/snapshot | head -c 200
curl -s http://$TS:8932/admission              # → {"keys":[...]}
curl -s -o /dev/null -w '%{http_code}\n' http://$TS:8932/bundle/cc   # → 200(404 = build_bundle 没跑)
```

> compose 里绑的是 `"${OC_TS_IP}:8932:8932"` —— **只监听 tailnet 地址,不监听 127.0.0.1**。
> 用 `127.0.0.1:8932` 探活会连不上,而那看起来像"服务没起"。

## A3. 打 tailnet tag

```bash
sudo tailscale up --advertise-tags=tag:brain
tailscale status | head -3        # 确认在线,记下 100.x 地址
```

## A4. ACL(在 Tailscale 后台改,不是在机器上)

在 `tagOwners` 里登记两个 tag,并加**这一条**规则:

```jsonc
{
  "tagOwners": {
    "tag:brain":      ["autogroup:admin"],
    "tag:public-gw":  ["autogroup:admin"]
    // ⚠️ 别让 tag:public-gw 出现在 tag:brain 的 owner 列表里 ——
    //    那样网关就能给自己贴大脑的 tag,下面这条 ACL 形同虚设
  },
  "acls": [
    // ...你原有的规则原样保留...

    // ADR 0072:公网网关 → 只能碰 brain-mcp 的座舱面这一个端口,其余一律不通
    { "action": "accept", "src": ["tag:public-gw"], "dst": ["tag:brain:8932"] }
  ]
}
```

### 同样重要的是"不要开什么"

这是**公网到私域的唯一通道**,按高危边界对待。出事从来不是因为少开,是因为顺手多开一点:

| ❌ 不要 | 后果 |
|---|---|
| `dst: ["tag:brain:*"]` | 一个 `*` 把 webui / silverbullet / kanban 全带出去 |
| `dst` 里加 `tag:brain:8930` | `:8930` 是打工面。网关只需要座舱面,多开一个口就多一片攻击面 |
| `src: ["autogroup:member"]` 或 `["*"]` | tailnet 里**任何**设备都能打大脑,`tag:public-gw` 的收窄失效 |
| 给网关 subnet router | 整个内网段暴露进 tailnet |
| 给网关 exit node | 别人的流量从你的公网机出去,责任与审计全糊 |

**authkey 的权限范围同样要限死**:生成时只勾 `tag:public-gw`、建议 Ephemeral。
容器里 `--advertise-tags` 只是**声明**,不是约束 —— key 能 advertise 任意 tag 的话,
改一行环境变量就能换身份。

> **2026-07-27 创始人裁决**:北京侧 tailscale 走 **Docker sidecar**,不装宿主版。
> 爆炸半径更小:装宿主意味着宿主上任何进程都能用这条隧道;
> 装 sidecar 则只有共享其网络命名空间的 gateway/panel 能用。
>
> ⚠️ **部署形态 ≠ 权限**:换成宿主安装也不构成放宽 ACL 的理由,上面那条在任何形态下都一样窄。

> **只开 `:8932` 一个端口**。网关进了 tailnet 也看不到 webui / silverbullet / 别的机器。

## A5. 审计落点

```bash
tail -f ~/one-creator/hermes-home/audit/cross-domain.jsonl
# 每行 = {ts, face:"public", hand:"<手名>", client:"<网关IP>", method, path}
# 本地调用默认不记(量大且无跨域风险);OC_AUDIT_ALL=1 可全记
```

## A6. 一键掐断(损失封顶按钮)

```bash
# 方式一:改 ACL 删掉那条 accept —— 立即生效,最干净
# 方式二:整机盾
sudo tailscale set --shields-up
```

---

# Part B — 北京机(公网网关机)

> 只在北京机执行。这台**不持有任何私域数据副本**。

## B1. 拉取代码 + 装依赖

```bash
# 正式日常发布入口:在核心机执行
cd ~/workspace/one-creator && bash tools/release-cockpit.sh

# 北京机工作目录只接收核心机同步来的 `one-creator/cockpit/`
# 日常不再 `git pull` 独立 oc-cockpit 仓。若北京机保留本地
# `docker-compose.override.yml`,正式发布会按它解析后的有效拓扑启动。
```

## B2. 加入 tailnet —— **以容器内 userspace 模式跑**

这是把"机器级"压到"进程级"的关键(ADR 0072 §三 2):
`tailscaled` 只在 `gateway` 容器的网络命名空间里,**宿主被入侵 ≠ 拿到 tailnet 访问**。

```bash
# 在核心机的 Tailscale 后台生成一个带 tag 的 auth key(可复用/一次性都行)
#   Tags: tag:public-gw     Ephemeral: 建议开
export TS_AUTHKEY='<粘贴 auth key>'

# gateway 容器内(docker-compose 片段见 B5)
tailscaled --tun=userspace-networking --socks5-server=localhost:1055 &
tailscale up --authkey="$TS_AUTHKEY" --hostname=oc-public-gw
tailscale status | head -3
```

## B3. 配置(全经环境变量)

```bash
# .env(北京机)
OC_BRAIN_URL=http://100.x.x.x:8932        # ← 核心机 A3 记下的 tailnet IP
OC_GATEWAY_PORT=8790
OC_ACCESS_TOKENS=<私域 admission.py generate 产出的明文,逗号分隔;应急用,日常可留一个占位>
OC_HAND_MAP=<tok1>:cc-mac,<tok2>:codex-win
OC_PANEL_PORT=8787
# 没有 OC_BUS_DIR / OC_FALLBACK_BUS —— bus 已完全退出公网侧(2026-07-26 终态)
```

> ★ **`OC_BRAIN_URL` 是本地与生产的唯一差别** —— 本地 mock 时它是
> `http://127.0.0.1:8932`,生产是 tailnet IP。隧道对代码完全透明。

## B4. 起服务 + 验通

```bash
docker compose up -d          # gateway + panel + web

curl -s http://127.0.0.1:8790/health                       # → ok(免准入)
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8790/mcp -X POST   # → 401(无 token)
curl -s -H "Authorization: Bearer $TOK" http://127.0.0.1:8790/cockpit/snapshot | head -c 200
curl -s http://127.0.0.1:8787/api/cockpit | head -c 200     # 面板穿隧道取数
```

**验成功的标志**:核心机 A5 的审计里出现 `face:"public"` + 对应 `hand` 的记录。

## B5. compose 片段(gateway 容器内跑 tailscaled)

```yaml
  gateway:
    build: ./gateway
    env_file: .env
    ports: ["8790:8790"]
    cap_add: [NET_ADMIN]          # userspace 模式其实不需要 TUN,保留以便切模式
    volumes:
      - ./gateway-state:/var/lib/tailscale
    # 入口脚本:先起 tailscaled(userspace)+ tailscale up,再起 node server
```

---

## 排障

| 症状 | 多半是 |
|---|---|
| 网关 `/health` 200,但 `/cockpit/*` 全 503 | ACL 没放行,或 `OC_BRAIN_URL` 的 IP 不对。核心机 `tailscale status` 看网关在不在线 |
| 全部 401 | 大脑 `GET /admission` 取不到(看网关日志),或 token 已被 `admission.py revoke` |
| 面板直接 503 而不是显旧数据 | **故意的**。公网不再存快照副本,宁可报错也不默默展示陈数据 |
| 审计里 `hand` 全是 `hand-<hash8>` | `OC_HAND_MAP` 没配。不影响功能,只是审计里看不到人话名字 |
| 手能连但工具只有 12 个 | 连到了 `:8930` 打工面。ACL 与 `OC_BRAIN_URL` 都要指 `:8932` |

## 回滚

```bash
# 1. 删 ACL 里那条 accept(或 shields-up)—— 隧道立即断
# 2. 北京机停服务 —— 面板没了隧道就没数据,这是设计而非故障
# 3. 回邮筒模式已**不再是一个可执行的回滚路径**(见下方说明)
```

> **2026-07-26 终态:bus 已完全退出主路与兜底。**
>
> 本文原先写的「可逆性:高 = 回滚只改配置不改代码」已不再成立,改正如上。
> 变化的原因:留着 bus 兜底意味着面板会在隐蔽故障下默默展示陈数据 ——
> 对一台用来做决策的面板而言,那比报错危险。
>
> **2026-07-28 补充**:`dumper/cron.sh` 与 `dump_bundle.py` 已**删除**。
> 原先保留它们是为了"回滚",但同一段已经写明回滚需要 revert 代码、
> **不再是改一个开关** —— 既然如此,留着源文件就不构成回滚能力,
> 只会让人误以为 bus 还活着。git 历史里有,够了。
> (`dump.py` / `apply.py` 仍在 —— 前者的 CLI 自检、后者的 applier 都还有活消费方。)
>
> 准入清单现在走 `GET <brain>/admission`(`brain-mcp/serve/admission_routes.py`)。
> → 它**不在网关 ALLOW 白名单里**:是网关自用,手拿不到清单。
> → `admission.py revoke` 后最坏 60 秒即失效(旧 cron 链路要 10 分钟)。

> **team-service 已于 2026-07-26 删除**。它曾被当作回滚退路写进本文,那是写错了:
> 它从未被任何部署配置引用过,bus `bundles` 分支上也始终只有 `admission.json`、
> 没有过 bundle 本体 —— 它保住的不是退路,是一条从未通过的路。
> 真回滚时 bundle 分发照样走大脑自己的 `/bundle/*`、`/oc` 三条路由。
