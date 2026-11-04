---
doc: detailed-design
title: "Agent Center 收敛：统一运行、连接、知识同步与自动化"
status: approved
owner: architect
summary: "一级 Agent 替换工作台；运行中心、Agent 与连接、知识同步、自动化构成四个内部视角，机器作为 Agent 的共享运行位置，执行现场作为下钻对象。"
last_reconciled: "2026-11-05"
design_refs: [cockpit, runtime, hands, automation, account, navigation]
---

# Agent Center 收敛详细设计与实施计划

> 2026-11-05 复核：本设计已基于 `origin/master@e90a5ed8` 与 Agent Center 基线实现重审。最新 master
> 同时包含 Contexture 动态 Node Graph 研究、Console / Workspace 身份壳层统一和匿名账户探测静默修复；这些
> 变更不改变本页的信息架构裁决。当前实现已补齐“知识同步”及其独立 `oc.agent-knowledge/1` 合同，Agent Center
> 现由四个二级 Tab 组成，并继承最新 Workspace 产品词汇。

## 1. 目标与裁决

本次只调整原「工作台」产品域，不重排其他一级导航。一级「Agent」替换一级「工作台」；「运行中心」
保留为 Agent 内部默认 Tab。所有 Agent、机器连接、执行现场与 Project 自动执行管理都从 Agent 域进入。

```text
一级 Agent
├─ 运行中心        默认；全部实时工作现场
├─ Agent 与连接    Agent 清单、运行位置、接入、可用性与诊断
├─ 知识同步        Session/Agent/上传来源、Coverage、精确计划与持续 Binding
└─ 自动化          Project 自动执行与 Agent 定时任务
```

执行现场是从运行中心或关联 Task 进入的对象详情，不占导航位置。系统、Project、Team 与待处理可以显示
Agent 关联事实，但不再提供 Agent 管理写操作。

机器在产品心智上从属于 Agent，统一称为「运行位置」。数据上 Machine 仍是共享资源：同一 Machine 可以
承载多个 Agent，删除或停用共享 Machine 时必须列出受影响 Agent，不能把 Machine 物理复制为 Agent 子对象。

## 2. 非目标

- 不重排「消息、聊天、空间、系统」等其他一级导航；一级「自动化」按本设计收进 Agent。
- 不改变 Omnigent 对 Agent、Host、Harness、Session 生命周期的 Provider authority。
- 不把 ACP 提升为 OC 总编排协议，也不在本次重写 ACP executor。
- 不改变 Project、Team、Task、Schedule 与 Reconciliation 的领域 authority。
- 知识同步的领域、接口和执行细节由独立设计与实施计划裁决；本文只拥有其 Agent Center 导航位置。
- 不删除兼容 API；先迁移产品入口，待真实客户端与旧深链观察完成后再退役。
- 不在第一轮重写 Omnigent 嵌入式执行现场；它仍是 Agent 域内的 Provider boundary。

## 3. 用户词汇

| 内部对象 | 默认产品词汇 | 出现位置 |
|---|---|---|
| Agent | Agent | 一级域、清单、选择器 |
| Session | 工作现场 | 运行中心、Task 关联 |
| Machine / Host | 运行位置 | Agent 详情与接入流程 |
| Runner | 不直接展示 | 自动执行内部解析 |
| Harness | 不直接展示 | 诊断展开项 |
| Provider / Omnigent | Agent 运行服务 | 故障与高级诊断 |
| elicitation | 需要你处理 | 运行中心 |

用户动作统一使用「接入 Agent」「开始工作」「进入现场」「重新连接」「启用自动执行」。不得重新引入
「新建执行位」「Agent 引用」「Host」「Harness」等运维词汇。

## 4. 页面结构

### 4.1 运行中心（默认）

保留现有运行中心已经验证的四组工作：需要接管、正在协作、可以继续、最近完成。人工与自动现场在同一
列表中，以来源标签区分；筛选仍可使用 Agent、运行位置、Workspace 与 Project。

页面只提供：刷新、开始新工作、进入现场、查看 Task、结束现场。自动执行配置不在此处展开。

```text
Agent / 运行中心                                  [刷新] [开始新工作]

需要你处理
  等待范围确认      Pi · Beijing                 [进入现场]
正在协作
  修复认证回归      Codex · Singapore 2          [进入现场] [Task #305]
可以继续
  ...
```

### 4.2 Agent 与连接

默认以 Agent 聚合，而不是以 Machine 聚合。每个 Agent 行显示整体可用性、可用运行位置数量、当前现场数，
以及唯一的下一步操作。展开后才显示运行位置详情。

```text
Agent 与连接                                                [接入 Agent]

Codex        1 个位置可用 · 1 个工作现场                    [开始工作]
  Singapore 2     需要登录                                  [查看方法]
  Beijing         可用                                      [诊断]

Pi           2 个位置可用 · 空闲                            [开始工作]
```

Agent 聚合来源：

