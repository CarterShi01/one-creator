---
id: "0060"
title: "agentgateway 接进手的数据路径:per-profile 路由物化(兑现 0047 收窄)"
status: superseded
date: 2026-07-03
decision: "让 gen-profiles 及各 adapter 对【gateway 可聚合的 http leaf MCP】不再把原始 upstream URL 写进手 config,改写成该 profile 的 per-profile 网关路由 `http://agentgateway:<port>/<profile>/mcp`(把该 profile 所有 http leaf 聚合成一个收窄端点);stdio MCP 与底座 MCP 不受影响、仍直连。以此把 ADR 0047 已决的『gateway per-profile 工具收窄』从『设计闭合未接线』落到运行期数据路径,顺带让脱耦型 http MCP 进 ADR 0059 用量账本、凭证集中在网关。"
why: "0047 决策 + resource-model §4 早已要求 gateway 按 profile bound leaf 子集 per-consumer 收窄,但核代码(gen-profiles.py:56 `cfg={'url':ep}`)证实:手 config 写的是原始 upstream(live 实证 lark 手侧 `url: http://lark-mcp:3000/mcp`),手全程绕过 agentgateway 直连 upstream。capability-map.md:114 亦自标『未部署』。即『都经 agentgateway 统一服务』是意图非现状——缺的正是这层 URL 改写物化。"
design_refs: ["delivery", "mcp"]
related_to: ["0047", "0044", "0059", "0055"]
depends_on: ["0047"]
deciders: [founder, architect]
tags: [agentgateway, gateway, narrowing, materialize, http-mcp, usage-telemetry, glue-only]
project: one-creator
superseded_by: "0140"
---

<!-- ADR-STATUS-BANNER:START (auto, gen-adr-index.py) -->
> ⚠️ **历史决策,已被取代([0140](0140-team-external-mcp-bindings-use-one-agentgateway-channel.md))——不代表现行设计。** **现状真相在 `docs/design/`,别把本文当 live 约束**(ADR-0023:ADR 是按需查的档案,不是推理上下文;当时对、今天未必)。
<!-- ADR-STATUS-BANNER:END -->

# 0060. agentgateway 接进手的数据路径:per-profile 路由物化

> **一句话(Y-statement)**:在 _ADR 0047 已决『gateway per-profile 工具收窄』但手仍直连 upstream、网关只是平行面_ 的现状下,面对 _『都经 agentgateway 统一服务』是意图非现状、脱耦型 http MCP 也进不了用量账本_,我们决定 _让物化层把 gateway 可聚合的 http leaf MCP 的手侧 URL 改写成 per-profile 网关路由_,放弃 _『手直连 upstream』与『上 gateway 但收窄留在 client config』_,以达成 _统一端点 + 收窄落到 gateway policy + 凭证集中 + 用量遥测覆盖_,接受 _网关进热路径成为共享单点、多一跳、多一条生成器一致性不变式_。

## 现状缺口(带证据)

| 事实 | 证据 |
|---|---|
| 0047 决策要求 gateway 按 profile bound leaf 子集 per-consumer 收窄 | `docs/adr/0047-*.md:6`(decision 末句)· `docs/design/4-distribution/distribution.md:61-72`(§4) |
| 网关生成器**已**能产 per-profile 路由(`/<profile>/mcp` + 工具级 authz) | `external/gateway/agentgateway/gen-gateway-config.py:69-91` |
| 但手 config 写的是**原始 upstream**,不是网关路由 | `team/materialize/compile/hermes/gen-profiles.py:56` `cfg={"url": ep}`(无网关改写) |
| live 实证:手绕过网关直连 upstream | `dev/config.yaml` → `lark: {url: http://lark-mcp:3000/mcp}`(= lark-mcp 容器,非 agentgateway) |
| 官方自标网关枢纽「未部署」 | `docs/design/2-interfaces/interfaces.md:114` 🔵 设计闭合·选型已锁定·未部署 |

**结论**:agentgateway 目前是给 L3 top3 `/cto`、外部客户端用的**平行面**;OC 自己的手从未走它。缺的不是网关本身,是**物化层把手侧 URL 指向网关**这一步。

## 决策

