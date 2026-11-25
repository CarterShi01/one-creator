# Agent Session、托管控制与 Agent 执行器：产品与交互提案

> 状态：**提案，尚未实现**
>
> 日期：2026-11-25
>
> 评审对象：产品、前端、Work/Agent/Hosting 后端维护者
>
> 基线：master 上已落地的资源页统一交互、Action Ribbon 与四类详情树（ADR 0174）
>
> 本文只定义目标、合同和验收方式；不代表代码、接口或迁移已经存在。

## 1. 结论

本提案解决三个彼此相关、但产品上必须分开的事情：

1. **Agent 详情页扫描和归档历史 Session**：先扫描得到候选清单，再选择一个或多个候选生成归档方案；每个方案仍由人逐项批准。
2. **自动化页查看和控制托管中的实时 Session**：按机器、Agent、Session 查看正在运行的执行实例，并精确暂停、继续、调整方向或停止。
3. **Work 用 Agent 执行器承接自动化**：创建 Task 时不再让用户分别理解“自动化、托管电脑、Agent”三个开关，而是选择一个 Agent 执行器；选中自动执行器就自然进入自动化执行。

三者的归属必须固定：

| 对象 | 页面归属 | 用途 | 是否保存对话全文 |
|---|---|---|---|
| Agent Session 扫描候选 | Agent 详情 | 找到值得归档的历史会话 | 否 |
| Session 归档方案 | Agent 详情右侧“等你决定” | 审阅将写入项目、团队或 Work 的内容 | 否 |
| 托管实时 Session | 自动化 › 执行 | 观察并控制正在运行的 Agent 执行实例 | 否 |
| Task 与 Lease | Work / 自动化 › 执行 | 工作权威、领取关系、进度与验收 | 否 |
| Agent 执行器 | Work 创建入口；自动化页管理 | 选择由哪类托管能力执行 Task | 否 |

**Agent 页不放实时托管监控；自动化页不放历史归档；Work 不暴露机器和 Agent 的拼装过程。**

---

## 2. 背景与当前问题

### 2.1 最新资源页已经给出了正确的页面骨架

当前四个一级资源页已经统一为：

- 首屏是卡片墙；Work 保留看板。
- 打开详情后是“返回箭头 + 左侧搜索和树 + 右侧对象详情”。
- 对象动作集中在 Action Ribbon。
- 待批准变更集中在右侧 Review rail。

Agent 页因此不需要新增一级 Tab，也不需要把首屏改成树。扫描 Session 应当是所选 Agent 的动作，扫描结果应当出现在这个 Agent 的详情中。

相关现行设计见：

- [资源页统一交互与动作带交接](resource-experience-handoff.md)
- [ADR 0174：Action Ribbon](../adr/0174-the-action-ribbon-is-a-three-row-band-availability-is-declared-one-public-origin.md)

### 2.2 当前“会话”把三种不同事物混在了一起

当前 Agent 详情中的“会话”实际是 reconciliation run 的人类可读投影。它表达“这次会话是否已经提炼、产生了什么”，不是一个可实时操控的运行实例。把它直接称为 Session，容易让用户期待：

- 能看到当前正在运行的 Agent；
- 能切换到另一个实时 Session；
- 能继续发消息、暂停或停止；
- 列表来自 Agent 的真实会话历史。

这些期待都不符合当前数据含义。

本提案把 Agent 页对象明确为：

```text
扫描候选（discovered）
        ↓ 选择一个或多个，要求 Agent 准备归档
归档方案（awaiting_review）
        ↓ 人逐项批准或拒绝
已归档 / 不归档
```

实时运行实例则使用另一条链路：

```text
Task → Lease → Hosting engine session → 自动化 › 执行
```

### 2.3 Action Ribbon 目前只理解一级对象

现有 Ribbon 能判断“是否选中了 Agent/项目/任务”，也能根据一级对象 facts 置灰动作；但还不能表达：

- 当前 Agent 详情中选中了 3 个 Session 候选；
- “归档所选”只有在选中可归档候选时才能执行；
- 动作句子需要安全带上这 3 个 OC 候选引用；
- 切换 Agent、刷新列表或候选失效时，选择应当自动收敛。

这不是 Agent 页应当私自实现的一排按钮，而是资源页 Action 体系缺少的“上下文选择”能力。

### 2.4 Work 的自动化选择暴露了内部拼装

当前创建 Task 时，用户需要先选择“交给托管的电脑”，再分别选择电脑和 Agent。这个模型让用户理解了实现细节，却没有直接回答“谁来执行”。

本提案增加 **Agent 执行器** 概念：一个执行器代表“某台托管机器上的某类 Agent 执行能力”。Work 只选择执行器；自动化页负责展示执行器健康、容量和实时 Session。

---

## 3. 术语与权威边界

### 3.1 Agent

通过 MCP/OAuth 接入 OC 的外部 Agent 身份。Agent 详情展示其连接、自述、历史 Session 扫描候选和归档结果。

