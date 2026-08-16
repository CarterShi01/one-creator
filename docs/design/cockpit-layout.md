---
doc: design
title: "cockpit/ 顶层目录设计 — 五件套 · 两个不互相 import 的服务 · 单向子树投影"
status: current
summary: "cockpit/ 的模块骨架:contract/shared 是公共契约(含由 brain 生成的三份闭集:面/看板动作/审批 mutation),panel 与 gateway 是两个独立进程按受众分(创始人浏览器 vs 任意机器上的手),web 是 oneshot 构建产物交 nginx 发;人只写 one-creator,机器把 cockpit/ 子树单向投影到公网仓,公网机 ff-only pull"
canon: cockpit-layout
last_reconciled: "2026-08-08"
---

# cockpit/ 顶层目录设计

> **本章讲 `cockpit/` 由哪几件东西组成、进程怎么切、代码怎么出仓。**
> 频道 IA 与产品语义 → [`docs/briefs/opc-cockpit-draft-design.md`](../briefs/opc-cockpit-draft-design.md)。
> 行动面三层模型 → [`docs/briefs/action-plane-draft-design.md`](../briefs/action-plane-draft-design.md)。中继事件词汇 → [`agent-relay.md`](agent-relay.md)。
> 怎么发版 → `cockpit/DEPLOY.md`。

## 1. 它是什么

`cockpit/` 是**唯一跨信任域的模块**:一半跑在私域(开发与构建),一半跑在公网机上。
整个目录设计围绕一个问题展开 —— **公网那一半被攻陷时,它最多能拿到什么、最多能写什么。**

## 2. 五件套

| 目录 | 是什么 | 跑在哪 |
|---|---|---|
| `contract/` | TypeScript 类型契约,三方共用(panel 出、web 吃、brain 对齐) | 编译期 |
| `shared/` | `admission.ts`:准入 token 校验,panel 与 gateway **共用同一把锁** | 编译期 |
| `panel/` | **面板服务**(`:8787`)—— 服务创始人的浏览器 | 公网机 |
| `gateway/` | **公网手面网关**(`:8790`)—— 服务任意机器上的手 | 公网机 |
| `web/` | React 前端;**oneshot 构建容器**,产物交 nginx 发 | 构建期 → 静态文件 |

**panel 与 gateway 是两个独立进程,彼此不 import。** 分法不是前后端,是**受众**:
panel 的对面是一个登录了的人,gateway 的对面是一台机器上的手。两者只共享 `shared/admission.ts` ——
**锁一旦分叉,消毒边界就糊了**,所以它是唯一允许的共享面。

两个服务各挂各自的 tailscale sidecar,环境变量按服务**显式白名单**分流,不用 `env_file`:

- 网关拿不到 authkey 与登录口令 —— 它一个都不需要;
- 能关掉全部准入或关掉登录的那两个开关**不进公网容器的环境**,避免它们从配置文件悄悄溜进去。

## 3. 数据只有一条路

`panel/src/tunnel.ts` 是面板数据的**唯一**路径:要什么就穿隧道向私域现取,**公网不持有任何私域数据副本**。
攻陷公网机只能拿到当时正穿过去的那些,而不是一份完整的持久快照。

**隧道断掉时报错,不回落到上一份快照。** 兜底看上去是善意("至少还能看到上次的"),
但它让面板在隐蔽故障下**默默展示陈数据** —— 你看到一个看起来正常的面板,却不知道它已经不是现实。
**对一台用来做决策的面板而言,陈数据比报错危险。**

短 TTL 的快照缓存**按 principal 分键**。不分键的缓存会让 A 先请求、B 在 TTL 内拿到 A 的那一份 ——
权限判断没错,是缓存把判对的结果发给了错的人。**凡按 principal 判出来的结果,缓存键必须含 principal。**

`gateway/src/proxy.ts` 的硬约束是**零业务逻辑**:不解析 payload、不做投影、不落盘、不缓存正文。
它只做三件事 —— 剥逐跳头、剥客户端凭据、注入身份:

| 注入 | 含义 |
|---|---|
| `X-OC-Face: public` | 标记这条来自公网面,私域审计据此区分(本地调用不记) |
| `X-OC-Hand: <name>` | 透传**手的身份**而非以网关身份调用,私域按既有 persona 决策 |

`authorization` / `cookie` / `x-oc-*` 一律**剔掉后重新注入** —— 这几个头是**网关的断言**,
不允许请求方伪造。

## 4. 两个不同的上游

| 进程 | 连谁 |
|---|---|
| `panel` | `brain-mcp-cockpit-bot`(`:8933`,`PANEL_SURFACE` = 56 个工具) |
| `gateway` | 私域 brain-mcp 手面(反向代理透传) |

**panel 的爆炸半径就是 `:8933` 那个面,不多一个工具。**

问答与执行只有一条路 —— `/api/agent/*`,链路三跳:

```
浏览器 ←SSE← panel ←MCP← brain-mcp(:8933) ←HTTP /v1← Hermes Gateway(:8643)
```

中间那跳不能省:Gateway 不发布端口,只在内网可达,公网机上的 panel **物理够不到**。
Gateway 侧是**一次性消费 SSE queue**，Brain 为每个 run 保持唯一上游连接并写入有界 journal；
cursor 轮询只发生在 panel → Brain journal 这一跳，**轮询→浏览器 SSE 的转换落在 panel**。
MCP 是请求/响应语义，把它硬做成长连接会得到一个"看起来像流、实际会超时"的东西。

