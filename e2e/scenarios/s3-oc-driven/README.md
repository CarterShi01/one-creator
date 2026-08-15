# S3 · OC 驱动产卡 + 手 loop 消费 + 用量对账(自主面)

**对应创始人场景 3**:OC 的 profile/workflow/cron 驱动落卡;CC/Codex 日常 loop 消费,
核心价值 = **成本节省**(loop 吃手侧 pro 订阅,脑侧零/低 LLM)。

> **2026-07-09 设计修正(核对 `docs/design/card-sources.md` 后)**:卡只有 4 个真实源头
> (① OC chat ② CC 意图通道 ③ workflow/cron ④ 手动 kanban_create),**没有"notebook 转卡"这条路**——
> 初版场景卡凭空写了这条,已删。"OC 驱动"实测改为**源③的两条真实触发路径**(手动 instantiate /
> cron 触发 instantiate),更贴合 ADR 0019 的实际机制。
>
> 同理,**ADR 0059 用量账本(`oc_usage.py`)只记资源激活次数(popularity),不记 token/美元成本**——
> "省了多少钱"这件事系统本身现在答不出来,原计划的"账本回答订阅侧vs计量侧各多少"是虚构断言,已删。
> 实测把"遥测对账"改为:验证用量计数机制本身工作(可归因到 role/skill),并把
> **"无成本账本"本身列为一条 finding**(S3 的核心价值主张目前不可验证,不是不成立)。

**旅程**(S0 先行,真项目 algorithm_practice):
1. 源③两条真实路径:
   a. `workflows/scripts/workflow.py instantiate <throwaway 模板> --board algorithm_practice`(手动触发)
   b. `hermes cron create <schedule> --script <脚本> --no-agent --repeat 1` 触发同一 instantiate
      (零 LLM 的 cron,验证"自主产卡"路径;一次性任务,验证后立即 `hermes cron remove`)
2. L2 手模拟"手动 loop":间隔 `work_next`,有卡领干(haiku)、空则退
3. 全部 done(`work_signal` 经 lease 校验即时写终态)
4. **用量对账**:`api.usage.of('skill'|'mcp', name)` 能正确归因这批卡激活的资源;
   诚实记录成本核算的系统性缺口(见上)

**核心断言**:两条源③路径都能产卡且卡内容等价;loop 空转时无额外工具调用;
cron 任务用后即删、不留生产遗留;用量计数正确;板终态干净。
**预算**:~$4(haiku 为主;probe 模板极简)。