Agent 不是运行 Session；同一个 Agent 可以在不同时间拥有很多历史 Session，也可能在托管机器上同时运行多个实时 Session。

### 3.2 扫描候选 Session

Agent 扫描自己可见的历史会话后，提交给 OC 的有限元数据：

- OC 生成的不透明 `candidate_ref`；
- 标题；
- 一句话摘要；
- 会话时间；
- 目标项目；
- 所属 Agent 连接。

候选不包含 transcript、prompt、provider token、本地路径或厂商原生 session id。

### 3.3 归档方案

一个候选被选择后，Agent 读取自己的源会话，提交“准备写到哪里、写什么”的独立 reconciliation plan。一个候选对应一个方案、一次审批和一组回执。

“批量归档”只批量发起准备工作，**不合并审批，也不绕过审批**。

### 3.4 托管实时 Session

Hosting engine 为一个被领取 Task 启动的运行实例。它是 Lease 的短期运行投影，不是新的工作权威。

OC 只保存控制所需的最小投影：

- OC 不透明 session ref；
- 状态与一句活动说明；
- round / restart count；
- 所属 Task、Lease、机器、Agent 和 slot；
- 服务端时间戳。

Task、Lease、验收和关闭原因继续是权威。实时 Session 不拥有 Task 状态。

### 3.5 Agent 执行器

由在线 hosting presence 派生的可选择执行能力，建议身份为：

```text
agent-executor://<machine>/<agent-kind>
```

它不是另一套调度器，也不需要独立数据库表。其权威仍来自：

- 托管机器 presence；
- 该机器声明的 Agent kind；
- 可服务项目；
- 机器容量和已持有 Lease。

---

## 4. 信息架构

### 4.1 Agent 首屏

保留现有卡片墙，不增加搜索框。

排序建议：

1. 有“待归档”扫描候选；
2. 有“等你批准”归档方案；
3. 最近调用时间；
4. 稳定键保证同一次浏览不跳位。

仍使用每批 24 张的加载机制。首屏不需要搜索；详情左侧已有 Agent 树搜索。

卡片说明应使用准确语义：

- `3 个 Session 待归档`
- `2 个归档方案等你批准`
- `最近调用 5 分钟前`

不要再用笼统的“有会话”。

### 4.2 Agent 详情

```text
┌ Action Ribbon ─────────────────────────────────────────────┐
│ 作用于 · Agent   Claude Code       已选 3 个 Session        │
│ 新建         使用             整理                          │
│ 盘点自己     接着上次干       扫描 Session                  │
│                              归档当前对话  归档所选  改名…   │
└────────────────────────────────────────────────────────────┘

┌ Agent 树 ─────────┐ ┌ Agent 对象 ──────────────────────────┐
│ ← 全部 Agent      │ │ Claude Code                           │
│ 搜索 Agent         │ │ 类型 / 电脑 / 最近调用 / 服务项目     │
│ ▾ 本机             │ ├───────────────────────────────────────┤
│   Claude Code ●   │ │ Session 归档                          │
│   Codex       ○   │ │ 扫描只列候选；归档才生成待审批方案    │
│ ▾ 私有云           │ │ [状态] [搜索]              已选 3 项  │
│   Codex       ●   │ │ ☑ 标题  时间  项目  待归档            │
│                    │ │ ☑ 标题  时间  项目  待归档            │
│                    │ │   标题  时间  项目  等你批准          │
│                    │ ├───────────────────────────────────────┤
│                    │ │ 自述：会什么 / 连着什么               │
└────────────────────┘ └───────────────────────────────────────┘
```

对象头继续保持紧凑，只显示稳定事实。实时工作数量、Session 运行状态等动态信息不要塞进 Agent 对象头；它们属于自动化页。

### 4.3 自动化 › 执行

在现有“等你 / 在做 / 排队”之前增加“实时 Session”，但不把页面改成聊天驾驶舱：

```text
实时 Session  4
  ▾ build-01
      Claude Code
        ● #182  修复导入失败   正在运行测试       [暂停] [调整方向] [停止]
        ◐ #191  发布文档       等待你的确认       [去回答]
      Codex
        ○ #207  清理依赖       已暂停             [继续] [停止]

等你 1
在做 3
排队 8
```

分组顺序固定为：机器 → Agent kind → Session。用户能看清“在哪台机器的哪个 Agent 上运行”，但不需要先理解 Lease。

### 4.4 Work 创建 Task

把当前“谁来做 + 电脑 + Agent”收成一个选择：

```text
谁来执行
  ○ 我自己安排
  ● 自动化 Agent 执行器
      [任意可用执行器                         ▾]
       build-01 · Claude Code       1/2 正在执行
       私有云-02 · Codex            2/4 正在执行
       laptop · Claude Code         当前离线
```

选择自动化 Agent 执行器即表示：

