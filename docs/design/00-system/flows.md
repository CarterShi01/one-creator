---
doc: design
title: "用户旅程到业务终态"
status: current
summary: "项目材料、交互式 Agent 和租约工作都经相同 owner API；Agent 自主执行，OC 负责授权、依赖、问答、控制意图和证据终态。"
canon_ref: system
last_reconciled: "2026-11-12"
owns: [end-to-end-flows]
---

# 用户旅程到业务终态

术语索引：[Project](../glossary.md#project)。

术语索引：[Root Task](../glossary.md#root-task)、[Task DAG](../glossary.md#task-dag)、
[Task Context](../glossary.md#task-context)、[Task Lease](../glossary.md#task-lease)、
[Hand](../glossary.md#hand)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[principal](../glossary.md#principal)、
[Contexture](../glossary.md#contexture)、[Host](../glossary.md#host)、
[Module API](../glossary.md#module-api)、[owner Module](../glossary.md#owner-module)、
[Skill](../glossary.md#skill)、[Resource](../glossary.md#resource)。

## 1. 建立 Project 与可用上下文

新建 Project 交给 Agent，经 Project 自有动作和公开 API 完成；共享界面用于组织项目与维护已有材料，
不提供独立新建文本表单。HTTP/MCP 先绑定身份，再交给 Project 公开 API 校验权限、revision 与路径政策；
刷新后从该 owner 重新读到结果才算持久完成。需要真实工作目录时，
先取得 Binding 及可用目录现场，不能把一个目录字符串当作授权。

目标与长期材料进入 Project 上下文；工作中的 Task Context 由 Work 控制。工作产出可以经显式受治理操作
进入长期材料，但不会因 Task 完成就自动取得长期信任。用户步骤见
[Project](../../handbook/04-project.md)和[信息与知识](../../handbook/11-information-and-knowledge.md)。

## 2. 在外部 Agent 中交互

用户在自己的 Agent 中接入 Runtime MCP。Host 验证凭据并建立 principal；Contexture 按披露树给出 Role、
Skill、Tool 和 Resource。Agent 按当前意图逐层打开所需部分，再调用 owner Module API。

Agent 的聊天、终端、文件操作、模型选择与工具执行留在外部。OC 保存被授权的业务变更，而不是整个会话。
需要做已有 Task 时，Agent 按身份领取租约；从该时刻起，与自动领取走同一工作合同。参见
[交互式工作](../../handbook/08-interactive-work.md)与[MCP](../30-interfaces/mcp.md)。

## 3. 计划、领取、问答与完成

1. 人或 Agent 预览 Task DAG，再创建全部节点、依赖和材料；Root 是最后的集成与验收汇点。
2. 只有满足依赖、状态、发布与资格条件的 automatic Task 可领取；OC 用 Message 提醒人有工作可领。
3. Agent 声明其服务范围，在人让它去领（或作为 OC 自动驾驶）时选择/领取 Task，获得只返回一次的租约令牌及工作上下文。
4. 持有者按规定汇报、续约并读取人的 continue、pause、wait、stop 指令；需要决定时提出问题并等待人的回答。
5. Agent 经规定的 publication 提交 findings 与 acceptance 等证据，再请求 Work 验证并完成；没有有效租约
   或不满足证据合同不能靠直接写 done 绕过。
6. 到期未续的工作按规则回收并重新开放，连续过期会阻塞；人的恢复操作与租约时间线均属于 Work。

OC App 运行的是这些确定性业务规则，不是 Agent 的任务执行。Message 是否送达、Agent 是否开始、工作是否真正
完成是三个不同事实。停止请求也不是操作系统级强杀。详细门槛和默认期限只在
[Work](../20-modules/work.md)维护，用户操作见[自动工作](../../handbook/09-automatic-work.md)。

## 4. 自动化与观测

外部 Agent 可以上报自己拥有的自动化定义和运行记录。OC App 展示这些记录，但不创建 Agent cron，不因记录
存在就代替 Agent 调用工具。缺少外部 Agent 注册、资格、有效凭据或必要传输配置时，页面必须呈现不可用/
待接入，而不是成功状态。当前可完成的观察与恢复见
[Agent 与自动化](../../handbook/10-agent-and-automation.md)和[故障恢复](../../handbook/13-recovery.md)。

独立可选 Autopilot 在本机驱动 Agent 会话与 schedules；它不是上述服务端记录接口的自动执行模式，也不由
默认原生实例启动。它的配置、运行和恢复边界见[运行时](../40-runtime/runtime.md)。

代码锚点：`oc_app/modules/work/application/service.py:1`、
`oc_app/modules/work/application/leases.py:1`、`oc_app/modules/work/policies/task_lease.py:1`、
`oc_app/hosts/service/dispatch_sweeper.py:1`、`oc_app/modules/automation/reports/application/service.py:1`。
