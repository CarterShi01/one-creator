---
doc: design
title: "Principal 与租户边界 — 中央行级 owner、共享 visibility 与 Provider 正交"
status: current
summary: "Principal、Role、Hand/Provider、Project 四轴正交；结构化运行态集中在中央 Object DB 并以 owner_ref 行级隔离，Desk 按 principal 物理分区，Project Memory/Work Unit 按 project 布局。旧 principal DB 仅为 recovery evidence。"
canon: tenancy
adrs: ["0115", "0113", "0112", "0110", "0011", "0033", "0034", "0055", "0072", "0079", "0080", "0081", "0091", "0097", "0098"]
last_reconciled: "2026-08-15"
---

# Principal 与租户边界

## 0. 四根轴

| 轴 | 回答 | 例 |
|---|---|---|
| Principal | 数据和动作归谁 | founder、partner、service principal |
| Role | 以什么职责工作 | architect、dev、qa |
| Hand/Provider | 由什么执行体工作 | Hermes、Claude Code、Codex |
| Project | 在哪个业务范围协作 | one-creator、其他项目 |

同一 principal 可通过多只 Hand 扮演多个 Role；同一 Project 可有多个 principal。Provider profile 不是
principal，也不是安全租户。

## 1. Owner 与 visibility

Owner 决定写、撤、领取和审计归属；visibility 决定共享读取。运行态对象必须有规范化 owner_ref，不能把
空 owner 静默兜底为 founder。

Project members/exposure 可允许其他 principal 读取 Project/WorkItem/Resource，但不转移 owner。对未授权
调用方，denied 与 absent 同形，避免枚举私有对象。

## 2. 物理与逻辑隔离

```text
state/oc.db                              # 所有 principal 的结构化行，owner_ref 隔离
durable/desks/<principal>/               # principal 私有 Desk 文件
durable/git/projects/<project>/memory/   # Project 共享 Memory
durable/git/projects/<project>/work/     # Project Work Unit/Backlog
durable/git/platform/                    # 平台级用户/ownership
providers/hermes/home/                   # Provider state，不是 tenant
```

旧 `state/tenants/<principal>/oc.db` 已是 recovery-only，不再表示当前租户物理模型。

## 3. 认证注入

Principal 只从认证 transport/context 注入。Tool 参数、ContextConfig、Card body、Provider env 都不能覆盖
owner。内部 service 调用也必须显式携带已认证 scope，而不是靠全局默认 founder。

Capability surface 与数据面分开：能看到一个 Tool/Resource template，不代表能访问任意 owner 的实例。

## 4. WorkItem、Card 与 lease

WorkItem owner 位于中央 row。Card 是 Project Work Unit 内共享执行正文；claim 时在中央 DB 用
`(owner_ref, board, card_id)` 取得 lease。Runner heartbeat、checkpoint、event 同样带 owner_ref。

跨 principal 共享只能由 Project visibility/授权明确允许，不能因 board 名相同而串行。

## 5. Desk 与 Notebook

Desk URI 含 principal，但 Resource adapter 必须把 URI principal 与认证 principal 对齐。Notebook 是外部
Vault Authority，读取按 Notebook policy 与显式 ref；两者都不能被 Context 做全库扫描。

## 6. Provider

Hermes Home 的 profile、session、private memory、cron 属 Provider。它可以代表认证 principal 调用 Brain，
但切换 profile/Home 不会切换 OC tenant。Provider secret 与业务数据使用不同备份/披露策略。

## 7. 备份与恢复

中央 DB 恢复后必须保持 owner_ref、逐表 counts/content digest。Desk 按 principal snapshot；durable Git 按
Project/平台整体恢复；Notebook/Provider 各按自己的 snapshot/contract。恢复到空根不能更改 owner 或把
recovery export 激活为 live 行。

## 8. 不变量

- principal 只来自认证上下文；
- owner 与 visibility 不混；
- 中央 DB 所有运行查询按 owner 隔离；
- Desk 路径按 principal 且 URI owner 对齐；
- Project 共享不等于 owner 转移；
- Provider profile 不等于 principal；
- legacy principal DB 只供 recovery；
- denied/absent 对未授权调用方同形。

---

*维护：owner key、visibility 或认证边界变化时更新本章与数据面负例。*
