---
id: "0072"
title: "跨域主路换成 tailnet 隧道:读写都直连私域 brain-mcp · bus 退出主路 · team-service 退役 · dumper 换入口续用"
status: accepted
date: 2026-07-26
deciders: [founder, architect]
tags: [cross-domain, tunnel, tailnet, mcp, gateway, bus, dumper, simplification, security-tradeoff]
decision: "把公网↔私域的**主路**从『bus 异步邮筒』换成『tailnet 隧道直连』:①【通道】公网网关机(北京)加入既有 tailnet,ACL 锁死到只能访问 `tag:brain` 的 brain-mcp 端口;`tailscaled` 以 userspace-networking 跑在网关容器内 → **进程级隔离**(宿主被入侵 ≠ 拿到 tailnet)。**不引入 Cloudflare Tunnel** —— windows-vps-build-runbook 已评估并弃用(DNS 在 DNSPod 非 CF;第三方终止 TLS 对命脉机不利),同一威胁模型不给两套答案。②【读写都走隧道】不只写,**读也走** —— 公网不再持有任何私域数据副本,系统少一整层同步。③【工具面全开】网关接 `:8932` 座舱面,24 个工具**全部开放**(创始人裁定,以后再收窄),身份由 `mcp-gw` 透传给私域,私域按既有 `gate/persona.py` 决策,审计可追到具体的手。④【team-service 退役】brain-mcp 自带 `serve/bundle_routes.py` 的 `/bundle/<hand>` 分发,隧道通了它就是白送的;公网不再需要独立的 bundle 服务。⑤【dumper 换入口续用,不删】`dump.py`(推 bus)与 `apply.py`(回放意图)退出主路;但 `snapshot.py::build()` + 9 个 adapter + `whitelist.py` **被 brain-mcp 新增的读工具直接调用** —— 面板数据源一个不少,投影逻辑零重写,白名单消毒零成本保留。bus 三分支与 dumper 代码全部**保留为离线兜底**,不删除。"
why: "第一性:公网工作面的价值在于**让创始人与任意机器上的手真正干活**。ADR-0062/0063 选 bus 邮筒,前提是『私域零入站 ⇒ 只能异步』——**这个前提是错的**:零入站约束的是 listen,不是连接方向。私域主动出站建立的通道上完全可以反向接受请求,防火墙上依然没有任何 listen。于是被 bus 强加的那一整层复杂度(快照推送 · 意图队列 · 回放 · 冲突 · 延迟 · 两份数据的一致性)**根本不必存在**——真相只有一份、在私域,没有两份数据何来同步。真正的分歧点只有一个:是否允许一条从公网连进私域的通道(0062 内核第四条)。创始人在裁定功能对等(ADR 0071)之后已经实质付过这个代价:公网既然能改 team/project/memory,公网被攻陷就等于私域数据被改,隧道只是把攻击从『延迟到下次 apply』变成『即时』,**没有放大攻击面**。而收益是整个系统少一层:公网零业务逻辑、零数据副本、零契约漂移(工具面同名同签名是因为**根本就是同一个进程在执行**,不再需要 CI 守两个面)。选 Tailscale 而非 Cloudflare 是因为**它已经在跑**(brain-mcp 早绑在 `${OC_TS_IP}:8930/:8932`,`tailscale serve` 已用于 :9445,自建 derper 在册)——glue-only 总纲下,零新组件优于引入第三方。读也走隧道则是顺势的简化:公网机**不落盘私域正文**,攻陷后只能拿到当时穿过去的那些且每次都在私域留审计,比在公网存一份完整副本**更安全**;代价是私域不可达时公网完全不可用,创始人接受。"
design_refs: ["cross-domain-data-plane"]
supersedes: null
superseded_by: null
depends_on: ["0003", "0062", "0071"]
related_to: ["0063", "0064", "0066", "0070", "0055", "0069"]
---

# 0072. 跨域主路换成 tailnet 隧道(读写直连 · bus 退出主路 · dumper 换入口续用)

> **一句话(Y-statement)**:在"ADR 0071 裁定功能对等、而 bus 邮筒让公网写入永远滞后且逼出
> 一整层同步复杂度"的 context 下,面对"公网调不到私域 ⇒ 数据源从哪来、写怎么入"的题,
> 我们决定**把主路换成私域出站建立的 tailnet 隧道、读写都直连 brain-mcp**,放弃"用异步邮筒
> 模拟双向"与"在公网维护第二份数据",以达成**公网零业务逻辑 · 零数据副本 · 零契约漂移 ·
> 写入即时强一致**,接受**私域不可达时公网完全不可用**与**0062 内核第四条被破**,
> 且 **glue-only**(复用已在跑的 tailnet 与 brain-mcp,不引入 Cloudflare / 不写第二个 MCP)。

## 一、被推翻的那个前提

> 「私域零入站 ⇒ 跨域只能异步」

