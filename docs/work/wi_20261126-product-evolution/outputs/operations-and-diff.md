---
doc: spec
title: "Operation、改动记录与通用diff：研究及初步设计"
status: draft
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
prd_ref: ["P-0001"]
summary: "从真实Activity持久链定位逐写入污染，区分实时失效、目标级报告、审计和通知，设计可恢复的Operation与通用diff。"
---

# Operation、改动记录与通用 diff

基线：`00a17a75b`。关联[总需求](../context/spec.md)。本稿不修改现行事件合同。

> 本稿是研究阶段的分析和候选设计。后续已实现Operation及通用diff，保留底层失效，
> 并将公共Action改为目标级授权而非逐次索批。实际合同与验证见
> [CHANGE交接](../reports/report-change-handoff.md)和[主报告](../reports/report-handoff.md)。

## 1. 真实根因：只改 emit_change 不够

当前两条链：

```text
写入 → emit_change → 内存ChangePublisher → SSE/既有observer/其他消费者

ProjectFiles每次文件操作 → FileHistory逐条持久记录
→ /v1/space/history → activityFromHistory → 右侧每条一行
```

右栏还查询 Automation 的 open/change 消息，给历史行标记 Agent 改动提示；
Agent 自述/归档等特定 `agent.change` 会单独形成 Agent 页面 Activity。

