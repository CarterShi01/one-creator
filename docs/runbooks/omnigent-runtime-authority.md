---
doc: runbook
title: "Omnigent Task Automation"
status: current
summary: "运行和验证 Project Workspace → Profile/Hand Runner → Prefect → Omnigent 链路。"
last_reconciled: "2026-10-30"
---

# Omnigent Task Automation

## 边界

- Kanboard：Task、状态、评论、dependency DAG；automatic Task 只保存 Team Profile 与 Hand 快照。
- Project：唯一当前 `ProjectWorkspace(Project → Machine + absolute workspace)` 及 Binding 验证。
- Automation：Project 扫描准入与 `Runner(Machine + Hand + optional Profile → registered Agent)`。
- Prefect：dispatcher、execute flow、retry、timeout、suspend/resume；唯一中心 consumer。
- Omnigent：Agent、Host、Harness、Session、transcript、usage 和 Workbench。
- Hands：`RuntimeHostLink(Machine → Omnigent Host)` 与 Task↔Session 引用。

Runner 是中心 Worker 可用的资源记录，不是每 Project 或每 Agent 的常驻进程。只有 Project 已确认在
Runner 的 Machine 上、Task Hand 相同、HostLink 唯一、Agent/Harness live ready 时才会派发。

## 配置

```bash
OC_HANDS_PROVIDER=omnigent
OC_OMNIGENT_INTERNAL_URL=http://omnigent-server:8000
OC_OMNIGENT_AUTH_FILE=/var/lib/one-creator/storage/providers/omnigent/auth/auth_tokens.json
OC_PREFECT_POSTGRES_PASSWORD=<independent-random-secret>
# 多 owner HostLink 时才需要；单一 HostLink 时省略
OC_AUTOMATION_RUNTIME_OWNER=principal://founder
```

Prefect Server 使用独立 PostgreSQL。长期 Worker 使用 Omnigent 官方 `auth_tokens.json` 并在 lock 下续期；
受限 `sessions` grant 只访问执行链所需的 agents、hosts、sessions 与 runners，不能访问 Omnigent 的
admin 或用户管理接口。Runner readiness 直接使用 Agent harness 与目标 Host 的精确 harness readiness，
不要求提升凭据去读取全局 harness catalog。
静态 token file 只用于短时 canary。不要把 token、Host path、Agent id 或 transcript 写入 Task。

中心 Worker 只能看见其 Omnigent Account 所拥有的 Host。所有供该 Worker 调度的外部 Host 必须使用
同一 runtime account enrollment；不能靠复用另一个 owner 的 Host token 绕过所有权。Machine、Workspace、
Runner 和 HostLink 仍负责区分北京/新加坡等执行位置，Omnigent account 只是 provider 可见性边界。

## 从旧 Lane 迁移

迁移始终失败关闭：只创建 unverified Workspace、disabled Runner，并把旧 policy 改为 disabled v2；
不会把旧环境变量中的路径当成项目存在证据。

```bash
python -m automation.migrate_workspace_runners \
  --placement-machine beijing-canary=machine://beijing-public-host \
  --default-hand pi                         # dry-run

python -m automation.migrate_workspace_runners \
  --placement-machine beijing-canary=machine://beijing-public-host \
  --default-hand pi --apply

python -m automation.migrate_task_routing --project <project> \
  --default-assignee automation-operator
python -m automation.migrate_task_routing --project <project> \
  --default-assignee automation-operator --apply
python -m automation.migrate_bindings --apply
```

旧 `OC_AUTOMATION_PROJECTS` 可用 `automation.migrate_projects` 单独迁移；resident runtime 不读取它。
旧 `OC_AUTOMATION_PLACEMENTS_JSON` 只由 migration CLI 读取，必须从最终 Compose 移除。

## 启用顺序

1. 在目标 Machine 的真实项目根执行 Project Binding，并把应用成功的 receipt 回传 OC App。
2. 在运行中心设置 Project Workspace；只有同 Project、Machine、root fingerprint 的已应用 receipt 才能确认。
3. 为 Machine 创建 HostLink，并确认 Omnigent Server 实时看到 Host online。
4. 创建 disabled Runner，指定 Machine、Hand、registered Agent；同一 Hand 需要多个执行通道时再绑定专属
   Team Profile；live probe 必须 ready。
5. 启用 Runner；控制面会再次读取 registered Agent 并校验其 harness 与 Hand 合同。同一
   Machine + Hand + Profile 最多一个 enabled Runner；无 Profile 的通用 Hand 槽也最多一个。
   Provider 不可读、Profile/Hand 不一致、Agent 不存在或 harness 不兼容都会保持 disabled。
6. 最后启用 Project policy。此前 ready Task 保留在 Kanboard，不创建 Prefect run。

## 启动

```bash
./ops/deploy/up.sh --image one-creator/work-automation:1
docker compose ps oc-kanboard oc-prefect oc-work-automation
```

服务注册 `oc-work-task/execute-task`、`oc-work-dispatch/scan-ready`、
`oc-work-hitl-reconciler/resume-human-waits`。dispatcher 在创建 Prefect run 前验证完整 live plan；任何来源
不唯一或不可用都记录 skipped reason，不猜测 fallback。

## 回归

1. 创建并完成 dependency Task。
2. 创建 automatic Task，只选择 Team Profile；检查 Task 仅含 `mode + hand`。若存在同 Hand 多通道，验证
   精确 Profile Runner 优先，且没有精确绑定时才使用通用 Hand Runner。
3. 等待 ready → running → done。
4. 核对 Prefect Completed、Omnigent Session idle、真实输出、非零 token/费用。
5. 核对 Attempt 快照包含 Runner revision、ProjectWorkspace revision、Machine、Agent、Host 和 workspace digest。
6. 在无 Project Workspace 的另一 Machine 启用同 Hand Runner，证明它不能领取该 Task。
7. 接管时按 `automation_control → human_control → automation_control` 往返，自动 Session 不得被 release。

刚投递时 Session 可短暂 idle；非零 usage 只证明一个 Agent turn 已结束，仍须由 `findings.md` 和
`acceptance.md` 的明确通过标记建立业务完成。首个 turn 提前收尾且缺少证据时，Worker 会在同一 Session
幂等补发一次继续要求；第二个 turn 仍无证据才阻塞。failed/cancelled 阻塞，elicitation 暂停 Prefect。
同一 Task revision 的 idempotency key 恢复原 Attempt/Session。ProjectWorkspace revision 变化后，旧 Attempt
必须失败关闭，不得跨 Machine 接管或重建 Session。

故障演练中不要让 canary Agent 用同步 shell `sleep` 长时间占住 Omnigent MCP 请求；代理超时会触发模型
重试并放大 token。等待型验证应使用异步 terminal job，或把单次命令控制在 provider timeout 以内。
