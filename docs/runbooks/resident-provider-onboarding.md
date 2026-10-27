---
doc: runbook
title: "常驻 Agent Provider 接入与日级对账"
status: current
owner: operations
created: "2026-10-27"
summary: "把无供应商控制 API 的 Muse、Grok Bot 或其他常驻宿主声明为 Agent Reported Provider，并经 OC MCP 上报能力、自动化、运行与连接证据。"
related:
  - ../briefs/resident-contexture-capability-tree-detailed-design.md
  - ../design/40-runtime/integrations.md
---

# 常驻 Agent Provider 接入与日级对账

本流程不要求供应商开放主聊天或云电脑控制 API。宿主继续拥有会话、调度、连接、电脑控制和执行循环；
OC 只登记稳定 Provider 身份，并接收宿主通过 Runtime MCP 主动写入的有界事实。今天没有 Muse 环境时，只做
声明、权限和验证准备，不把网页自动化或猜测出的供应商能力当成已接通。

## 1. 准备身份与声明

为宿主创建独立 OC principal/credential，记录服务端解析出的 `principal_id`。不要复用人的浏览器凭据，也不要
把 token 写入 Provider 声明。部署 OC App 时加入一份闭集 JSON：

```text
OC_RESIDENT_REPORTED_PROVIDERS_JSON=[
  {
    "id": "muse",
    "display_name": "Muse",
    "offers": [
      "automation.schedule",
      "automation.event",
      "connection.application",
      "computer.browser",
      "computer.desktop",
      "software.control",
      "interaction.chat"
    ],
    "ttl_seconds": 86400,
    "reporter_principal_ids": ["<Muse 宿主实际 principal_id>"]
  }
]
```

`id` 是稳定的小写 Provider ID，不能使用保留值 `hermes`。`offers` 只填已确认能由该宿主执行的能力；未知
能力宁可不声明。`ttl_seconds=86400` 表示常驻能力目录允许日级最终一致，不代表 Automation Run 可以一天后
才更新。变更声明后重启 OC App；声明解析失败会让服务 fail closed。

## 2. 给宿主安装最小协议

宿主只需要现有 OC Runtime MCP、自己的 credential，以及以下四个 typed Tool：

- `resident/providers/report-observation`
- `resident/automations/definitions/report`
- `resident/automations/runs/report`
- `resident/connections/report-observation`

不要给宿主增加 `update-tree`、数据库写权限、Provider Home 扫描上传或通用 Human HTTP report。业务结果仍
用 Project、Work、Document、Information 等 owner Tool 写入；Resident Tool 只记运行证据。

宿主必须持久保存每个对象的单调 `generation`/`sequence`，并为每次逻辑写入生成稳定 idempotency key。
同一序号重试时 payload 与 SHA-256 `evidence_digest` 必须完全一致；内容变化必须递增序号。所有时间使用带
时区的 ISO 8601。Report 中禁止 credential、token、cookie、浏览器 profile、transcript 和原始屏幕内容。

## 3. 上报时机

宿主在以下事件后立即上报，而不是等待每日任务：

1. 启动、升级或能力配置变化：写 Provider observation。
2. 宿主原生自动化新增、修改、暂停或删除：写 Definition snapshot；当前协议用最新快照表达存在对象，删除
   语义待真实 Provider 用例确认后再扩展，不伪造 tombstone。
3. 一次 Run 进入 queued、running、succeeded、failed 或 cancelled：逐次写 Run transition；终态不能倒退。
4. Connector 授权、健康或启停变化：写 Connection observation。

另设每日一次全量对账，重新枚举宿主当前能力、Definition 和 Connection，并补写漏掉的变化。日级任务是
兜底，不是实时消息总线。超过 TTL 的记录在 OC 中显示 `stale`，只能解释为“证据过期”，不能解释为“不存在”。

## 4. 首次接入验收

先在隔离 credential 下依次完成：

1. Provider observation 从 `declared` 收敛到 `ready`，`resident/providers/get` 显示正确 principal 产生的
   observation、offers 和 fresh TTL。
2. 上报一个无副作用 Definition，`resident/automations/definitions/list|get` 可按
   `resident-automation://muse/<encoded-id>` 回读；Cockpit 显示 `AGENT REPORTED`，不出现暂停、删除、立即运行
   等伪控制按钮。
3. 对同一 Run 上报 running → succeeded，验证乱序、同序号异 digest、终态回退和跨 Provider ref 全被拒绝。
4. 上报一个无敏感配置的 Connection，Cockpit“系统 → 信息集成”能按 Provider 和 freshness 展示。
5. 停止上报并越过测试 TTL，验证对象变为 stale 而不是消失；恢复上报后重新 fresh。
6. 用另一个 principal 尝试写 Muse，必须被 reporter binding 拒绝。

验收期间不需要也不允许 OC 控制 Muse 主聊天或云电脑。以后若供应商提供稳定、可授权、可审计的正式控制
API，再新增一个 `api-managed` Adapter；稳定 ref、Contexture 树和 Cockpit DTO 不因此改变。

## 5. 回滚

先停止宿主 report loop，再从部署声明移除对应 Provider 并重启 OC App。追加式 ledger 不删除，便于审计；
移除声明后它不再进入聚合查询。不要通过删除数据库表回滚，也不要把该 Provider 临时改造成 Hermes。重新
接入同一宿主时必须沿用原 Provider ID，并从已持久化的最高 generation/sequence 继续。