- `execution_mode = automatic`
- `unattended = true`
- 具体执行器则映射到已有 `machine + agent` 约束
- “任意可用执行器”不写 machine/agent，由现有派发规则选择

Work 只负责选择。机器管理、就绪检查、容量和实时 Session 全部链接到自动化页。

---

## 5. Agent 详情的选择式 Action Ribbon

### 5.1 原则

1. 正文负责展示和选择，Ribbon 负责动作。
2. 不在 Session 行内放“归档”“批量归档”“批准”按钮。
3. 动作不因不可用而消失；有意义但条件不足时置灰并解释原因。
4. 一级对象始终是 Agent；Session 是临时上下文选择，不改变 URL。
5. 切换 Agent 时清空选择；列表刷新后自动剔除已失效或已不再可归档的选择。

### 5.2 动作命名

| 当前名称 | 建议名称 | 原因 |
|---|---|---|
| 归档这次会话 | 归档当前对话 | 与扫描出来的历史 Session 区分 |
| 整理会话 / organize sessions | 扫描 Session | 准确表达第一步只发现、不写入 |
| 新动作 | 归档所选 | 为所选候选分别生成方案；不是直接落库 |

“归档所选”的 hover card 必须写明：

> 让这个 Agent 为每个所选 Session 分别生成归档方案。不会直接写入；生成后在“等你决定”逐项批准。

### 5.3 可用性矩阵

| 上下文 | 扫描 Session | 归档当前对话 | 归档所选 | 改名 / 断开 |
|---|---:|---:|---:|---:|
| Agent 集合页 | 不显示 | 不显示 | 不显示 | 不显示 |
| Agent 详情，无 Session 选择 | 可用 | 可用 | 置灰 | 依连接 facts |
| 选中 1 个待归档候选 | 可用 | 可用 | 可用 | 依连接 facts |
| 选中多个待归档候选 | 可用 | 可用 | 可用 | 依连接 facts |
| Session 列表读取中 | 可用 | 可用 | 置灰 | 依连接 facts |
| 候选刚被别处处理 | 可用 | 可用 | 自动剔除；归零后置灰 | 依连接 facts |

“归档所选”置灰原因统一为：

> 先在下面勾选一个“待归档”的 Session。

### 5.4 通用 Action 上下文模型

不要给 Agent 页加私有按钮状态。建议给 `ResourcePage` 增加可选的上下文选择：

```ts
interface ActionSelection {
  readonly kind: "agent-session";
  readonly ids: readonly string[];
  readonly count: number;
  readonly label: string;       // “3 个 Session”
  readonly sentenceValue: string;
}
```

页面继续传一级 `target = { kind: "agent", id, title }`，另传：

```ts
selection={selectedCandidates}
facts={new Set([
  ...agentFacts,
  ...(selectedCandidates.length ? ["agent.session-selected"] : []),
])}
```

Action 合同增加一个 prerequisite：

```ts
"agent.session-selected": {
  kind: "prerequisite",
  label: "选中了待归档 Session",
  reason: "先在下面勾选一个“待归档”的 Session。",
}
```

`归档所选`声明：

```python
requires=("agent.session-selected",)
```

Action sentence 允许一个新的受控占位符 `{selection}`。它只由 ResourcePage 从当前可见候选构造，不接受任意 HTML，不读取 transcript：

```text
请用 OC 的 agent/prepare-session-archive，为下面每个扫描候选分别准备归档方案，
完成后停下等我逐项批准：
- rrun_xxx｜会话标题｜2026-11-24｜project-a
- rrun_yyy｜会话标题｜2026-11-23｜project-b
```

建议限制：

- 一次最多选择 20 个，与一次扫描上限一致。
- `sentenceValue` 最大 8 KiB。
- 只包含 OC opaque ref、标题、日期、项目；不含源 session id。
- Ribbon hover card 不展示整批文本，只显示“已选 N 个”；复制成功 toast 可以展开查看实际句子。

如果维护者认为给通用 sentence 增加 `{selection}` 过宽，可把“归档所选”实现成 catalog 中的 direct action，由 `DirectActionContext.selection` 构造并复制同一句话；但不要退回正文按钮。

### 5.5 选择行为

- 只有 `status = discovered` 的候选显示复选框。
- 点击复选框或候选行的非链接区域切换选择。
- 列表头复选框只选择当前筛选结果中的可归档项。
- Shift+点击选择连续可归档范围。
- Escape 清空选择，但不退出 Agent 详情。
- 切换 Agent、返回卡片墙时清空选择。
- 归档准备成功、状态从 `discovered` 变为 `awaiting_review` 后自动取消该项选择。
- 键盘用户可用 Space 切换；复选框拥有完整可访问名称，例如“选择 Session：修复登录回调”。

Ribbon 范围标识显示两层：

```text
作用于 · Agent
Claude Code
已选 3 个 Session
```