**错。零入站约束的是 `listen`,不是连接方向。** 私域主动出站建立的长连接上完全可以反向
接受请求 —— 防火墙上依然没有任何监听端口。

对照 ADR-0062 安全内核:

| 条款 | 隧道是否违反 |
|---|---|
| 私域零入站端口 | ❌ 不违反(无 listen) |
| `push`/`pull` 都由私域发起 | ❌ 不违反(连接由私域发起) |
| 公网不持私域凭据 | ❌ 不违反 |
| **无任何连进私域的连接** | ⚠️ **破这一条 —— 这是本 ADR 唯一的让步** |

而这个让步在 ADR 0071 之后**已经实质付过**:公网既然能改 team/project/memory,公网被攻陷
就等于私域数据被改。隧道只是把攻击从"延迟到下次 apply"变成"即时",**没有放大攻击面**。

## 二、架构

```
任意机器上的手 ──公网端点 + 应用层准入──▶ 公网网关机(北京,一台)
  Mac / Windows / 任何地方                  ┌──────────────────────┐
  ❌ 不进 tailnet                           │ web/    人面 UI       │
  发一个 token 即可,零网络配置               │ api/    人面投影      │
                                          │ mcp-gw  手面 MCP 转发  │
                                          │   └ tailscaled        │
                                          │     (userspace,容器内) │
                                          └──────────┬───────────┘
                                                     │ tailnet
                                                     │ ACL: tag:public-gw → tag:brain:8932
                                                     ▼
                                          私域大脑机 brain-mcp :8932
                                            gate/persona.py 分面门
                                            ★唯一真相源
```

**公网零业务逻辑**:`mcp-gw` 是纯转发,`api/` 只做 read-model 投影。没有第二份实现、
第二份数据、第二套契约 —— 工具面同名同签名是因为**根本就是同一个进程在执行**。

## 三、决策细节

### 1. 通道:用已在跑的 tailnet,不引入 Cloudflare
[`docs/windows-vps-build-runbook.md`](../windows-vps-build-runbook.md) 已评估并弃用 Cloudflare
(DNS 在 DNSPod 非 CF 走不通;公网面 / 第三方终止 TLS 对命脉机不利)。同一威胁模型不给两套答案。
现状已有:brain-mcp 绑 `${OC_TS_IP}:8930/:8932`、`tailscale serve` 已用于 :9445、自建 `derper` 在册。

### 2. 两层收窄,把"机器级"压到"进程级"
```jsonc
// 第一层 · ACL:只有网关机,只能碰一个端口
{ "action": "accept", "src": ["tag:public-gw"], "dst": ["tag:brain:8932"] }
```
```
// 第二层 · tailscaled userspace-networking 跑在 mcp-gw 容器内
公网网关机
├── mcp-gw 容器   ← tailnet 接口只在这个网络命名空间里
└── 宿主/其他进程  ← 完全看不到 tailnet(宿主被入侵 ≠ 拿到 tailnet 访问)
```

### 3. 工具面全开(创始人裁定)
网关接 **`:8932` 座舱面,24 个工具全部开放**。`mcp-gw` **透传手的身份**(而非以网关身份调用),
私域按既有 [`brain-mcp/gate/persona.py`](../../brain-mcp/gate/persona.py) 的
`HAND_SURFACE` / `COCKPIT_SURFACE` 决策 —— 功能对等不打折,且审计能追到具体哪只手。

> 收窄留后续:若日后要退回"网关只接 `:8930` 打工面(12 工具)",改一行 ACL 即可,无需改代码。

### 4. 读也走隧道 —— 公网不持任何私域数据副本
这不只是简化,**安全上是净收益**:公网机**不落盘私域正文**,攻陷后只能拿到当时穿过去的那些,
且每一次都在私域侧留审计;而 bus 方案会在公网机磁盘上留一份完整的、持久的副本
(exposure=public 项目的 memory 正文 + bundle 全文)。

### 5. `team-service` 退役
brain-mcp 自带 [`serve/bundle_routes.py`](../../brain-mcp/serve/bundle_routes.py) 的
`/bundle/<hand>` 分发(ADR 0055)。隧道通了它就是白送的 —— 公网不再需要一个独立的 bundle 服务。
它此前的存在理由完全是"公网够不到私域",该理由已消失。

### 6. `dumper` 换入口续用,**不删**
快照有 9 个数据源(`focus` / `health` / `infra` / `kanban` / `memory` / `notebook` /
`projects` / `team` / `usage`),而 brain-mcp 的 MCP 工具只覆盖其中 4 个。若只用现有工具,
面板会缺一半数据。

**解法**:brain-mcp 新增一个读工具,内部直接调 `dumper/snapshot.py::build()`。

| dumper 模块 | 归宿 |
|---|---|
| `snapshot.py` · `adapters/*` · `whitelist.py` | ✅ **继续被用**,只是入口从"cron 推 bus"换成"按请求返回" |
| `dump.py`(推 bus)· `apply.py`(回放意图)· `dump_bundle.py` | ⛔ 退出主路与兜底(见 §7),代码保留 |