1. **物化改写(核心)**:在 `gen-profiles.py` 的 `mcp_entry` 及 CC/Codex adapter(`cc/apply.sh`、`codex/apply.sh`)里,对**网关可聚合的 http leaf MCP**(判据同生成器:`kind==mcp && transport==http && not substrate`),手 config 不再写 upstream URL,改写成该 profile 的网关路由:
   `http://agentgateway:<port>/<profile>/mcp`。
   `resources.yaml` 的 `endpoint` **不变**(它仍是网关 target 的 upstream 指向);改的只是**手连的那一端**。
2. **N→1 聚合**:一个 profile 所有 http leaf 从「N 条 mcp_servers」收敛成「1 条网关端点」(网关侧 route 把它们聚合成工具级收窄的单一 MCP 视图)。= 兑现「统一服务」。
3. **收窄搬进 gateway policy**:per-profile 工具 allow-list 从 client config(gen-profiles 写 mcp_servers 子集)搬进网关 route 的 `mcpAuthorization`(生成器已支持,`gen-gateway-config.py:53-87`)。
4. **凭证集中**:leaf 的 identity(lark tenant / github PAT / notion token)注入点从「各手/各 profile」上移到**网关**,手不再持 upstream 凭证。(顺带缓解 github/notion 迁 http 的凭证分发问题——凭证只需在网关一处。)
5. **遥测覆盖**:脱耦型 http MCP 经网关 → 自动进 ADR 0059 `gateway_scrape` 用量账本(今天直连=不进账)。

## 范围 / 非目标

- **只管 http leaf 服务件**。**stdio MCP 不进网关**——serena/codebase-memory(咬工作树)、context7/notion-as-npx(fetch-on-run runner)是手本地子进程,无 host URL 可 front,仍直连(生成器注释已明示)。
- **底座 MCP 不进**:`substrate:true` 的远程手桥 a-browser/a-cu/a-win、控制面 brain-mcp 排除(生成器 selftest 已守 `brain-mcp not in targets`)。
- **不改 kind 模型、不改 resources.yaml 声明面**:纯物化层 + 网关 policy 的接线,声明契约零改动(glue-only)。

## 后果

- **好**:兑现 0047/§4 的收窄决策到运行期;「统一端点」名副其实;凭证集中(手不持 upstream 凭证);脱耦型 MCP 进用量账本;未来加 http MCP(context7-remote/github-remote/notion-remote)= 网关加 target,手侧零改。
- **坏 / 代价**:
  - **网关进热路径 = 共享单点**:今天 lark 挂只影响 lark;经网关后网关挂 = 所有手的所有 http MCP 全挂。缓解:agentgateway 已是 system.yaml L1 底座(有 doctor/recovery),但需把它的 critical 级别与热路径地位对齐复核。
  - **多一跳**延迟(手→网关→upstream)。
  - **新一致性不变式**:网关生成的 route 名 ↔ 手 config 写的网关 URL 必须同源,否则手指向不存在的 route。→ 加 CI validator(两生成器同源校验,照 [[consistency-invariants-as-ci-rules]] 的既有做法)。
  - Codex 侧须 Streamable HTTP(Codex 不支持 SSE)——网关 route 用 HTTP,满足。