移动端 Ribbon 折叠时，所选数量保留在范围按钮上；不增加底部浮动操作栏。

---

## 6. 扫描与归档两阶段流程

### 6.1 第一步：扫描

点击 Ribbon 的“扫描 Session”后，打开轻量表单，而不是复制带 `＿` 的半成品句子。

字段：

- 项目：全部可见项目 / 指定项目；
- 时间：最近 7 天、最近 30 天、自定义范围；
- 可选关键词：默认空；只用于要求 Agent 收窄自己的历史，不进入 OC 搜索索引。

主按钮：`复制扫描指令`。

完整指令示意：

```text
请用 OC 的 agent/organize-sessions 扫描你（Claude Code）的 Session。
范围：project-a，2026-10-26 至 2026-11-25。
只把候选清单报告给 OC，不归档，不提交对话全文；报告完成后停下。
```

Agent procedure 必须：

1. 读取 OC 可选目标项目；
2. 在 Agent 自己的历史中扫描；
3. 最多报告 20 个候选；
4. 对每个候选只提交标题、摘要、时间、项目和私有去重键；
5. 调用报告工具后停止，不调用归档或写入工具。

### 6.2 扫描结果

服务端为每个候选创建一个 `discovered` run，并返回 OC opaque ref。列表排序：

1. `discovered`，时间倒序；
2. `awaiting_review`，更新时间倒序；
3. finalized / dismissed，时间倒序。

重复扫描使用 `(agent connection, source key digest)` 去重：

- 已存在 `discovered`：更新非权威摘要和扫描时间，不新建重复项；
- 已进入 `awaiting_review` 或 finalized：保留原记录，不把它重新变成待归档；
- 源 `source_key` 只用于摘要哈希，不公开、不落入前端合同。

### 6.3 第二步：归档所选

用户选择一个或多个 `discovered` 候选，点击 Ribbon“归档所选”，把完整指令交给同一 Agent。

Agent 对每一个候选：

1. 以 OC candidate ref 读取候选边界；
2. 在自己的历史中定位源 Session；
3. 只提炼值得保存的材料，不上传全文；
4. 为该候选提交一次 archive preparation；
5. 获得独立 plan digest；
6. 继续下一候选；
7. 全部准备完成后停止。

任意一项失败不回滚其他项。列表逐项显示结果；失败项保留“待归档”并显示简短原因，允许再次准备。

### 6.4 第三步：逐项批准

每个准备完成的候选进入 `awaiting_review`，其方案出现在 Agent 详情右侧 Review rail。现有批准/拒绝机制继续使用：

- 同意：按精确 plan digest 应用；
- 拒绝：该候选进入“不归档”；
- 方案变化：旧 digest 拒绝，要求重新查看；
- 批量扫描不产生“全部同意”按钮。

Review rail 是审批唯一入口。Session 列表只显示状态，不重复放批准按钮。

---

## 7. Agent Session 列表视觉与查询

### 7.1 区块标题

建议从“会话”改为：

```text
Session 归档
扫描只列出候选；选择后才生成归档方案。OC 不保存对话全文。
```

### 7.2 列表列

桌面：

| 列 | 内容 |
|---|---|
| 选择 | 只对待归档候选显示 checkbox |
| Session | 标题 + 一句话摘要 |
| 时间 | 会话时间 |
| 项目 | 项目 slug 或“未指定” |
| 状态 | 状态点 + 状态词 |

移动端收成两行：标题与状态在第一行，摘要、时间、项目在第二行。选择框固定在左侧，不让状态列跳动。

### 7.3 搜索与筛选

Agent 树搜索与 Session 搜索职责分开：

- 左侧搜索只过滤 Agent 树；
- Session 区搜索标题、摘要、项目；
- 状态筛选：全部、待归档、等你批准、已归档；
- 本地数据少于 10 条时仍保留紧凑筛选，但搜索可折叠为图标；
- 未来超过 200 条后改服务端游标分页，当前先保持有界读取。

### 7.4 状态、空态和错误

- 初次读取：显示列表骨架，Ribbon“归档所选”置灰。
- 没有任何记录：`还没有扫描过 Session`，正文不放按钮，提示“从上方 Action Ribbon 选择‘扫描 Session’”。
- 只有已归档记录：说明“当前没有待归档 Session”。
- 扫描已发出但结果未回来：不伪造“扫描中”；复制回执只说“扫描指令已复制，发送给 Agent 后结果会出现在这里”。
- 读取失败：保留旧数据并显示行内错误；不清空选择，除非已无法证明候选仍可归档。

---

## 8. 托管实时 Session

### 8.1 为什么放在自动化 › 执行

实时 Session 是一次自动执行的运行实例，生命周期由 Task/Lease 驱动。把它放到 Agent 页会造成三个错误：

- 看起来 Agent 自己拥有并调度 Session；
- 与历史扫描和归档混在一起；
- 用户必须先找 Agent，才能控制正在做的 Task。

