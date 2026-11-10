---
id: "0155"
title: "OC 小精灵：装在 Agent 机器上的无人值守执行器，以精简版 Omnigent 为本机引擎，经租约连中心 OC"
status: accepted
date: 2026-11-10
decision: "无人值守执行做成独立产品「OC 小精灵」（OC Sprite，命令 oc-sprite）。它装在跑 Claude Code / Codex 的机器上，不依赖 OC 客户端；对 OC 而言是一种特殊的 Agent：用接入码换一张 hand 凭据，经已有 MCP 角色 work/claim 领租约、汇报、提交。引擎是小精灵自带的精简版 Omnigent：保留 server 与 Host，绑 127.0.0.1、单用户免登录；以锁定的上游提交加精简补丁构建，去掉 Web 前端、第二份 Claude Code（claude-agent-sdk）、SDK 类适配依赖等用不上的部分（安装后 125 MB，原版 494 MB）。不自己重写执行器。每台机器各自管理，跨机器协调只走 OC 的租约，不设中心 Omnigent server；OC 中心与 OC 客户端都不装 Omnigent。租约仍是唯一权威，Prefect 不回来。OC 只做三处追加：任务可选「无人值守」（自动执行 + 执行者为小精灵 + 可选指定机器）、租约增加小精灵用的机器与并发槽、Work 里出现机器列表与安装指引。"
why: "删除 Omnigent 后，领任务合同解决了「谁在做、做完算不算数」，但无人值守的循环缺一个驱动器：没有会话时拉起 Agent、一轮结束后发动下一轮、卡死时发现并重来、几秒内叫停。这些只能由 Agent 机器上的常驻进程完成。Omnigent 已有多种 Code Agent 的适配、会话续接、发消息、停止与按会话挂 MCP，并在单机形态下验证过；当初的问题是把它放成人人必经、和 OC 各记一本账，而不是它本身。把它收进一个只给有需要的开发者安装的独立产品，并让租约继续做唯一权威，就同时拿到适配能力又不回到老路。"
deciders: [founder, architect]
tags: [sprite, omnigent, lease, work, agent, unattended, distribution]
project: "one-creator"
depends_on: ["0154"]
related_to: ["0150", "0153"]
design_refs: []
supersedes: null
superseded_by: null
---

# 0155. OC 小精灵：装在 Agent 机器上的无人值守执行器

## 背景

ADR 0154 让 Agent 经 MCP 领任务、持租约执行，Omnigent 与 Prefect 退出 OC。对大众用户这已够用；
对要让 Code Agent 长期自动干活的开发者，缺的是一个**驱动器**：

| 环节 | 0154 之后 |
|---|---|
| 判断做完没有、跨轮记录、问人、只被一个执行者做 | 已有（验收、租约、时间线、ask-human） |
| 这一轮结束后谁发动下一轮 | 没有 |
| Agent 卡死时谁发现 | 没有 |
| 硬停止 | 只能等 Agent 下一次调用 |

## 决策

1. **独立产品**：名字「OC 小精灵」（英文 OC Sprite，命令 `oc-sprite`）。装在跑 Code Agent 的机器上，
   Linux 服务器上是用户级后台服务，不需要 OC 客户端。普通 OC 用户看不到它。
2. **对 OC 是一种特殊 Agent**：接入码种类 `sprite`；换得的 hand 凭据只用于 MCP；唤醒级别新增最强一级
   `resident`（常驻）；它用 `work/claim` 领租约。新增一个只读续租工具 `check-lease`，让驱动器几秒问一次指令
   而不在时间线上留痕。
3. **引擎是精简版 Omnigent，装在小精灵里**：`omnigent start` 在本机起 server 并把本机注册为 Host，绑 127.0.0.1，
   上游默认单用户免登录。小精灵用会话专属 Agent 包（原生 `claude-native` / `codex-native` 适配 + 一个指向 OC 的
   MCP 工具）建会话，OC 的连接只挂在这个会话上，不改用户的全局配置。精简方式是改上游源码而不是另写执行器：
   锁定提交 `fc89a3ba`（0.14.0）+ 补丁 `sprite/omnigent/patches/0001`（Pillow、tiktoken、keyring 改为可选；内置原生
   Agent 只注册 Claude Code 与 Codex）+ 带哈希的最小依赖锁（不含 claude-agent-sdk、openai、openai-agents、Web 前端、
   uvicorn 的可选加速包）。创始人明确不需要跨机器统一查看会话的界面，所以不设中心 Omnigent server，多台机器各有
   一个只供本机用的 Omnigent。
4. **租约是唯一权威**：会话状态是小精灵的内部细节，OC 不对账；Prefect 不回来，重试、并发、等人都由租约与
   小精灵本地队列完成。
5. **本地说了算的安全边界**：小精灵只为本机配置里映射过文件夹的项目领任务；这份名单只在本机，OC 改不了。
6. **OC 只追加，不新增概念**：Work 的任务推进方式多一项「无人值守」，存为「自动执行 + 执行者 sprite +
   可选机器」；派发视图多一个「机器」列表；没有可用机器时才出现安装指引。正向接入流程不改。
7. **定时与循环住在小精灵**：小精灵按本机配置的定时创建无人值守任务，并把定时清单随在线登记报给 OC，OC 只展示，
   不触发（与「自动化只记录」一致，见 ADR 0154 的删除交接）。

## 取舍

- Omnigent 上游仍是 Alpha，精简补丁要随锁定版本维护；升级上游时重新跑构建与真机链路。
- 第一版只承诺 Linux / macOS 上的 Claude Code 与 Codex，Windows 不承诺。两家命令行参数会随版本变，真机核对在交接里。
- 不做跨机器的现场工作台；每轮的输出留在本机日志里。
- 小精灵安装包第一版带 Python 源码；收费与源码保护等付费功能定型后再定（创始人：先不考虑付费）。
- `machine` 参数由小精灵自报。凭据属于同一个人，冒报只能把自己的任务派到自己的另一台机器，不越权。

## 落地

- 设计：[`../briefs/oc-sprite-detailed-design.md`](../briefs/oc-sprite-detailed-design.md)
- 计划：[`../briefs/oc-sprite-implementation-plan.md`](../briefs/oc-sprite-implementation-plan.md)
- 交接：[`../briefs/oc-sprite-handoff.md`](../briefs/oc-sprite-handoff.md)
- 代码：OC 侧在 `oc_app/modules/work`、`oc_app/capabilities/work`、`frontend/workspace`；小精灵在 `sprite/`。