好处:面板数据源一个不少 · 投影逻辑零重写 · **白名单消毒零成本保留**(多一层纵深防御)。

### 7. 终态(2026-07-26 补决):bus 完全退出,准入清单也走隧道

本 ADR 初版把 bus 降为"离线兜底",并把准入清单(`bundles/admission.json`)留在 bus 上。
创始人在部署前追问"必须一个独立仓库干这事么",结论是**不必**,遗留两处都改掉:

**一、准入清单改走 `GET <brain>/admission`**([`admission_routes.py`](../../brain-mcp/serve/admission_routes.py))。

旧链路是隧道之前那个设计的残留:为了传一个 **sha256 列表**,挂着一个独立 GitHub 仓
+ 一把 deploy key + 一个 10 分钟 cron。而网关的身份**在网络层已经被 ACL 认证过了**,
再叠一层 git 凭证是重复的信任机制。

顺带修掉一个真实缺陷:原链路下 `admission.py revoke` 撤销一个 token,
**最坏要等 10 分钟 cron + 60 秒缓存**才真正失效。撤销令牌等 10 分钟是不合理的。
现在最坏 60 秒,源头一改即生效。

> `/admission` **不在网关 ALLOW 白名单里** —— 它是网关自己要的东西,不是给手的。
> 清单里只有 hash、没有明文,即使泄漏也不能直接用;但没有理由让它可达。

**二、面板的 bus 兜底也删了**(`panel/src/bus.ts` 删除,`OC_FALLBACK_BUS` / `OC_BUS_DIR` 移除)。

兜底看上去是善意 —— "隧道断时仍能看到上一次快照,那恰恰是最需要看的时候"(初版 §四代价 1)。
但它让面板在**隐蔽故障下默默展示陈数据**:你看到一个看上去正常的面板,却不知道它已经不是现实。
对一台**用来做决策**的面板而言,陈数据比报错危险。宁可 503。

也因此，与初版 §4 “公网不持任何私域数据副本”现在才是**字面属实**的 —— 初版留的兜底快照本身就是一份副本。

**代价**:可逆性从"改一个开关"降为"revert 一个提交"。接受 —— 那条邮筒路径**从未在生产上跑过**,
为一条未经验证的退路典当常驻复杂度,不划算。`dumper/` 代码一行未删,`cron.sh` 挂退役横幅并拒绝执行。

## 四、后果

- **收益**:少一整层(推送/队列/回放/冲突/延迟/两份数据一致性);写入即时强一致;
  公网零业务逻辑与零副本;工具面漂移问题在定义上消失;新增一只手只需发 token,零网络配置。
- **代价**:
  1. **私域不可达 = 公网完全不可用**(连看都看不了)。这是单一真相源的必然代价,创始人接受。
  2. **快照白名单不再是强制边界** —— `:8932` 全开意味着网关能取到私域全量数据。
     `whitelist.py` 降为"面板投影时的纵深防御",不再是跨域消毒闸。
  3. **暴露机进核心区** —— 与 `core-exposed-security-zoning` 分区原则有实质张力,
     靠 ACL + 容器化 tailscaled 缓解,但爆炸半径确实大于纯 bus 方案。
  4. `kanban.db` 无备份的既有风险不变(仍是一份;但也**没被放大**成两份)。
- **可逆性**:中。ACL 一行可掉断(`tailscale set --shields-up` 或改 ACL),损失立即封顶;
  但退回异步邮筒需要 revert 代码(见 §三.7),不再是"改一个开关"。dumper 代码仍全保留。

## 五、缓解清单

1. ACL 白名单:`tag:public-gw` → 只 `tag:brain:8932`,其余 deny
2. `tailscaled` userspace-networking 跑在 mcp-gw 容器内(进程级隔离)
3. 一键掐断:私域改 ACL / `--shields-up`,损失立即封顶
4. 全量审计:brain-mcp 记录来自网关的每次调用(工具名 + 透传的手身份 + 参数摘要)
5. 公网机不持久化私域正文(内存中转,不落盘不缓存)

## 六、落地阶段

1. 私域:brain-mcp 加"面板快照"读工具(内部调 `dumper.snapshot.build()`);加隧道来源审计。
2. 网络:公网网关机入 tailnet(`tag:public-gw`)+ ACL;`tailscaled` 容器化 userspace 模式。
3. 公网:新建 `mcp-gw`(纯转发 + 应用层准入 + 身份透传);`api/` 改为穿隧道读,不再读 bus。
4. 退役:`team-service` 下线;`dumper` 的 `dump.py` / `apply.py` / `dump_bundle.py` 停 cron(**代码保留**)。
5. 校验:doctor 加隧道活性探针;e2e 补"公网建项目/写记忆/落卡"三条端到端。
