---
id: "0163"
title: "接入 Agent 就是一次 MCP 连接：直连为唯一主路径，用户同意的那一刻即进入名册"
status: accepted
date: 2026-11-20
decision: "把 Agent 接入 OC 定义为两样东西：一个 MCP 地址（streamable-http）和一次浏览器 OAuth 同意。接入合同 /api/setup 以 connect 与 direct_mcp 开头并给出 Claude Code 与 Codex 的确切命令；可选的 OC 命令行入口未发布时标为 not_offered，不再输出由 null 组成的平台行。客户端与工作区的接入界面把命令放在主位，一句话只留给其他 Agent。Agent 与连接名册改为“已登记的 Agent ∪ 用户已授权但尚未登记的 MCP 连接”：后者每次读取时由 Account 的有效授权派生，不写入 Work，标为未登记、不可探测，撤销授权即消失。接入不经过 OC 客户端，也不需要任何反向控制通道；反向控制只属于 OC 自动驾驶。"
why: "全新 Windows 机器的黑盒验收显示，接入最终靠的只是 MCP 地址和 OAuth 同意，但产品让用户经过下载客户端、客户端内登录、复制一句话、由 Agent 自行摸索合同才走到这一步；合同把未发布的可选命令行入口放在显眼位置并标为 unavailable，读起来像接入不可用。接入成功后名册为空，因为名册只读 Agent 自己的登记，而登记步骤埋在 dispatch 段里、没有被执行。"
deciders: [founder, architect]
tags: [agent, mcp, onboarding, setup-contract, roster]
project: "one-creator"
depends_on: ["0155", "0162"]
related_to: ["0158", "0161"]
design_refs: ["30-interfaces/cockpit"]
supersedes: null
superseded_by: null
---

# 0163. 接入 Agent 就是一次 MCP 连接

## 决策

1. **最小且唯一的主路径**：`<OC>/mcp` + 浏览器 OAuth（授权码 + PKCE）。
   - Claude Code：`claude mcp add --transport http oc <OC>/mcp`，然后 `/mcp`。
   - Codex：`codex mcp add oc --url <OC>/mcp`，然后 `codex mcp login oc`。
   - 其他支持 MCP 的 Agent：一句话，写明地址、传输方式、登录和登记四件事。
2. **接入合同**（`/api/setup`，仍为 `oc.agent-setup/2`）：
   - 以 `connect`（三步、`preferred: direct_mcp`、`not_needed`）和 `direct_mcp` 开头；
   - `direct_mcp.clients` 列出 Claude Code 与 Codex，另有 `generic` 与 `after_connect`（`work/claim/register-agent`）；
   - `software.state` 新增 `not_offered`：未发布可选命令行入口的 OC 是完整的，不是故障；
     `unavailable` 只表示“发布了但无法验证”；
   - `platforms` 仅在 `available` 时出现三行，否则为空数组；`agents[].enroll_command` 同理省略。
3. **名册从同意那一刻起**：`work/dispatch-status` 的 `agents` = Agent 自己登记的在场记录，加上当前用户
   名下有效的 MCP 授权中尚未登记的连接（`registered: false`、`connected_at`、名称取自 OAuth 客户端名）。
   - 未登记的行不猜测种类、唤醒方式和项目，不能“叫一声”；
   - 它是派生视图，不是新的存储：授权被撤销或超过可续期窗口即消失；
   - 同一连接登记后，由它自己的声明取代派生行，不出现两条。
4. **界面**：客户端“连接 Agent”一步、工作区“接入 Agent”抽屉和网页 `/setup` 都把确切命令放在第一位，
   并说明接入不需要在 Agent 那台机器上安装 OC。
5. **边界**：OC 客户端在连接已有 OC 时只是人的查看器与引导器，不在 Agent 接入链路上。
   反向控制 Agent 只由 OC 自动驾驶承担（ADR 0155）。

## 兼容

- 已安装的客户端只能访问 `/v1/`，从不读取 `/api/setup`，不受合同形状变化影响。
- 前端校验器同时接受旧服务端的形状（只有 Codex、三行 null 平台）并把无内容的行丢弃。
- `registered` 与 `connected_at` 为增量字段；旧界面把未登记的行显示为“需要你提醒”的普通 Agent，
  对它点“叫一声”会被服务端拒绝。
- `desktop/runtime.py` 的 `authorizationScope` 由不准确的 `browser-session` 改为 `device-authorization`，仅用于诊断。

## 验证

- `oc_app/tests/test_agent_setup_entry.py`、`check_work_leases.py`、`check_work_lease_composition.py`
- `frontend/web/ui-contract/setup.spec.ts`、`agent-adapters.spec.ts`
- `frontend/client/ui-contract/first-run.spec.ts`
