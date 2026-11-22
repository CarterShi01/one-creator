---
id: "0168"
title: "Agent 只经 OAuth 接入并可按 client 断开；OC 不调用模型；系统页签只有文件、设置、诊断"
status: accepted
date: 2026-11-22
decision: "第二轮（由内而外）收口：Agent 只经 MCP OAuth 接入，页面不再签发 hand 凭据，「程序访问」并进 Agent › 接入新 Agent 的「已允许」；一个 OAuth Agent 可以按 client 单独断开与改名，断开作废该 client 在本人名下的访问与刷新令牌并删除它的在场记录；接入说明只有服务端 setup 合同一个来源。退出登录按会话令牌 id 记入撤销表，不改账号代数；匿名的 /admission 删除。常驻上报的「外部连接」一类整体删除，Agent 连着什么写在自述里。OC 自己不调用模型：信息事件的 enrich 与视觉模型抽取删除。系统页签收成文件、设置、诊断三项，地址 v=system，基础设施、外部工具、信息集成三页连同后端删除，旧地址跳转。桌面客户端升级核对的持久表继续不删表、不删行。"
why: "第一轮把四个资源换成数据 + 动作之后，后端与连接仍有多套口径：Agent 凭据 hand 与 oauth_mcp 并存且只能整体撤销，接入说明三四份，名册显示 client id；退出登录不让已复制的令牌失效，匿名接口泄露凭据哈希；信息事件仍调用 OC 自配的模型，违反「OC 没有模型」；系统页签按内部模块组织，几页在默认安装里恒空。产品负责人 2026-11-22 定了第二轮范围：不动自动化页签及其后端、多成员体系和持久表，其余按核实结果收口。"
deciders: [founder, architect]
tags: [agent, connection, identity, security, system, simplification]
project: "one-creator"
depends_on: ["0167"]
related_to: ["0162", "0163", "0166"]
design_refs: ["10-application/security", "10-application/capabilities", "20-modules/governance", "20-modules/information", "20-modules/portfolio", "20-modules/work", "30-interfaces/cockpit", "30-interfaces/http"]
supersedes: null
superseded_by: null
---

# 0168. Agent 只经 OAuth 接入；OC 不调用模型；系统页签三项

延续 [0167](0167-data-and-actions-are-the-one-abstraction.md)：数据 + 动作仍是唯一抽象，本轮新出现的页面操作
（项目暂停/继续、任务「换到当前版本」、Agent「改名」「断开」、成员上的「给它沉淀能力」）都登记成动作。
设计稿见 `docs/briefs/data-action-round2-design.md`（开头有「实施结果」），交接见 `docs/briefs/data-action-round2-handoff.md`。

## 决策

1. **Agent 只经 OAuth。** 接入一个 Agent = 这个 OC 的 MCP 地址 + 一次浏览器同意（[0163](0163-connecting-an-agent-is-one-mcp-connection.md)）。
   页面不再签发 `hand`；`hand` 只留给托管电脑（[0166](0166-hosting-agents-is-part-of-the-oc-application.md)）和更早签发、仍有效的旧凭据，
   后者在「已允许」里可以撤销。Agent 的稳定身份是 OAuth client id，名册、计数、客户端引导都从同一份名单派生。
2. **按 client 断开与改名。** 断开作废该 client 在本人名下的全部访问与刷新令牌；没有其他人持有时把 client 置为 `revoked`；
   同时删除它在工作租约里的在场记录。改名写 client 的显示名（存于已有的 `extra` 字段，不加列）。其他 Agent 不受影响。
3. **接入说明一个来源。** 服务端 setup 合同（`oc.agent-setup/3`，公开 `/api/setup`，登录后 `GET /v1/distribution/setup`）
   给出每种 Agent 的命令行与那句话；工作台、客户端连接页、网页设备设置页只渲染。
4. **会话与匿名面。** 退出登录把这次会话令牌的 id 记入 `oc_account_session_revocation`（到期清理），校验时拒绝；
   不改账号代数，因此不会把这个人的 Agent 一起踢掉。匿名的 `/admission` 删除。会话代数 Tool 查别人要 `account.manage`。
5. **OC 不调用模型。** 信息事件的 `enrich`、材料抽取器与其配置删除；`enriched` 阶段值只为旧事件保留。
   信息事件管线其余部分给消息供料，属自动化，不变。
6. **「外部连接」上报删除。** Agent 连着什么写在它的自述里（`agent/inventory`）；`resident/connections` 的 Role、Skill、Tool、
   路由与上报种类 `connection` 删除（表的 CHECK 约束不改，旧行不读）。Provider、定时定义与运行的上报保留，喂自动化 › 定时。
7. **系统页签三项。** 文件、设置（成员与权限、访问地址、版本更新）、诊断（健康、架构），地址 `v=system`；
   基础设施（机器声明与 Operations 目录）、外部工具（网关连接器与部署单元）、信息集成三页连同后端删除；
   `v=onboarding` 的各个旧地址跳到最近的新位置。
8. **持久表规则延续。** 桌面客户端升级核对的表（`windows-apply-update.ps1` 的 `$script:DurableTables`，另两份脚本相同）
   不删表、迁移里不删行；只允许不减行数的写入（本轮：`project.v3` 改写项目旧字段）。
9. **范围外不动。** 自动化页签及其后端、多成员体系（只修其中真缺陷）不变；改 ADR 0162 授权模型的三项
   （设备与 Agent 共用同意页、认领与允许这台电脑合一、认领时绑定身份）延后，等测试机结果。

## 后果

- 好：一个 Agent 一行、一个名字、可以单独断开；退出登录真正生效；「OC 没有模型」落到代码；系统页签只剩用户会用的三项。
  Runtime MCP 节点 273 → 256（Role / Skill / Tool 67 / 76 / 113），通用 HTTP 路由 94 → 78，表 57 → 51（含迁移账本），
  迁移 44 → 49，界面登记 19 → 16，动作 44 → 48（交给 Agent 27，直接执行 21）。
- 代价：已安装的旧客户端访问被删接口（程序访问、信息集成、基础设施、外部工具）会读取失败，服务端与客户端一起发布。
  工作租约与中控各用一套方式认出调用方（`_calling_credential` 与 `_credential_facts`），直到自动化那一轮换掉后者。
  测试用的 `OC_AUTHORIZATION_ENFORCED=0` 模式仍留在几个子进程测试里（生产总是强制）。
- 后续：两轮一起上测试机（交接第五节）；延后项与自动化那一轮的事见第二轮待办的「实施结果」。