1. Provider Agent inventory 提供稳定 Agent ref、名称和 harness；
2. Host readiness 的 check.harness 把 Agent 能力映射到运行位置；
3. Account admission 提供 Machine 是否属于当前账号；
4. Session inventory 提供 Agent 的当前工作数量和状态；
5. Agent 无 Provider inventory 行但有 readiness observation 时仍可显示为「已发现」，不能丢失。

「接入 Agent」复用现有原生 Agent 接入、一次性账号确认与手动命令 fallback。原「接入新机器」改为
Agent 语义；Machine 只在步骤中作为接入后的运行位置出现。

### 4.3 自动化

自动化是 Agent 的从属能力，不再是一级产品概念。页面包含两个紧邻的工作区：

1. Project 自动执行：每个 Project 只显示默认 Agent、是否开启、当前是否可用；
2. Agent 定时任务：迁入原一级自动化的 Resident Schedule、下一班次和运行记录。

Runner 是实现细节；已有 Runner 继续承载写入，但 UI 不再允许创建裸 Runner，也不显示混合资源表。

```text
algorithm_practice     Codex · Singapore 2      已开启
one-creator            尚未选择 Agent            [设置]
```

选择 Agent 时，后台仍解析到满足 Project 固定 Workspace/Machine 的 enabled Runner。若没有可选项，显示
「这个运行位置还没有可用于自动执行的 Agent」，并深链到「Agent 与连接」。

自动现场的详情仍在运行中心，自动执行页只展示 Project 路由和状态摘要，避免两份 Session 列表。
Project 中的自动化材料可以保留定义与只读 readiness，但所有配置按钮和“全局运行配置”统一深链到
Agent → 自动化，并带 Project 定位。原一级自动化 URL 迁移到本页的 Agent 定时任务区。

### 4.4 执行现场

执行现场路由属于 Agent 域，但不出现在导航。它保留 Project、Task、来源和返回位置；默认返回运行中心。
Provider iframe、SSO handoff、外部浏览器 fallback 与权限检查保持现有安全边界。

## 5. 视觉与交互方向

本次延续 OC 既有工业控制台视觉，而不是另造一套 Agent 品牌：

- Canvas `#f3f6f8`：全局背景；
- Instrument `#ffffff`：现场、Agent 和 Project 行；
- Graphite `#18242d`：主要文字与操作；
- Trace `#087985`：选中项、主要动作和数据流；
- Attention `#9a5a00`：等待用户与需要登录；
- Critical `#b4232d`：运行失败与连接失效。

显示字体沿用系统中文无衬线，状态/ref 使用 IBM Plex Mono fallback。唯一的识别性元素是每个 Agent 行左侧
贯穿其运行位置的状态轨道：它表达「一个 Agent，多个运行位置」，不是装饰。没有额外渐变、插画或环境动效。

桌面使用单列清单与右侧/下方详情；移动端折叠成卡片，所有主要操作至少 44px，键盘 focus、forced colors
和 reduced motion 继承现有质量门禁。

## 6. 路由与兼容

新 canonical route：

```text
/cockpit?v=agent                                      运行中心
/cockpit?v=agent&agent_view=connections               Agent 与连接
/cockpit?v=agent&agent_view=automation                自动化（Project 自动执行）
/cockpit?v=agent&agent_view=automation&automation_view=schedules
                                                自动化（Agent 定时任务）
/cockpit?v=agent&agent_view=execution&session=<ref>   执行现场
```

兼容迁移：

| 旧路由 | 新路由 |
|---|---|
| `v=workbench` | `v=agent` |
| `v=workbench&runtime_view=schedules` | `v=agent&agent_view=automation` |
| `v=workbench&runtime_view=resources` | `v=agent&agent_view=connections` |
| `v=workbench&workbench=execution` | `v=agent&agent_view=execution` |
| `v=automation` | `v=agent&agent_view=automation&automation_view=schedules` |
| `v=onboarding`（旧默认 machines） | `v=agent&agent_view=connections` |
| `v=onboarding&connection_view=add` | `v=agent&agent_view=connections` |

系统 canonical 默认改为 `v=onboarding&connection_view=programs`，保留程序访问、外部工具与成员权限。
`system=health&health_view=connections` 在第一轮保留为高级只读诊断；Agent 详情深链到它，不复制诊断事实。

旧路由由 frontend-core canonicalizer 做 replace migration，不依赖组件内 effect，浏览器历史不留下重复页。

## 7. 后端聚合合同

新增 Panel BFF `GET /api/agent-center`，作为 Web 的唯一 Agent Center 读入口：

```json
{
  "schema_version": "oc.agent-center/1",
  "observed_at": "...",
  "runtime": { "schema_version": "oc.runtime-center/3" },
  "connections": { "schema_version": "oc.runtime-onboarding/1" }
}
```

BFF 组合：

- OC App `/v1/runtime-center`：Project policy、Runner 解析、Agent/Host/Session inventory；
- OC App `/v1/hands/onboarding`：Host readiness；
- Account API `/v1/account/hands`：当前账号 admitted Machine；
- `/v1/hands/agent-adapters`：可接入 Agent 目录与 fallback 命令。