**座舱侧不跑模型,没有本地编排器。** `panel/src/agent.ts` 只做四件事:闭集校验并拒绝未知键、
形状校验、纵深收窄、把「中继失败」与「run 失败」分开报。它**刻意不做内容过滤** ——
payload 里是 agent 的真实输出,在这里裁等于替用户决定他能看多少;浏览器侧当不可信数据渲染。

## 5. 契约:闭集由 brain 生成

`contract/` 里多数是手写类型,**三份**是生成物:

| 文件 | 钉住什么 | 真相源 |
|---|---|---|
| `brain-surface.gen.ts` | panel 的爆炸半径 | brain 的 `PANEL_SURFACE`(56 个工具) |
| `board-actions.gen.ts` | 看板放行动作的成员 | `persona.py::BOARD_WRITES`(7 件) |
| **`mutation-approvals.gen.ts`** ★ | 需要 durable approval 三元组的 mutation tool 闭集 | Brain SurfaceRegistry mutation approval metadata |

生成器是 `tools/gen-cockpit-artifacts.py`,构建期 `--check` 比对,漂了就红。

★ 第三份是 ADR 0099 加的(commit `e80b63bb`)。注意它**只搬闭集,不搬判断**:
Panel 拿到这份名单后只负责把 `approval_prepare` 返回的三元组**透传**给这些工具;
**是否允许调用仍由 Brain 的 persona/surface 与 `kernel/mutation_contract.py` 决定**。
这条与 §5 那句"cockpit 只能收窄不能放宽"是同一条纪律的第三个实例 ——
名单在两边一致,授权只在一边判。

**边界同样是设计的一部分:生成闭集的「成员」,不生成描述符全量。**

- `inputSchema` 里的长度与枚举限制是 panel 侧**比 brain 更严**的纵深收窄,生成会把它抹平;
- `ui.*` 那几个工具压根不在 brain —— **brain 不该知道页面叫什么名字**;
- 授权与呈现语义属于 cockpit 的判断。

**生成的是两边共有的那部分。** 同一份真相被人手抄第二遍就会漂,而放进同一个仓库只做到"放在一起",
**不等于"必须一致"** —— 生成器才是那根钉子。

`panel/resources/semantic/` 是语义卡的**运输副本**,Panel 启动时重验哈希;运行时不回核心机拉静态语义。

`contract/scoping.ts` 用同样的手法钉住另一件事:**快照每个字段归谁**。规则表以
`Record<keyof CockpitSnapshot, …>` 声明,**加字段而不定规则就编译不过** ——
逼加字段的人当场回答"这东西算谁的"。详见 [`tenancy.md`](2-interfaces/boundaries.md)。

## 6. 出仓:人写一处,机器单向投影

```
one-creator/cockpit/  ──subtree split──▶  公网 oc-cockpit 仓  ──pull --ff-only──▶  公网机
      (人只写这里)          publish-cockpit.sh                    固定的 root-owned 脚本
```

**分仓的承重理由不是仓库的公开/私有标记,是投递介质**:公网机上要跑 `git pull`,
而把 one-creator 整个 clone 过去,等于把 `goal/ project/ team/ infra/` 与全部决策档
一起放进一台公网机的磁盘。

两条性质撑着这个方案:

1. **split 复现原 SHA** —— 输出是原历史的 fast-forward,**不需要强推**,公网机那个固定脚本一个字节不用改。
   这条性质一旦不成立,是停下来查的信号,而不是加 `--force` 绕过去的理由。
2. **泄漏防护是构造式白名单** —— split 的产出树**在构造上**只可能含 `cockpit/` 下的内容。
   脚本里的模式扫描是纵深而非主防线:黑名单漏一条就 fail-open(内容照发),
   白名单漏一条只是 fail-closed(发不出去)。

`web/` 不常驻:它是 oneshot 构建,产物落宿主目录,再由 `deploy-web.sh` 复制到 nginx 的静态根。
中间这一步不是多余的封装 —— nginx worker 穿不过部署用户的家目录,而放宽那个目录的权限
等于为了发前端把整个 home 暴露出去。把复制固化成一条命令,是因为手工复制是个**静默失败点**:
忘了复制,nginx 继续发旧文件,页面看起来完全正常。

## 7. 关键不变量

1. **panel 与 gateway 不互相 import**;唯一共享是准入锁。
2. **gateway 零业务逻辑** —— 不解析、不投影、不落盘、不缓存正文。
3. **公网不持久化私域数据**;隧道断就报错,不展示陈数据。
4. **座舱侧不跑模型**,问答只有中继一条路。
5. **能关掉准入或登录的开关不进公网容器环境。**
6. **闭集成员由 brain 生成**,cockpit 只能收窄,不能放宽。
7. **出仓单向** —— 公网仓是投影,不是第二个写入点。

## 8. 相邻章节

| 想知道 | 去哪 |
|---|---|
| 频道 IA:收件箱 / 运行 / 记录 / 地图 | [`docs/briefs/opc-cockpit-draft-design.md`](../briefs/opc-cockpit-draft-design.md) |
| L0 工具 / L1 行动 / L2 会话三层模型 | [`docs/briefs/action-plane-draft-design.md`](../briefs/action-plane-draft-design.md) |
| 中继事件词汇、断线续传、审批卡 | [`agent-relay.md`](agent-relay.md) |
| bot 分流规则与写权限边界 | [`cockpit-bot.md`](cockpit-bot.md) |
| 上游那三个面各是什么 | [`brain-mcp-architecture.md`](2-interfaces/interfaces.md) · [`control-plane.md`](2-interfaces/interfaces.md) |
| 语义卡怎么编译、运输副本怎么验 | [`semantic-handbook.md`](semantic-handbook.md) |

---
*维护:这一面有新取舍就**就地更新本章 + 刷新 `last_reconciled`**;别新开第二处讲同一面。*
