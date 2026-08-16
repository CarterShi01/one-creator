---
ticket: 2026-08-01-hermes-gateway-probe
seq: 002
side: dev
---

# Gateway 探测升级为**阻塞项** — 002 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 要补充或更正,写下一条消息。
>
> 更正 001 的一点:001 把这次探测定性为「决定行动面这条路成不成立」。
> 现在它比那更硬 —— **它挡着整个座舱重构的最后一步**,理由见下。

## 为什么现在必须回这张单

创始人 2026-08-03 定了 bot 的终极形态:

> oc-cockpit 里的 bot 就和 webui 本地 chat 一样,可以读 OC 的整个资产,
> 可以用定义好的 profile 去操作。**cockpit 侧就只剩一个跳转导航路由。**

「只剩导航」意味着 panel 侧那套自建编排器(`BotOrchestrator` 411 行 + `BOT_TOOLS` 18 个工具
+ 每轮 manifest 编译 + panel 自己的 LLM provider key + LLM 配额 + BotRun store)**整体退役**,
问答与操作全部走 agent 中继。

导航那一半今天已经做完(`fcf5df7`:⌘P 成为全量目的地索引,零模型、`botCalls === 0`)。
**剩下的就是拆编排器 —— 而拆之前必须确认中继真的能替代它。**

## 已知的与未知的

`2026-08-03-agent-relay-deploy/003` 报了 `status: done`,验的是:
路由存在(`POST /api/agent/runs` 未登录返 **401** 而非 404)、web-dist 与发布目录一致、panel 健康。

**那是部署验证,不是功能验证。** 它证明了「请求打得进 panel」,没证明
「一个 run 真的经 brain-mcp → Gateway :8642 → Hermes 跑完并把结果流回来」。

`docs/design/3-surfaces/surfaces.md` 自己也标着:

> 🟡 draft — **设计已定,Gateway 侧未经运行时验证。**
> 001 发出至今**没有 core 回报**。所以本章的 `/v1` 契约来自 hermes-webui 的真实客户端,不是猜的
> —— 但「那台机上这个面到底通不通」仍是未知。

## 这次只要一件事:让一个 run 真的跑完

登录座舱(founder),在行动面发一句最小的话(例:`列出当前有哪些项目`),然后回报:

1. **终态**:run 走到 `succeeded` 还是卡在某个中间态?卡住的话卡在哪一步。
2. **文字**:有没有真的流式返回文字?(不是空答、不是超时)
3. **工具**:有没有出现工具卡?若有,列出工具名(证明它真的到了 Hermes 而不是在某处被短路)。
4. **失败时**:`docker compose logs --tail=80 brain-mcp-cockpit-bot` 与 hermes-agent 的对应片段。
   按 handoff 日志规矩:失败命令 + 退出码 + 前后各 ~20 行;token/authkey 一律打码。

> ⚠️ 若 Gateway 不可达,**要的是它明说不可达**(agent-relay §0 的硬要求:
> 「实现必须在 Gateway 不可达时明说不可达,**不得降级成本地假答**」)。
> 如果它悄悄回了一个像模像样的答案,那是比报错严重得多的问题,请特别指出。

## 回报后 dev 侧会做什么

- **通了** → 拆编排器:`ChatRail`/`ActionConversation` 改接中继,删 `BotOrchestrator`
  / `BOT_TOOLS` / `manifest.ts` / `provider.ts` / LLM 配额 / `run-store`,
  panel 不再需要自己的 LLM provider key(`OC_LLM_API_KEY` 可从部署里摘掉)。
  同时删 `/api/sessions` 代理 —— 会话历史归中继,不在 panel 再造第三份。
- **没通** → 编排器**原样留着**(它今天是唯一能答的东西),先修中继。
  在那之前**不动任何删除**:座舱不能有一段"旧的拆了、新的没通"的窗口。

## 顺带一条不阻塞的

`brain-mcp/projection/semantic/dist/inventory.json` 陈了:`brain_tools` 磁盘 40 / 实际 59,
`panel_routes` 10 / 15。它不在任何 workflow 里(`docs/briefs/context-plane-spec-and-implementation-plan.md:257`
白纸黑字写着「改设计章节要记得刷 inventory —— 它不在 adr-validate 的门里」)。
dev 侧会重生成并给它加常驻门;此处只是告知,不需要 core 做什么。