组合规则：

1. Runtime Center 失败时返回 503，不能伪装成空 Agent；
2. Account admission 失败时 `machines=null`，不能伪装成没有机器；
3. Provider onboarding 失败时返回 unavailable connection observation，同时仍可显示 Runtime Center 中可读部分；
4. `observed_at` 取各来源最新观测的最大值，只用于显示；每个嵌套 source 保留自己的 freshness；
5. Session pagination 沿用 runtime cursor；connection inventory 每页重复返回，保持响应自包含且规模受既有上限保护；
6. mutation 暂沿用 `/api/runtime/*` 与 `/api/projects/*/automation`，避免为了页面改名复制写合同。

保留 `/api/runtime-center`、`/api/runtime/onboarding` 与 `/api/runtime/connection-setup` 作为兼容读接口；新 Web 不再
调用它们。待移动端、安装向导和外部客户端证明确认后再单独裁决退役。

## 8. 存量归并与删除

| 存量 | 处理 |
|---|---|
| 一级「工作台」 | 替换为一级「Agent」 |
| 一级「自动化」 | 删除；迁入 Agent → 自动化 → Agent 定时任务 |
| 工作台 → 运行中心 | 保留为 Agent 默认 Tab |
| 工作台 → 执行现场 | 从导航删除，保留对象路由 |
| 运行中心「全部现场」 | 成为「运行中心」内容 |
| 运行中心「自动化现场」 | Session 归运行中心；Project 配置归自动执行 |
| 运行中心「运行配置」 | 删除混合资源表和裸 Runner 创建 |
| 系统「机器与 Agent」 | 迁入 Agent 与连接后删除 |
| 系统「接入新机器」 | 改为 Agent 与连接中的「接入 Agent」后删除 |
| 系统连接诊断 | 第一轮保留只读高级诊断 |
| Project 自动执行 readiness | 保留只读事实；修改深链 Agent/自动执行 |
| Team Agent/Role 关联 | 保留只读事实；不管理连接 |

## 9. 实施阶段与 Gate

### P0：设计冻结

- 本文通过；明确路由、BFF 合同、页面职责和删除清单。
- Gate：不再用「Agent Center 是否等于运行中心」作为未决问题。

### P1：后端读模型

- 新增 `AgentCenterPage` contract；
- Panel 新增 `/api/agent-center` 聚合；
- 保留旧接口；增加正常、Provider 降级、Account 不可读测试。
- Gate：Agent Center 一次请求同时得到 runtime 与 connection truth，失败不伪装为空。

### P2：路由与一级导航

- `workbench` domain 改为 `agent`；
- 新 surface id：`agent.runtime`、`agent.connections`、`agent.automation.projects`、`agent.automation.schedules`、`agent.execution`；
- canonicalizer 迁移旧工作台和旧机器入口；
- canonicalizer 将旧一级自动化迁入 Agent；删除自动化一级项和执行现场导航项。
- Gate：旧深链 replace 到新 canonical URL，浏览器返回行为稳定。

### P3：三个内部视角

- 运行中心迁移现有 Session 工作面；
- 新建 Agent-first 连接清单与接入流程；
- 自动化合并 Project 路由设置与 Resident 定时任务；
- 删除 RuntimeTable、ResourceDetail、CreateRunner 等用户面。
- Gate：Agent、Machine、Session、Project automation 的所有写入口只存在于 Agent 域。

### P4：系统清理

- 系统接入页删除 Machine/Agent 与 add tabs；
- 系统默认进入程序访问；
- 更新所有站内深链、handbook、空态和错误文案。
- Gate：全仓 UI 搜索不再出现“前往工作台”“系统 → 机器与 Agent”。

### P5：质量与真实回归

- route/core、UI contract、a11y、layout、Panel 单元测试；
- TypeScript build、lint、CSS token gate；
- 真实 runtime smoke 在可用环境执行；不可用时明确记录未验证项。
- Gate：桌面与移动响应、键盘、旧深链、Provider SSO return、Project/Today 返回路径全部通过。

## 10. 回滚

路由 canonicalizer 与旧 BFF 接口是第一轮回滚缝。若新 Agent 聚合页出现阻断，可临时把一级 Agent 的 href
指向兼容 `/api/runtime-center` 页面，而无需回退后端 authority 或恢复系统中的重复写入口。任何回滚都不得
让新旧两个页面同时可写 Agent connection 或 Project automation。

## 11. 与 Source Reconciliation 的关系

ADR 0148 与其实施计划的 Reconciliation owner、Coverage、Binding 和 receipt 裁决保持不变；本次 Agent Center
收敛不新增其导航、合同或写入口。未来若 Reconciliation 进入 Agent，必须复用唯一写链并另行通过信息架构评审，
不能让本轮三个核心视角再次膨胀。

详细任务拆解、迁移顺序和验证 Gate 见
[`agent-source-reconciliation-implementation-plan.md`](./agent-source-reconciliation-implementation-plan.md)。