自动化 › 执行已经按“等你 / 在做 / 排队”表达运行态，实时 Session 是这张运行图的下一层，不需要新一级 Tab。

### 8.2 状态投影

前端使用稳定、产品化状态：

| 状态 | 含义 | 主动作 |
|---|---|---|
| starting | 正在启动 Agent | 停止 |
| running | 正在执行 | 暂停、调整方向、停止 |
| idle | 引擎在线，等待下一轮 | 暂停、调整方向、停止 |
| waiting_input | 等待用户回答或权限 | 去回答、停止 |
| paused | 已按要求暂停 | 继续、停止 |
| failed | 当前运行失败，托管可能重试 | 查看 Task、停止 |
| disconnected | 托管机器失联 | 查看 Task；控制置灰 |

不要向前端暴露 engine 私有状态名。映射由服务端完成，前端只负责呈现。

### 8.3 精确控制

控制必须指向 `session_ref`，不能只指向 Task：

```http
POST /v1/work/session/control
{
  "session_ref": "hs_…",
  "action": "pause | resume | steer | stop",
  "note": "先处理登录回调测试",
  "expected_control_revision": 4
}
```

服务端校验：

1. session ref 属于当前用户可见的 open Lease；
2. 仍是该 Lease 当前运行实例；
3. 机器未被替换、Session 未重启成另一个 ref；
4. revision 未过期；
5. 动作在当前状态允许。

校验通过后复用现有 Lease control authority，不建立第二套控制状态。旧 Session 或已重启 Session 返回冲突，不把动作误送给新实例。

### 8.4 数据最小化

Hosting 向 OC 报告：

```json
{
  "session_ref": "hs_<opaque>",
  "state": "running",
  "activity": "正在运行测试",
  "round": 3,
  "restart_count": 1
}
```

`session_ref` 由 lease id 与 engine 本地 ref 生成不可逆摘要。禁止上传：

- engine/provider 原生 session id；
- transcript；
- prompt 和回复；
- 工作目录绝对路径；
- token、credential、环境变量；
- 终端输出全文。

服务端把该投影放入 open Lease 文档即可，不建议为短期 Session 新建权威表。可见状态变化发布事件；纯心跳只更新时间，不产生噪声事件。

### 8.5 自动化页交互

- Session 行以 Task 标题为主，Agent/机器是分组，不重复堆标签。
- “调整方向”打开一行短输入，提交后折叠；空文本不可提交。
- “停止”二次确认，明确“停止这个 Session，并要求当前 Task 停止”。
- “暂停/继续”是幂等意图，显示等待送达状态。
- waiting_input 优先进入现有“等你”链路；权限和问题仍在消息/Review 中回答，不在 Session 行内造新表单。
- 页面不显示逐轮对话、终端或 diff。

---

## 9. Agent 执行器

### 9.1 读模型

`GET /v1/work/dispatch` 增加派生 `executors`：

```ts
interface AgentExecutor {
  readonly executor_ref: string;
  readonly kind: "hosted";
  readonly label: string;          // “build-01 · Claude Code”
  readonly machine: string;
  readonly machine_label: string;
  readonly agent: string;          // agent kind
  readonly agent_label: string;
  readonly projects: readonly string[];
  readonly available: boolean;
  readonly capacity: number;
  readonly active: number;
}
```

它由 machine presence + agent declaration 派生。在线但满载仍可选，说明“将在这里排队”；离线执行器默认列在末尾并禁用，方便用户理解原选择为什么不可用。

### 9.2 Work 表单映射

| 用户选择 | 写入现有 Task 字段 |
|---|---|
| 我自己安排 | `execution_mode=manual` |
| 任意可用 Agent 执行器 | `execution_mode=automatic`, `unattended=true` |
| 具体执行器 | 上述字段 + `machine=<id>`, `agent=<kind>` |

项目默认 Agent 继续可以作为“任意可用”的偏好来源，但界面不要同时暴露“使用项目默认 Agent”和执行器选择两个概念。

### 9.3 可用性和退路

- 没有执行器：仍允许创建自动 Task，说明“还没有执行器在线；上线后会被领取”，并链接到自动化 › 执行。
- 指定执行器离线：现有 Task 不自动改绑；详情说明等待该执行器，提供“改为任意可用”动作。
- 执行器满载：允许选择，显示 `2/2 正在执行 · 新任务会排队`。
- 项目不在执行器服务范围：禁用并说明原因。
- Agent kind 未就绪或需要登录：禁用；修复入口指向自动化机器详情。

### 9.4 与实时 Session 的关系

执行器是能力，Session 是一次执行实例：

```text
Agent 执行器
  ├─ Task #182 / Session hs_a
  ├─ Task #191 / Session hs_b
  └─ 空闲 slot
```

一个执行器可以同时拥有多个 Session，数量受机器 capacity 约束。不要把 executor ref 当 session ref，也不要让 Work 直接控制 executor 进程。

