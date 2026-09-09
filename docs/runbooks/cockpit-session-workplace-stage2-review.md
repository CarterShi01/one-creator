# 阶段 2：多机器 Session 统一工作现场

日期：2026-09-06。分支：`codex/session-workplace-stage2`。

## 本步用户模型

工作台只使用五个可理解的维度：

```text
Machine → Agent → Session → Project（可选）→ Task（可选）
```

- `系统 → 连接` 负责安装、OC 账号登录、机器在线和 Agent 可用性，不承载对话现场。
- `工作台 → 运行中心 → 全部现场` 汇合人工与自动化 Session，并按同一顺序显示五个维度。
- `工作台 → 执行台` 保留为二级入口；未选择 Session 时进入 Agent 工作区首页，选择后恢复同一现场。
- `在新窗口打开` 保留，允许用户并行处理多个 Agent 现场。
- 无 Project、无 Task 的 `oc agent` Session 是正常“临时现场”，不是未绑定错误。

普通页面不要求用户理解 Omnigent、Provider、Host 或 Harness。它们仍可作为内部适配与管理员证据存在。

## 系统连接三级入口

1. **机器与 Agent**：默认页。只回答机器是否接入、是否在线，以及 Pi、Codex、Claude 是否可用；Session、Project 和 Task 不在这里重复展示。
2. **接入新机器**：推荐在已经安装并登录的原生 Agent 里发送一句话，让 Agent 按公开说明安装 OC，并由用户使用同一个 OC 账号批准一次性验证码。传统 `curl` 安装保留在折叠的“其他安装方式”。
3. **程序访问**：只为 MCP 客户端、机器人等外部程序创建和撤销凭据。凭据继承当前 OC 账号权限，不要求普通用户理解 Hand，也不冒充机器在线状态。

连接技术事实和排障收据归入 `系统 → 健康 → 连接诊断`。`系统 → 连接` 不提供 Agent 启动、Session 恢复或 Task 操作。

## 运行中心三级入口

1. **全部现场**：本步完成。展示、筛选并恢复所有人工和自动化 Session。
2. **自动化现场**：保留既有自动化状态和配置，本步不改 Team、Prefect 或 Task 消费逻辑。
3. **运行配置**：保留既有资源管理能力，明确为管理员入口；后续再按所有权把 Machine/Agent、Project、Team Hand 和 Runner 分别归位。

## 事实边界

- Omnigent 继续持有 Agent、运行节点、Session 生命周期和对话内容。
- OC 只投影当前账号已明确建立的 `Host → Machine` 关联，以及已有 `Task → Session` 关联。
- Runtime Center 不通过 Runner 猜测手动 Session 的 Machine，也不扫描裸 CLI 进程。
- 当前 `oc agent` Session 没有可信 Project 标识时显示为临时现场。即使它从
  `algorithm_practice` 目录启动，也不会仅凭目录名自动写入 Project。
- 手动 Session 显式归入 Project 是后续独立小步，不在本次偷偷增加绑定表或命令参数。

## 代码影响范围

| 目录 | 影响 |
| --- | --- |
| `automation/control/runtime_center.py` | 为所有 Session 投影当前账号的 Machine 和统一的临时/Project/Task 上下文 |
| `cockpit/contract/runtime-center.ts` | Runtime Center v3 Session 合同 |
| `cockpit/frontend-core/src/route.ts` | 新连接三级页和健康连接诊断的规范路由 |
| `cockpit/web-next/src/surfaces/system/` | 机器/Agent 状态、原生 Agent 接入、程序访问和连接诊断 |
| `cockpit/web-next/src/surfaces/workbench/` | 五维现场索引、项目筛选、执行台上下文和独立窗口入口 |
| `cockpit/web-next/src/app/shell/` | 工作台延迟载入文案不暴露内部运行服务名 |
| `oc_app/tests/`、`cockpit/web-next/ui-contract/`、`cockpit/web/ui-contract/` | 合同、双机器、路由、响应式和可访问性回归 |