| 证据 | 当前事实 |
|---|---|
| [emit_change](../../../../oc_app/platform/change_emission.py#L11) | 过滤无变化/重复/失败 outcome，发布失败记日志并要求 resync；本身不是历史库 |
| [ResourceChange](../../../../oc_app/platform/resource_changes.py) | 进程内瞬时失效事件；不保证历史、授权或持久投递 |
| [useActivity](../../../../frontend/workspace/src/surfaces/resource/resource-data.ts#L63) | 读取 Space history 与 open change notices 并合并 |
| [Activity adapter](../../../../frontend/workspace/src/query/views/resource-activity.ts#L30) | 每条 history entry 转一条 Activity；现有 `op=write/move/...` 只是文件动作种类 |
| [ProjectFiles](../../../../oc_app/modules/project/adapters/project_files.py#L45) | 每次 mutation 可记录 before/after；历史失败可能在实际写入后显式报错 |
| [FileHistory](../../../../oc_app/platform/file_history.py#L44) | 已有按摘要保存内容、JSONL 历史与版本读取基础 |
| [Agent change notices](../../../../oc_app/modules/automation/inbox/adapters/change_notices.py#L58) | 只对特定 Agent 凭据/资源写入建立持久提醒；按 producer/type/subject 去重 |

因此，同文件改五次仍会有五条文件历史，即使通知已经去重。
简单延迟或 debounce `emit_change` 既没有合并持久记录，也可能让打开页面和其他消费者失去实时性。

## 2. 四层责任必须分开

| 层 | 保留粒度 | 是否持久 | 初步处理 |
|---|---|---|---|
| 实时失效 | 必要的资源变化 | 可丢失，可全量重读恢复 | 保留既有刷新语义；可做传输合并，不当历史事实源 |
| Mutation/version evidence | 每次实际提交 | 是 | 保留版本与因果关系，供恢复和 diff |
| 用户改动报告 | 一次目标级 Operation | 是 | 默认一条记录，展开文件和资源变化 |
| Audit / 通知 | 各自政策 | Audit 持久；投递可重试 | Audit 不因列表聚合而删除；人类改动通知按 Operation 幂等 |

“不需要审批”指第三层是已经发生事实的查看，不新增改动批准队列。
不因此取消 Team 能力治理、权限校验或对外分享的人工 Send。
用户收发件箱与以上四层均不是同一种消息。

## 3. Operation 的边界

```text
Agent会话：可能包含多个用户目标
  Operation：一次明确意图/Action的连续改变
    Tool调用：可重试
      Mutation：一笔实际文件/资源写入
```

- Operation 不是横跨几分钟的数据库事务，不跨多个 Agent 调用持有 DB 锁。
- 记录聚合不意味着失败时能够自动回滚所有已经提交的文件和外部副作用。
- 现有 Action 主要是复制给 Agent 的方法，不是服务端持有的 workflow run；
  不能假定点一下按钮就已创建完整的服务端执行上下文。
- 一次 Agent 会话、一个时间窗口、同一目录、同一操作者都不足以认定是同一个用户目标。

### 跨调用如何关联

初步建议由 Platform 提供 begin/finish/read Operation 的公共能力；
短的 HTTP 直接操作在命令边界自动创建与完成，跨 MCP 调用显式关联 operation ref。

每次写入校验：

1. Operation 存在且可继续；
2. 当前租户、认证身份、凭据与允许资源范围匹配；
3. 当前 owner 的实时授权仍通过；
4. 调用/写入幂等键未被另一个不同请求使用。

operation ref 不是权限令牌。`ContextVar` 可在一次进程内调用传递上下文，但不能跨网络自动延续。
当前 Contexture invocation metadata 能否完整经过 HTTP/MCP 到达 owner，需要单独集成样例证明；
若没有现成支持，采用显式参数/适配器，不把“框架可能能做”当已完成。

未接入 Operation 的老工具先形成单调用的独立记录，标清来源；不按时间硬塞进旁边的用户目标。

## 4. 最小持久模型

| 对象 | 最小内容 |
|---|---|
| Operation | id、意图摘要、发起身份/凭据种类、来源Action/Work ref、资源范围、状态、起止/最近活动时间、错误、可选父引用 |
| Mutation | 唯一id、operation id、调用幂等键、owner、资源ref、实际before/after版本、写入结果与顺序 |
| ResourceDelta | operation id、资源身份、旧/新路径、变化种类、基线/终值引用、是否并发穿插、净变化/展示状态 |
| Version content | 复用内容寻址对象/原生图版本；不在每条 Operation SQL 中复制整个文件 |

最小状态建议是 `open / completed / partial / failed / interrupted`：

- completed：方法明确结束，已提交的变化有可读证据；不代替 Work 的任务验收。
- failed：没有成功改变，或该步骤失败。
- partial：一部分已提交，另一部分失败；不能显示成全部失败或全部成功。
- interrupted：崩溃、断线或漏 finish，尚不能证明意图已完成。
- “没有净文件变化”是结果属性，不必扩成一套复杂运行状态机。

同一同步调用的嵌套 owner 调用默认加入同一个 Operation，不为每层函数再造子任务。
真正跨异步/多 Agent 的委派才需要明确的 parent/contributor 合同；首期不默认把所有 Agent
在同一项目的操作混为一条。

## 5. 版本与持久性：不能靠事后读当前磁盘拼 diff

现有内容寻址、before/after 和文件锁机制应复用。Operation 的新增部分是可恢复的关联和读模型。

最低要求：

1. 在写路径捕获实际 before/after 版本和 mutation 结果，而非只监听不可靠内存 observer。
2. 能同 DB 事务写的 domain mutation/journal 同事务；文件与 DB 跨介质时记录可恢复意图与提交证据。
3. 先保存/验证所需版本内容，再将可见 Delta 指向它；不能存在“列表说能 diff、内容已丢失”的成功态。
4. SSE/通知失败不回滚已提交业务；通过重读/持久投递补偿。
5. 版本证据失败必须显式报告“业务已写入但历史/报告不完整”，不能吞错或让用户盲目重复操作。
6. 启动恢复扫描未完成记录，依据 journal 和真实版本收敛；超时本身不证明目标完成。

操作过期或 Agent 漏 finish 时保留 interrupted/partial 的可见事实。
不能为了列表干净而丢弃已经成功的文件修改，也不能无依据地自动标记 completed。

## 6. 同文件多次修改的合并算法

| 写入序列 | 默认报告 | 底层证据 |
|---|---|---|
| 同一 Operation，v0→v1→v2→v3 | 一个文件，展示 v0→v3 | 中间版本仍保留 |
| A→B→A | 标明无净变化，不显示成两次新增修改 | 仍保留两次写入；安全/外部副作用不消失 |
| 新建→修改→删除 | 文件净变化为零 | 不能抹掉期间的发送/执行等独立副作用 |
| 明确 move/rename，内容也变了 | 旧路径→新路径，同时展示内容 diff | 保留显式移动证据 |
| 删除+新增但没有明确移动证据 | 按删/增展示 | 不凭同摘要就跨操作认领为重命名 |
| 原生存储内部的临时交换文件 | 由存储 adapter 标明内部步骤，不冒充用户文件 | 不能用全局 `.tmp` 忽略规则误删合法资源 |

### 并发穿插是必须单独设计的情况

```text
v0 --Operation A--> v1 --Operation B--> v2 --Operation A--> v3
```

若把 A 简单显示为 v0→v3，会把 B 的改变也算给 A。建议：

- 每次 Mutation 保存真实版本边和操作者；
- 无穿插的连续链才折叠首末版；
- 有穿插时标记“包含并发修改”，展示 A 的两段变化 v0→v1、v2→v3，
  不宣称整段净 diff 都由 A 贡献；
- CAS 冲突必须显式返回；重新读取后继续写要保留新基线段，不改掉原始证据。

不需要为了聚合报告锁住整个 Agent 目标期间的文件。

## 7. 通用 diff 合同

差异计算和渲染基础归 Platform，领域 owner 提供经过授权、脱敏的版本投影。
文件、Team graph、Project 元信息不能强行变成同一种原始文本。

| 类型 | 返回/显示 |
|---|---|
| 文本、代码、Markdown | 固定两版的 unified/hunk diff；明确编码与换行；Markdown 摘要不能替代原始文本差异 |
| 结构化资源 | 经领域规范化的字段/节点变化，避免键序和默认值噪声；保留精确版本 |
| 二进制/图片 | 类型、大小、摘要、授权后的前后预览/下载；不伪造文本差异 |
| 大文件/大操作 | 有界计算、分页/按需读取；显式 too_large/truncated 与下载条件 |
| 新建/删除 | 缺失的一侧明确为 null；删除内容仍需版本读取权限 |
| 移动/恢复 | 路径关系/恢复来源与内容差异分开展示 |
| 无法取得旧版本 | 显式 unavailable 与原因；不能拿当前内容冒充旧内容 |

候选查询面是 Operation 列表、Operation 详情、单个 ResourceDelta 的 diff；
最终路径与 DTO 在详细设计固定，不能仅增加前端组件就声称通用 diff 已完成。

列表与内容读取必须分别授权；同一 Operation 涉及多个资源时，每个资源/旧版本都检查。
默认不能通过总文件数、旧路径或删除前正文泄露本来不可见的项目。
凭据和敏感字段由领域投影/服务层处理，不能仅 CSS 隐藏。

diff 的字节、行数、操作总预算和历史保留策略需要以实际样本/压测确定，并成为可测试合同；
本研究不凭空给一个未经验证的“大文件支持”阈值。

## 8. 列表和通知怎样接线

初步 UI：

```text
整理目标项目的资料       Agent A · 完成 · 3个文件
  新增 resources/plan.md
  修改 notes/meeting.md
  移动 notes/old.md → resources/old.md
  [点击文件查看前后差异]
```

- 一个 open Operation 可以是一条正在进行的记录，随写入更新摘要，不每次插入新行。
- completed/partial/interrupted 有明确视觉状态，不增加“批准改动”按钮。
- Activity 默认读持久 Operation；文件历史仍可作为高级证据/恢复入口。
- 原始 resource invalidation 继续保障页面刷新；只在人类改动通知层按 Operation 合并。
- 当前 AgentChangeNotices 需要识别 Operation，避免同一操作既出聚合报告又制造重复用户提示；
  不能粗暴屏蔽所有 observer，因为还有其他用途。
- Audit 继续按 owner 原政策写；报告可关联 Audit，但二者不互为替代。
- 旧 JSONL/history API 保持兼容；旧记录明确是 legacy 单次变更，不反推一个假的历史目标。

## 9. 验收与测试部署机重点

| 用例 | 验收结果 |
|---|---|
| 一个目标经5次MCP调用改同文件 | 默认一条Operation、一个文件差异，首末版正确 |
| 同一Agent会话连续完成两个目标 | 两条记录，不按会话全合并 |
| 两Agent同时改同文件 | CAS冲突明确；无冒名归因，穿插版本可解释 |
| HTTP操作内部跨两个owner | 共享同一受权Operation，不重复顶层记录 |
| 重试同一tool调用 | mutation幂等，不重复写入或新增报告 |
| 第三个文件失败，前两个已成功 | partial，准确列出已改变和失败项 |
| 保存文件后进程崩溃/finish丢失 | 重启后能看到已发生变化，不能消失或假装完成 |
| SSE断线/队列溢出 | 重读后报告不丢；现有资源仍能重新同步 |
| A→B→A、新建后删除 | 净变化和原始证据正确，安全事件仍保留 |
| 文本/CRLF/二进制/大文件/删除/移动 | 类型化返回，截断和不支持原因明确 |
| 读取者失去某项目权限 | 列表/详情/旧版本均不泄露该项目 |
| 历史版本写入失败 | 显式“业务可能已提交”的错误，不返回完整成功假象 |

开发机做模型、owner接线、契约与故障点单测；测试部署机补并发进程、强杀、重启、
真实文件系统、原生客户端与浏览器断线实验。不得用一组 mock SSE 测试替代持久性验收。