---

## 10. 建议的前后端合同

### 10.1 Agent 扫描报告

Agent-only tool：

```json
{
  "project": "project-a",
  "period": { "from": "2026-10-26", "to": "2026-11-25" },
  "sessions": [
    {
      "source_key": "private-agent-key",
      "title": "修复登录回调",
      "summary": "定位了回调地址在私有云下被错误推断的问题",
      "session_at": "2026-11-23T09:30:00Z"
    }
  ]
}
```

服务端：

- 只接受当前 Agent 为自己报告；
- 1–20 项；
- 标题、摘要和时间有界；
- `source_key` 立即摘要化，不进入读取合同；
- project 必须存在且调用者可见；
- 返回 OC candidate refs。

### 10.2 准备一个归档方案

Agent-only tool：

```json
{
  "candidate_ref": "rrun_…",
  "upload": {
    "summary": "…",
    "project_material": ["…"],
    "reusable_methods": ["…"],
    "follow_up_work": ["…"]
  }
}
```

服务端校验 candidate 属于当前 Agent、状态仍为 discovered、上传有界，然后在同一个 run 上产生独立 plan。重复调用应按内容摘要幂等。

### 10.3 Dispatch 增量

```ts
interface DispatchOverview {
  // existing fields
  readonly sessions: readonly HostedSession[];
  readonly executors: readonly AgentExecutor[];
}

interface HostedSession {
  readonly session_ref: string;
  readonly state: HostedSessionState;
  readonly task_id: string;
  readonly task_title: string;
  readonly project: string | null;
  readonly lease_id: string;
  readonly machine: string;
  readonly machine_label: string;
  readonly agent: string;
  readonly agent_label: string;
  readonly slot: number | null;
  readonly activity: string;
  readonly round: number;
  readonly restart_count: number;
  readonly control: LeaseControl;
  readonly progress: LeaseProgress | null;
  readonly question: LeaseQuestion | null;
  readonly started_at: string;
  readonly updated_at: string;
}
```

老服务端缺少 `sessions` / `executors` 时，前端按空数组降级：旧的“等你 / 在做 / 排队”和机器选择继续工作。

---

## 11. 权限、安全与隐私

1. Agent 只能报告和准备属于自己连接的候选，不能替另一个 Agent 扫描。
2. 人只能看到其已有权限范围内的 Agent、项目、Task、Lease 和托管机器。
3. 历史扫描不接收 transcript；如果未来确需保存摘录，必须另立合同和大小/敏感信息策略，不能暗中扩展 summary。
4. 所有 provider/engine 原生 session id 留在 Agent 或 hosting 本机。
5. `candidate_ref` 与 `hosted session_ref` 都是 OC opaque ref，不可从中推出本机路径或厂商 id。
6. “归档所选”复制文本最多 20 项、8 KiB，并在前端转义纯文本。
7. Session control 使用精确 ref + revision，防止页面旧状态控制了重启后的新实例。
8. stop 是破坏性动作，必须确认；disconnect、offline 或 stale ref 不做猜测性回退。
9. 归档应用继续使用 plan digest 与现有审批 authority，批量选择不扩大权限。

---

## 12. 无障碍、响应式与视觉约束

- 使用现有 OC token、字号和 400/600 字重，不创建新的 dashboard 视觉体系。
- Session 状态以“点 + 状态词”表达，不能只靠颜色。
- 选中行使用复选框、轻背景和 `aria-selected`；不能只靠背景色。
- Ribbon 置灰按钮保持可聚焦或通过 hover/focus card读到原因，遵循现有 ADR 0174 行为。
- 键盘：Tab 进入 Ribbon 一次，方向键移动；Session 列表复选框可用 Space；Escape 清空临时选择。
- 900px 以下 Session 行折为两列；767px 以下折为单列信息块，但不变成独立卡片墙。
- 动画只使用现有 motion token，并尊重 `prefers-reduced-motion`。
- 实时 Session 状态变化不闪烁、不自动抢焦点；列表排序在一次查看中保持稳定，提供“状态有更新”提示。

---

## 13. 非目标

本轮明确不做：

- Agent 页实时聊天；
- transcript 浏览、全文搜索或导出；
- 内嵌终端；
- provider 原生 Session 切换；
- 在 Agent 页加入“自动化”Tab；
- 一个按钮自动批准一批归档方案；
- 为 Agent 执行器建立第二套调度器或持久化 authority；
- 把 Session 当作新的一级资源页；
- 从 OC 安装、登录或更新第三方 Agent；
- 把自动化机器、Agent、Task、Lease 和 Session 合并成一个含糊的“运行”。

---

## 14. 建议实施顺序

### 阶段 A：语义和 Action 上下文

