---
id: "0171"
title: "自动化分两条线：托管经 ACP 驾驶本机 Agent，中控经 MCP 自己来取；定时是 OC 里的数据，只在有人来取时结算"
status: accepted
date: 2026-11-24
decision: "托管与中控是两种模式。托管：OC 应用里的托管组件在用户电脑上经 Agent Client Protocol（ACP v1，stdio）启动并驾驶已安装、已登录的编码 Agent，Omnigent 整体删除；组件随桌面客户端安装包发布，三个桌面系统都带。中控：用户自己的常驻 Agent 经同一条 MCP 连接加 OAuth 连进来，自己定时签到；接入收成一句话加一次浏览器同意，同意页上选 Agent 种类和「干活 / 当我的中控」。定时成为 OC 里的一份数据，OC 不为它设计时器，只在托管电脑领任务、中控签到、本人打开 OC 这三个已有请求里结算到点的格子。托管会话的权限确认作为一条消息由本人回答。租约侧的 resident 改名 hosted，autopilot/ 改名 hosting/，不留别名。"
why: "所有者 2026-11-24 发现过去把两件事混成了一件：借 Omnigent 是为了「反向驾驶别的 Agent」，而中控是「Agent 自己连进来」。调研 T3 Code、Paseo 与 ACP 生态后确认：驾驶本机 Agent 的行业标准是 ACP（约 50 个 Agent，T3 Code 与 Paseo 都用它覆盖长尾）；常驻 Agent 连进中枢，业界没有比 MCP 拉取更通用的做法。Omnigent 是私有接口、alpha、只在 Linux 构建，Windows 与 Mac 上托管不可用。所有者要求操作统一且傻瓜、支持尽可能多的 Agent、好扩展、符合行业标准。"
deciders: [founder, architect]
tags: [automation, hosting, router, acp, mcp, schedules]
project: "one-creator"
depends_on: ["0161", "0164", "0166", "0168"]
related_to: ["0163", "0169"]
design_refs: ["20-modules/automation"]
supersedes: null
superseded_by: null
---

# 0171. 自动化分两条线

设计：[`docs/briefs/automation-two-lines-design.md`](../briefs/automation-two-lines-design.md)（概要）、
[`docs/briefs/automation-two-lines-detailed-design.md`](../briefs/automation-two-lines-detailed-design.md)（规格）；
真实 Agent 验证：[`docs/briefs/automation-two-lines-step0-handoff.md`](../briefs/automation-two-lines-step0-handoff.md)；
调研：[`docs/research/agent-control-tools-2026-11-24/report.md`](../research/agent-control-tools-2026-11-24/report.md)。

## 决策

1. **托管经 ACP 驾驶。** 托管组件的引擎换成 ACP v1 over stdio 的客户端（标准库实现，消息形状集中在一个模块），
   一个会话一个 Agent 子进程；Claude 与 Codex 走官方适配器，其余走各自 CLI 的 ACP 模式。Omnigent 及其补丁、
   打包、Codex 专用参数全部删除，不并存。OC 服务端没有任何 ACP 代码。
2. **一份 Agent 目录。** `hands/adapters/directory.json` 同时给出托管的启动方式、接入 OC 的命令、能否当中控与它的定时配方；
   页面只渲染声明的字段，不按厂商名分支。原来四处写死的名单删除。
3. **托管随客户端发布。** 三个桌面系统的正式构建必须带托管组件、两个适配器和目录；点「开启托管」时不下载、不安装任何东西。
   无桌面的服务器仍用一次性命令安装同一个组件。
4. **中控经 MCP 自己来。** 接入是一句话加一次同意：复制那句话时记下意向，同意页上选 Agent 种类和角色，
   选「当我的中控」即设席位；登记那一步删除。那句话里写明「每 5 分钟回来签到」。席位记录最近几次签到并算出间隔，
   健康状态多一个「来得慢」。中控值守时非紧急消息的浏览器推送延后 10 分钟，没人处理才推。
5. **定时是 OC 里的数据。** 新表 `automation_schedule` 与 `automation_schedule_run`；四种时间（每天、每周、每隔、一次），
   每隔不短于 15 分钟。OC 不设计时器：到点的格子在托管电脑的 `next-task`、中控的 `check-in`、本人的 `GET /v1/attention`
   里结算，各自幂等；更早漏掉的格子记为错过，不补跑。默认到点直接建一个托管任务，可改成先问我（一条消息）。
   中控用 `set-schedule` 改定时必须带用户原话。托管组件自己的本地定时删除。
6. **权限确认进消息。** `work/claim/ask-human` 加 `kind="permission"` 与 `tool`；答案只能是 `allow_once`、`allow_always`、`reject`。
   托管电脑按本机三档设置（每次都问 / 改项目里的文件不问 / 都不问）决定问不问人。OC 只展示那一个问题，不展示会话。
7. **改名。** 租约的 `wake="resident"` 改为 `hosted`；`autopilot/`、`oc-autopilot` 改为 `hosting/`、`oc-hosting`；
   登记路由改为 `/v1/account/hosting/*`；界面上的任务模式名「自动驾驶」改为「托管」。都不留别名：现有数据都是测试数据。

8. **Claude 的接法与主流开源一致（2026-11-25 补充）。** 与 T3 Code、Paseo 相同：经 Agent SDK 的适配器驾驶用户本机已登录的 `claude`，
   用量计入用户自己的套餐，不要求 API key。条款上的不确定性已知，所有者选择与业界主流做法保持一致。

## 修改的规则

- 2026-11-10 的「自动化不属于 OC，OC 只记录」改为：OC 不运行、不触发 Agent 那边的自动化；
  用户自己的定时可以存在 OC 里，但只在别人来取的请求里结算，OC 不为它设计时器。
- ADR 0164 的「普通 Agent 不自我唤醒」不变；中控仍是唯一被要求自己定时回来的连接，现在把这一点写进了接入那句话和接入合同的 `router` 一节。
- ADR 0161 的「中控值守时推送照常立即发出」改为第 4 条的延后推送。

## 后果

- Windows 与 Mac 上的托管从「不可用」变成可做，前提是第 0 步验证通过（见交接）。
- 新增 MCP 工具 `automation/router/schedules`、`set-schedule`、`start-schedule`，Runtime MCP 253 个节点、116 个工具；
  人用的 HTTP 路由增加 8 条。迁移尾追加 `automation.v2`（只建新表）。
- 未验证：没有任何一处在真实 Agent、真实 Electron 或 Windows 与 Mac 上运行过；ACP 消息形状与各 Agent 的启动命令
  标为待第 0 步，以第 0 步报告为准修正。