- **后续动作**:
  1. ✅ **灰度 lark 先行已落地(2026-07-03)**:`gen-profiles._mcp_cfg` 对 `GATEWAY_ROUTED={"lark"}` 改写手侧 URL 到 `http://agentgateway:3000/info-interaction-officer/mcp`;live 端到端验证(直连/经网关 `tools/list` 均 24 条,serverInfo 同为 Feishu/Lark 0.5.1);两生成器端口同源断言进 `gen-profiles --selftest`(CI)。
  2. ✅ **CC 侧 MCP 供给层已建成(2026-07-03,创始人拍板后落地)**:泛化曾撞到手侧物化分叉——CC 手的 MCP 定义活在 `.claude.json`(此前**从未被物化管过**:playwright 等是一次性人肉 `claude mcp add` 的声明副本,serena/context7 等声明绑了但运行态**悬空**)。解 = `install-team.sh` **5d**:per-profile 对 bound 的 **http leaf** upsert `.claude.json` mcpServers(GATEWAY_ROUTED→网关路由/名单外→upstream);**铁律 additive merge,只动 bound 的 http leaf、绝不删其他 key**(a-browser/a-win/a-cu 手调 Host 覆盖实测原封保留)。名单/host/port 单一真相源上移 `roster_resolver`(gen-profiles 与 install-team 同源消费)。灰度扩到 `{lark, playwright, dify-canary}`,基线全验:playwright 直连 23 / frontend 经 authz **12(= 声明的 allow-list 首次被运行期强制——直连时代 CC 拿全量 23,收窄形同虚设)**/ qa 23;dify 1(活;mcp-canary 是 throwaway 验证件,默认安装外)。live 复核:frontend/qa 的 `.claude.json` 已指网关,lark 不回退。**stdio 供给(serena 等,涉 --project 注入设计)= 仍为独立后续决策,5d 不碰。**
  3. ✅ **命名纪律钉死 + 同源升级为完整 CI 门(2026-07-03)**:throwaway 网关实证——**多 target 一条路由 = agentgateway 强制给工具名加 `<target>_` 前缀**(playwright+lark 双 target → 47 工具全带前缀;单 target 零前缀)= 工具键漂移,squad-gate/allow/遥测 key 全崩。故路由**永远单 target**:单 http leaf 的 profile → `/<profile>`(兼容,含外部 `/cto`),≥2 → `/<profile>/<leaf>` per-leaf 路由;路径规则单一真相源 = `rres.gateway_route_path`(三个生成器同源)。CI 新增两门:`gen-gateway-config --selftest`(单 target 纪律)+ `--check`(on-disk config == roster 重生成,漂移即红)。
  4. ✅ **context7 已迁(2026-07-03,唯一免凭证件)**:stdio npx → 官方远程 `https://mcp.context7.com/mcp`,经网关;7 个工程角色 live(dev 等单 leaf → `/dev/mcp`,frontend/qa 双 leaf → per-leaf),路由实测 2 工具。免费档限速,触顶可加 API key 或回退 stdio(note 已记)。**github/notion 确认不迁**(创始人拍板:需凭证的先不动)。
  5. **🩸静态路由教训(2026-07-03)**:`/cto`(top3,tier:0 货架、workflow 消费、非 profile 绑定)曾**只活在手编 config.yaml 里**,重生成把它冲掉、当场断了 workflow 消费者 → 已收进 `static-routes.yaml`(as-code sidecar,生成器合并,selftest 守 `/cto` 存活)。判据:消费者不是 roster profile 的路由(货架/workflow/外部契约 path)一律进 sidecar,绝不手编 config.yaml。
  6. **codex 一致性(2026-07-03 更新:codex 落点=创始人 Mac,非 Windows;席位已建)**:机制完全同构可复用——codex 原生 streamable-HTTP(`codex mcp add --url`,当初选 agentgateway 的硬指标之一就是 Codex 不吃 SSE),codex adapter 已有 brain-mcp 注册先例,扩展=同 rres 真相源写 config.toml。席位 dev-codex/code-reviewer-codex 已进 roster+handoff(live);**codex 经网关消费 http leaf 的剩余前置**:网关现只绑 `127.0.0.1`,Mac 够不到 → tailnet 暴露(serve/ACL)= 创始人安全门;过渡期 codex 可直连免凭证远程端点(context7 官方 URL,runbook §2(5))。`GATEWAY_HOST` 对跨机手需 per-hand base 解析(env `OC_GATEWAY_BASE` 之类),建 codex MCP 物化时一并做。
  7. 复核 agentgateway 的 `critical` 级别与「进热路径=共享单点」地位对齐(system.yaml)。
- **改了哪些设计章节(design_refs)**:`resource-model.md §4`(收窄从「client config 搬 gateway policy」补上「手侧 URL 指向网关」这一物化步)· `capability-map.md:114`(网关状态从「未部署」推进)。accept 的同一 PR 要更新它们(CI 守)。

> 注:这是**决策档案(proposed 草案)**,待创始人 accept。系统**现在**怎么样看 `docs/design/`;本文只记「决定往哪走」。