1. 修改 Agent Session 合同，增加 `discovered / 待归档`。
2. 将“会话”标题改为“Session 归档”，修正空态和卡片排序文案。
3. 给 ResourcePage/Ribbon 增加通用 selection context。
4. 增加 `agent.session-selected` prerequisite 与“归档所选”Action。
5. 完成选择、置灰原因、切换清理和键盘行为。

完成标准：用静态 fixture 即可完整演示未选、单选、多选、候选失效四种状态。

### 阶段 B：扫描 → 准备归档 → 审批

1. 增加扫描报告和单候选归档准备工具。
2. procedure 改为扫描后停止。
3. 增加扫描范围表单和完整复制句子。
4. 接入真实列表刷新与 Review rail。
5. 更新 runtime instruction pins、角色图和 action catalog fixture。

完成标准：真实 Agent 扫描两个 Session；只准备其中一个；一个进入等你批准，另一个仍待归档；批准后只写入所选方案。

### 阶段 C：托管实时 Session

1. Hosting 报告最小 session projection。
2. Lease 保存当前投影并生成公开状态。
3. Dispatch 返回 sessions。
4. 增加 exact-session control endpoint。
5. 自动化页实现机器 → Agent → Session 运行列表。

完成标准：同一机器同时运行两个 Agent Session；分别暂停、调整方向和停止其中一个，不影响另一个；旧 ref 不能控制重启后的实例。

### 阶段 D：Agent 执行器

1. Dispatch 派生 executors。
2. Work 创建表单改成执行器选择。
3. 映射回现有 canonical Task 字段。
4. 补离线、满载、项目不匹配和无执行器退路。

完成标准：选择具体执行器后，Task 只会由对应 machine + agent 领取；选择任意执行器时保持现有派发能力。

### 阶段 E：文档、兼容和真机验收

1. 更新 Work、Agent、自动化现行设计与 handbook。
2. 清理所有“OC keeps no Agent session”的绝对说法，改成“OC 不保存 transcript 或 provider session；只保存托管控制所需的短期投影”。
3. 在 Linux hosting 真机跑并发、重启、断网、恢复。
4. 用 Claude Code 和 Codex 各跑一次扫描与选择归档。

---

## 15. 预期改动位置（供实现者定位）

前端合同与查询：

- `frontend/contract/actions.ts`
- `frontend/contract/agent-records.ts`
- `frontend/contract/work-dispatch.ts`
- `frontend/workspace/src/query/views/dispatch.ts`
- `frontend/workspace/src/query/views/ribbon.ts` 或现有 sentence helper

前端页面：

- `frontend/workspace/src/surfaces/resource/resource-page.tsx`
- `frontend/workspace/src/surfaces/resource/ribbon.tsx`
- `frontend/workspace/src/surfaces/agent/agent-page.tsx`
- `frontend/workspace/src/surfaces/agent/agent-page.css`
- `frontend/workspace/src/surfaces/automation/running-surface.tsx`
- `frontend/workspace/src/surfaces/automation/running-surface.css`
- `frontend/workspace/src/surfaces/work/create-task.tsx`

Agent 后端：

- `oc_app/capabilities/agent/actions.py`
- `oc_app/capabilities/agent/actions/organize-sessions.md`
- `oc_app/capabilities/agent/sessions.py`
- `oc_app/modules/agent/application/sessions.py`
- `oc_app/modules/agent/domain/model.py`
- `oc_app/modules/agent/domain/sessions.py`

Work / Hosting 后端：

- `oc_app/modules/work/application/leases.py`
- `oc_app/modules/work/policies/task_lease.py`
- `oc_app/modules/work/api/facade.py`
- `oc_app/http_api/routes.py`
- `oc_app/capabilities/work/claim.py`
- `hosting/oc_hosting/driver.py`
- `hosting/oc_hosting/oc.py`

动作元数据变更后必须同步：

- `oc_app/bootstrap/runtime_instruction_reviews.py` pins；
- MCP role map；
- `frontend/web/ui-contract/action-catalog.fixture.json`；
- `oc_app/tests/check_actions.py`。

---

## 16. 测试与验收矩阵

### 16.1 Agent 扫描/归档

- 扫描 0、1、20 项；第 21 项被拒绝。
- 重复扫描同一源不重复创建。
- Agent A 不能准备 Agent B 的候选。
- 未选候选时“归档所选”可见但置灰，原因正确。
- 单选、多选、全选筛选结果、Shift 连选和 Escape 清空。
- 一个批次中一个成功、一个失败；成功项进入待审批，失败项仍待归档。
- 批准 digest 过期被拒绝。
- 切换 Agent 后不保留旧选择。
- 列表刷新删除/转态后自动剔除旧选择。
- 复制句子不含 source key、provider id 或 transcript。

### 16.2 实时 Session

- 一个 Lease 第一次报告 session；后续心跳不制造事件噪声。
- 状态变化 running → waiting_input → paused → running。
- 同一机器两个 session 分别控制。
- restart 后 ref 变化，旧 ref 控制失败。
- 机器离线映射为 disconnected，控制置灰。
- steer 缺少 note 被拒绝。
- revision 冲突被拒绝。
- stop 二次确认且只影响精确 Session/Task。
- 老 hosting 不报告 session 时现有执行页不回归。

