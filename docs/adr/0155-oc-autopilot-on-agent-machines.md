---
id: "0155"
title: "OC 自动驾驶：只为自动化 Agent 而装的本机执行器，以精简版 Omnigent 为引擎，经租约连中心 OC"
status: accepted
date: 2026-11-10
decision: "自动化 Agent 做成独立产品「OC 自动驾驶」（OC Autopilot，命令 oc-autopilot）。用户心里只有两层：只用 MCP 接入 Agent 的基础能力不需要它；想让 Agent 自己持续干活才装。它装在跑 Code Agent 的机器上，不依赖 OC 客户端；对 OC 是一种特殊的 Agent：一台机器一张 MCP 凭据，经 work/claim 领租约、汇报、提交。安装照 CI 自托管 Runner 的做法：Agent → 自动驾驶页「添加机器」生成带一次性安装码的命令，粘贴运行即注册、起服务、问项目文件夹，页面实时显示上线；机器可在页面上移除并吊销凭据。引擎是精简版 Omnigent（保留 server 与 Host，只绑 127.0.0.1），驱动它支持的 Agent：Claude Code、Codex、Cursor、OpenCode、Qwen Code、Kimi、Kiro、Goose、Antigravity、Pi，以及按需安装的 GitHub Copilot；已退役的 Hermes 不重新进入产品或发行。哪些可用以本机 Host 自己的报告为准。OC 只做追加：任务可选「自动驾驶」（unattended，可指定机器与 Agent），租约增加机器与并发槽与 check-lease，派发视图出现机器，账户增加一次性安装码。租约是唯一权威，Prefect 不回来，不设中心 Omnigent server。"
why: "删除 Omnigent 后，领任务合同解决了「谁在做、做完算不算数」，但无人值守的循环缺一个驱动器：没有会话时拉起 Agent、一轮结束后发动下一轮、卡死时发现并重来、几秒内叫停。这些只能由 Agent 机器上的常驻进程完成。Omnigent 已有多家 Code Agent 的适配与会话控制，问题曾在于把它放成人人必经、和 OC 各记一本账。把它收进一个只给想要自动化的人安装的独立产品，并让租约继续做唯一权威，就同时拿到适配能力又不回到老路。名字与安装方式要让普通用户一眼知道：不自动化就不需要它。"
deciders: [founder, architect]
tags: [autopilot, omnigent, lease, work, agent, automation, distribution]
project: "one-creator"
depends_on: ["0154"]
related_to: ["0150", "0153"]
design_refs: []
supersedes: null
superseded_by: null
---

# 0155. OC 自动驾驶：只为自动化 Agent 而装的本机执行器

## 背景

ADR 0154 让 Agent 经 MCP 领任务、持租约执行，Omnigent 与 Prefect 退出 OC。对大众用户这已够用；
对要让 Code Agent 长期自动干活的人，缺的是一个**驱动器**：一轮结束后谁发动下一轮、卡死时谁发现、
怎样几秒内叫停。这只能是装在 Agent 机器上的常驻进程。

## 决策

1. **独立产品，名字说明用途**：「OC 自动驾驶」（OC Autopilot，命令 `oc-autopilot`）。用户心里两层：
   基础能力（MCP 接入，Agent 自己来领）不装任何东西；要自动化才装它。普通 OC 用户看不到它。
2. **安装照 CI 自托管 Runner**：Agent → 自动驾驶页「添加机器」→ OC 签发一次性安装码（1 小时、只能用一次）→
   页面给出 `curl … | sh -s -- --oc <OC> --token <码>` → 在机器上运行即注册、起用户级服务、在终端问项目文件夹 →
   页面实时显示上线。接入码流程保留为备用。机器可在页面移除，同时吊销其凭据。
3. **对 OC 是一种特殊 Agent**：一台机器一张 MCP 凭据（标签 `<机器>-autopilot`），其上所有 Agent 共用；
   唤醒级别 `resident`；`work/claim` 领租约，新增只续租不留痕的 `check-lease`。
4. **引擎是精简版 Omnigent，装在执行器里**：保留 server 与 Host，绑 127.0.0.1、单用户免登录。精简是改上游而不是
   另写执行器：锁定提交 `fc89a3ba`（0.14.0）+ 补丁（Pillow、tiktoken、keyring 改为可选）+ 带哈希的最小依赖锁
   （不含 claude-agent-sdk、openai、openai-agents、Web 前端）。会话用会话专属 Agent 包，OC 的 MCP 只挂在该会话上。
5. **支持审核过的 Agent**：10 个原生命令行（Claude Code、Codex、Cursor、OpenCode、Qwen Code、Kimi、
   Kiro、Goose、Antigravity、Pi）与 GitHub Copilot（SDK，`oc-autopilot agents --enable copilot` 时安装）。
   Hermes 已按 ADR 0149 和部署决策退役，不因 Omnigent 上游存在适配而重新暴露。
   哪些可用以本机 Host 的 `configured_harnesses` 为准；「完全放权」映射到各家自己的开关。
6. **任务字段**：`unattended`（自动驾驶）、`machine`（可选）、`agent`（可选）。普通 Agent 领不到自动驾驶任务；
   执行器只领匹配自己机器与 Agent 的。
7. **租约是唯一权威**；Prefect 不回来；每台机器一个只供本机用的 Omnigent，不设中心 server，不做跨机器统一会话视图
   （创始人确认不需要）。
8. **本地说了算**：执行器只为本机配置里映射过文件夹的项目领任务；OC 改不了这份名单。定时住在执行器里，OC 只展示。

## 取舍

- Omnigent 上游仍是 Alpha，精简补丁随锁定版本维护；第一版只承诺 Linux / macOS，Windows 不承诺。
- 不做跨机器现场工作台；需要看现场时在那台机器本地打开 Omnigent。
- 安装包第一版带 Python 源码；收费与源码保护等付费功能定型后再定（创始人：先不考虑付费）。
- `machine` 由执行器自报；凭据属于同一个人，冒报只能把自己的任务派到自己的另一台机器。

## 落地

- 设计：[`../briefs/oc-autopilot-detailed-design.md`](../briefs/oc-autopilot-detailed-design.md)
- 计划：[`../briefs/oc-autopilot-implementation-plan.md`](../briefs/oc-autopilot-implementation-plan.md)
- 交接：[`../briefs/oc-autopilot-handoff.md`](../briefs/oc-autopilot-handoff.md)
- 代码：OC 侧 `oc_app/modules/work`、`oc_app/http_api/account.py`、`frontend/workspace`；执行器 `autopilot/`。