本步没有修改 Contexture、Team、Prefect、Task 自动消费、Memory、Git 项目内容或 Agent 原生安装。

## Review 发布记录

- 发布基线：远端 `master` 的 `f2b04858`，已包含并保留 Team Ops 与 Hermes 的最新提交；合并为干净的快进更新，与本步代码无冲突。
- Cockpit Next 公网版本：`stage2-connections-ia-20260906d`，地址为 `https://oc-next.enjoyapier.cloud`；旧 Cockpit 域名 `https://oc.enjoyapier.cloud` 未切换。
- 北京不可变目录：`/var/www/oc-cockpit-next/releases/stage2-connections-ia-20260906d`。
- 公网 `index.html` SHA-256：`273e8f57b44c6e2ba118879db9bb5bdbc1d8ea3dc09e6736b1f5a36fac4d39ac`。
- 前一版本 `stage2-connections-ia-20260906c`、`stage2-connections-ia-20260906b` 及上一轮 `stage2-session-workplace-20260906a` 均完整保留，可用于原子回退。
- OC App 当前使用 Team Ops/Hermes 最新发布目录
  `one-creator-deploy-teamops-round2-master`，只叠加
  `automation/control/runtime_center.py`。该目录由远端 `master@f2b04858`
  生成，原始 v2 文件可由该提交完整恢复；此前 v021 发布目录及其备份仍保留。
- 旧 `principal://founder` 的两条 OC Machine 关联已迁到当前主账号
  `principal://carter`；迁移前数据库备份为
  `/home/claude-user/.local/share/one-creator/storage/state/oc.db.before-stage2-machine-owner-20260906a`。
- 真实接口已验证 Runtime Center 合同为 `oc.runtime-center/3`，北京和新加坡 Pi Session
  均能解析到各自 Machine；两者都保持无 Project/Task 的临时现场语义。
- 公网版本号、静态资源、`/api/health`、未登录 OC 登录门禁、桌面与 390px PWA 策略均已验证。

Stage 2 已完成用户 Review；本记录与对应代码一并提交到远端 `master`。

## 发布后用户 Review

1. 进入 `系统 → 连接 → 机器与 Agent`，确认北京和新加坡二号机都在线，并各自显示 Pi 可用；页面不出现 Session、Project 或 Task 列。
2. 打开“接入新机器”，确认主流程只有三步：把一句接入提示发给原生 Agent、使用同一 OC 账号批准、回到机器状态确认。展开“其他安装方式”，确认传统 `curl` 仍保留。
3. 打开“程序访问”，确认已有程序凭据和已撤销历史保留；只有点击“添加程序访问”才出现创建表单，权限来源显示“继承 OC 账号”。
4. 从机器行点击“诊断”，确认进入 `系统 → 健康 → 连接诊断`，而不是进入工作台。
5. 从“机器与 Agent”点击“前往运行中心”，进入 `工作台 → 运行中心 → 全部现场`。
6. 确认每个条目按 Machine、Agent、Session、Project、Task 展示：
   - 北京 Pi 现场显示北京 Machine，Project 与 Task 为 `—`；
   - 新加坡 Pi 现场显示新加坡二号机，当前仍是临时现场；
   - 已关联 Task 的现场显示真实 Project 与 Task。
7. 分别使用机器、Agent、项目筛选，确认“全部项目 / 未关联项目 / 真实项目”不会跨机器混淆 Session。
8. 点击任一现场的“继续现场”，确认执行台顶部显示同一 Machine、Agent、Session 和项目/Task 上下文。
9. 确认执行台保留顶部“在新窗口打开”，底部不再有“进入 Agent 工作区 / 返回 OC 工具栏”和空背景条。
10. 返回运行中心，检查“自动化现场”和“运行配置”两个三级入口仍然存在，原有功能没有被删除。

Stage 2 收口后再单独设计 Task 自动消费步骤，不在本次提交里混入新功能。