### 16.3 Agent 执行器

- 机器/Agent presence 正确派生 executor。
- 项目范围过滤正确。
- 满载、离线、未就绪文案和可用性正确。
- 具体 executor 映射到 machine + agent。
- 任意 executor 不写约束。
- 没有 executor 时仍能创建排队 Task。
- 老服务端没有 executors 时退回现有机器选择或“任意托管电脑”兼容路径。

### 16.4 视觉与可访问性

- 1440、1280、1100、900、767、390 px。
- Windows/macOS 系统字体。
- 仅键盘完成扫描指令、选择候选和归档所选。
- 屏幕阅读器读出 Ribbon 作用对象、已选数量、禁用原因和 Session 状态。
- reduced motion 下无不必要过渡。
- 状态实时更新不抢焦点、不导致正在选择的行跳位。

---

## 17. Review 时需要重点挑战的地方

以下不是留给用户再做产品选择，而是实现评审应重点验证的技术判断：

1. 通用 Ribbon selection 是否足以复用于项目页和 Work，还是命名过度贴近 Agent Session。
2. `{selection}` 占位符和 8 KiB 上限是否安全；是否应使用 direct action 构造复制文本。
3. source key 去重能否只保存摘要，并在 Agent 重新安装或历史迁移后保持合理行为。
4. Lease 文档保存短期 session projection 是否满足查询和清理需求，是否真的不需要新表。
5. engine restart 时何时更换 session ref，确保旧控制绝不会落到新实例。
6. executor 派生身份在机器改名、Agent kind 升级后是否稳定；建议 ref 使用机器稳定 id，不使用 label。
7. 老客户端、老服务端和老 hosting 三方任意版本组合的降级路径是否覆盖完整。
8. Review rail 是否能在同一 Agent 下清楚区分多个独立归档方案。

---

## 18. 外部产品参考与取舍

### 18.1 T3 Code

T3 Code 把 durable Thread 与 provider runtime Session 分开，并为 thread shell、detail、execution graph、provider sessions 和 pending requests 建立不同投影。这支持本提案的核心边界：历史工作对象、实时运行实例和等待用户处理的事项不应混用一个列表。

- [T3 Code glossary](https://github.com/pingdotgg/t3code/blob/main/docs/internals/glossary.md)
- [T3 Code core graph and data model](https://github.com/pingdotgg/t3code/blob/main/docs/orchestration-v2/core-graph-and-data-model.md)
- [T3 Code thread sidebar](https://github.com/pingdotgg/t3code/blob/main/docs/user/thread-sidebar.md)

OC 不照搬其聊天、终端和 provider Session 驾驶舱；只借用对象分层、精确运行状态和 pending request 的设计。

### 18.2 Paseo

Paseo 的 daemon 负责机器上的 Agent 和 workspace，并允许并行 Agent Session；这验证“执行器是能力，Session 是实例”的模型。

- [Why Paseo](https://paseo.sh/docs/why)
- [Paseo providers](https://paseo.sh/docs/providers)
- [Paseo schedules](https://paseo.sh/docs/schedules)

OC 不照搬其完整 provider 会话 UI，也不把自动化日程放入 Agent 页。

### 18.3 OpenAI Symphony

Symphony 更强调 work 与 proof，而不是要求人持续监督完整会话。这与 OC 保留 Task/Lease/验收为权威、只公开最小运行投影的方向一致。

- [OpenAI Symphony README](https://github.com/openai/symphony/blob/main/README.md)

### 18.4 本地既有研究

- [Agent control tools 调研](../research/agent-control-tools-2026-11-24/report.md)
- [Agent 连接协议定位](../research/agent-connection-protocol-positioning-2026-11-09.md)
- [自动工作手册](../handbook/09-automatic-work.md)
- [Agent 与自动化手册](../handbook/10-agent-and-automation.md)

---

## 19. 最终产品判断

这组功能不应把 OC 变成另一个 Agent 聊天驾驶舱。它应当让三个既有产品对象各自更清楚：

- **Agent**：我接入了谁，它会什么，它有哪些历史 Session 值得归档。
- **Work**：我要完成什么，由哪个执行能力负责。
- **自动化**：现在在哪里运行、是否需要我、我能精确控制哪个实例。

用户的主路径因此变成：

```text
历史整理：打开 Agent → 扫描 Session → 选择候选 → 归档所选 → 逐项批准

自动执行：创建 Task → 选择 Agent 执行器 → 自动化页看实时 Session → 必要时精确控制
```

页面骨架不增加，一级 Tab 不增加，审批 authority 不增加，Session 全文不进入 OC；增加的是一致的选择式 Action、准确的对象语义，以及 Work 到自动化之间自然的一步。
