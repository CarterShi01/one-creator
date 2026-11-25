# Agent Session、托管 Session 与 Agent 执行器：测试发布交接

> 日期：2026-11-25  
> 状态：实现已合入远端 `master`，等待测试/发布机器做真实部署验收  
> 实现提交：`75a357cc1`（`feat: add agent session resource tree and executors`）  
> 产品设计：[Agent Session、托管控制与 Agent 执行器](agent-session-executor-product-proposal.md)  
> 交互基线：[资源页统一交互与动作带交接](resource-experience-handoff.md)

这份文档给接棒的测试或发布 Agent 使用。它说明这批代码改变了什么、应按什么顺序升级、开发机已经验证了什么、
测试机器必须补哪些真实验收，以及遇到什么情况必须停止发布。

---

## 0. 一页结论

这批实现把三个有关联但权威不同的流程接起来了：

1. **Agent › 历史 Session**：详情树是机器 → Agent → Session；扫描只产生有限元数据候选，选择候选后才准备独立归档方案，仍需逐份批准。
2. **自动化 › 执行 › 实时 Session**：托管端汇报正在运行的安全投影，可以精确暂停、继续、调整方向或停止一个 Session。
3. **Work › Agent 执行器**：创建自动 Task 时选一个 Agent 执行器，界面不再要求用户分别拼装机器和 Agent；后端仍映射到已有的 machine + agent 调度合同。

没有聊天窗口，没有保存完整 transcript，没有新增反向索引，也没有让实时 Session 成为 Task 或 Lease 之外的新权威。

发布时采用以下顺序：

```text
备份 OC state
  → 升级中心 OC（后端 + 同版本前端）
  → 验证旧 hosting 仍可工作
  → 升级 hosting/托管机器
  → 做真实 Agent 扫描、归档与实时控制验收
```

**不要先升级 hosting 再升级中心 OC。** 新 hosting 会在 lease check/report 中带 `session` 投影，旧中心 OC 不认识这个输入时可能拒绝汇报。

---

## 1. 实现范围

### 1.1 Agent 页

- 首屏仍是按待处理与最近使用排序的 Agent 卡片墙。
- 详情页复用四类资源统一骨架：返回箭头、左侧搜索和资源树、右侧共享对象页结构、顶部 Action Ribbon。
- 左树固定为机器 → Agent → Session；直接 MCP 接入且没有机器事实的 Agent 放进“直接接入”分组，不伪造机器。
- 选择机器显示容量、Agent、服务项目和当前 Task 摘要，并链接到自动化 › 执行。
- 选择 Agent 显示最后扫描时间、Session 状态计数和候选列表。
- 选择 Session 显示来源概况、归档状态，以及写入项目、团队、Work 的结果和软链接。
- 候选可复选，最多 20 个；批量动作只批量要求 Agent 分别准备方案，不合并方案、不自动批准。
- 扫描 Action 有项目和时间范围参数；没有选择候选时，“归档所选”由共享 Action 条件置灰。

### 1.2 Agent Session 合同

`agent` MCP root 新增：

| Tool | 用途 |
|---|---|
| `report-session-scan` | Agent 汇报自己历史中的 0—20 条有限元数据候选 |
| `prepare-session-archive` | 为人选中的一个候选上传摘要和必要摘录，生成一个独立 Review 方案 |

扫描行只接受精确字段：

```json
{
  "source_key": "Agent 自己用于去重的原生键",
  "title": "短标题",
  "summary": "一行摘要",
  "session_at": "会话时间"
}
```

边界：

- 一次最多 20 条；未知字段拒绝。
- `source_key` 与 Agent OAuth client id 一起散列，只保存摘要，不保存或返回原始键。
- 不接受 transcript、prompt、工具结果、隐藏指令、token 或本地文件路径。
- 空结果仍记录“最后扫描时间”，但不制造一条假的 Session。
- 重扫相同来源只刷新有限展示元数据；已经待批准或已经归档的状态不会退回“待归档”。
- 一个候选对应一个 `run_ref`、一个方案、一个 digest 和一组回执。

### 1.3 Work 与 Hosting

- `GET /v1/work/dispatch` 增加 `sessions` 与 `executors` 投影。
- `POST /v1/work/session/control` 精确控制一个不透明 `hs_<24 hex>` Session，并带 lease revision 做并发保护。
- hosting 在 check/progress 时上报状态、活动摘要、round 和 restart count；OC 不接收 provider 原生 session id。
- Work 创建自动 Task 时选择 `agent-executor://<presence-agent-key>`；它只是当前列表的选择键，真正写入仍使用已有 machine + agent 约束。
- 执行器负载按机器共享的 hosting 容量计算，不误算成每个 Agent kind 各有一份容量。

---

## 2. 数据、兼容与回滚边界

### 2.1 没有新增 SQL 表或迁移

这批代码没有增加迁移，也没有删除或改名表。新增字段都进入现有文档列：

- `reconcile_run.doc`：`discovered` 状态、扫描时间、源摘要、空扫描 marker；
- `work_task_lease.doc`：托管实时 Session 的安全投影。

部署前仍必须按发布流程备份整个 OC state，而不是只备份某一张 SQLite 表。

### 2.2 混合版本行为

| 组合 | 预期 |
|---|---|
| 新中心 OC + 旧 hosting | Task 继续执行；没有实时 Session 投影和精确 Session 控制，属于安全降级 |
| 新中心 OC + 新 hosting | 完整能力 |
| 旧中心 OC + 新 hosting | **不支持发布顺序**；新参数可能使 check/report 失败 |
| 新前端 + 旧后端 | 不作为发布组合；新增 Action 与投影可能缺失，只允许短时排障 |

### 2.3 回滚

- **还没有执行过 Session 扫描时**：可以按既有发布方案回滚二进制；仍建议一起恢复部署快照。
- **已经产生 `discovered` Session 后**：旧代码的状态枚举不认识 `discovered`。不要只替换回旧二进制，应恢复升级前 state 快照，或继续使用新中心 OC 修复。
- hosting 可在中心 OC 保持新版本时单独回滚；实时 Session 控制会消失，但 Task/Lease 权威不丢。
- 不要手工删除 `reconcile_run` 或改写 lease 文档来“回滚”；这会破坏 plan digest、回执和租约审计链。

---

## 3. 开发机已经验证

基线是 `origin/master` 的 `ada4a2fc2`，实现提交后为 `75a357cc1`。开发机没有启动或重启 OC 服务，也没有用旧的已安装 runtime 冒充本次源码做截图验收。

| 检查 | 结果 |
|---|---|
| `frontend/workspace` 单元测试 | 151 / 151 通过 |
| TypeScript `tsc -b` | 通过 |
| workspace lint + 前端架构边界 | 通过；只有仓库既有的 control-regex warning |
| Hosting 测试 | 89 通过，1 跳过 |
| Runtime instruction review | 11 / 11 通过 |
| Managed graph | 27 / 27 通过，约 4 分 46 秒 |
| Agent records / Work hosting / Actions / HTTP / application root / routing | 通过 |
| reconciliation / Work lease composition / Work architecture / Work leases | 通过 |
| domain layout | 8 个 owner module × 4 层、2 个 component module（11 components）通过 |
| 生成物 | graph seed 257 nodes；角色图、角色文档与 Action fixture 无漂移 |

复跑命令：

```bash
# 前端
cd frontend/workspace
PATH=/home/claude-user/.nvm/versions/node/v22.23.4/bin:$PATH npm run typecheck
PATH=/home/claude-user/.nvm/versions/node/v22.23.4/bin:$PATH npm run lint
PATH=/home/claude-user/.nvm/versions/node/v22.23.4/bin:$PATH npm test

# 回到仓库根；关键合同检查
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_agent_records.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_work_hosting.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_actions.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_http_api.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_application_root.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_routing_surface.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_reconciliation_contract.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_work_lease_composition.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_work_architecture.py
PYTHONPATH=vendor/contexture:. uv run python oc_app/tests/check_work_leases.py
PYTHONPATH=vendor/contexture:. uv run python tools/verification/check_domain_layout.py

# Hosting（必须从包目录运行）
cd hosting
PYTHONPATH=../vendor/contexture:. uv run pytest -q

# 慢检查：必须让 uv 的 Python 执行 pytest，不能直接调用环境外的 pytest 可执行文件
cd ..
PYTHONPATH=vendor/contexture:. uv run --with rfc8785 python -m unittest oc_app.tests.test_runtime_instruction_reviews
PYTHONPATH=vendor/contexture:. uv run --with rfc8785 --with pytest python -m pytest -q oc_app/tests/test_graph_managed.py
```

`test_runtime_instruction_reviews_native` 不能直接运行；它要求原生父运行器设置隔离的 `OC_RUNTIME_REVIEW_NATIVE_STORAGE`。

---

## 4. 测试/发布机器必须完成的验收

### T0 发布前基线

1. 记录当前版本、实例地址、前端版本和所有托管机器版本。
2. 停止写入的方式按现有发布流程执行并备份完整 state；验证备份可读。
3. 先升级中心 OC，再打开同版本前端；确认现有项目、团队、Work、Agent 数量没有下降。
4. 中心升级而 hosting 尚未升级时，跑一张既有自动 Task，确认旧 hosting 仍能 check/report/submit。
5. 再逐台升级 hosting，不要同时全量替换；先用一台 canary 完成 T3。

### T1 Agent 页面与统一交互

准备至少两台有 hosting presence 的机器、两个 Agent kind，以及一个没有机器归属的直接 MCP Agent。

1. Agent 首屏仍是卡片墙，没有新增搜索框；有待归档候选的 Agent 排在普通 Agent 前。
2. 打开 Agent：有返回箭头；左侧搜索只过滤树；标题、状态点、事实行、小节和项目/团队/Work 详情使用同一套对象页结构。
3. 树稳定显示机器 → Agent → Session；只有一台机器时也不折掉机器层；直接接入归在独立分组。
4. 选机器显示在线、版本、容量、Agent、服务项目和当前 Task；“去自动化查看运行”跳转正确。
5. 选 Agent 显示最后扫描时间和四类计数；选 Session 后 URL 可刷新、可返回、仍选中同一对象。
6. 1024px、1280px、1440px 以及一种深色主题各看一次；Session 行不横向溢出，长标题省略但可进入详情。

### T2 扫描 → 选择 → 准备归档 → 批准

使用一个真实可读取自己历史的 Agent（Claude Code 或 Codex），不要用伪造 HTTP payload 代替全部主流程。

1. 在 Agent Action Ribbon 选择“扫描 Session”，填一个项目和“最近 30 天”；复制指令给当前 Agent。
2. Agent 只汇报最多 20 条元数据。页面更新最后扫描时间，候选状态为“待归档”。
3. 再做一次明确会返回 0 条的扫描：最后扫描时间更新，列表不出现“空扫描”假行。
4. 重扫同一原生来源：不新增重复候选；若原候选已经准备或批准，状态不退回“待归档”。
5. 未勾选时“归档所选”置灰并说明原因；勾选后可用。验证单选、Shift 连选、全选最多 20 个、Escape 清空。
6. 选 2 个候选执行“归档所选”：Agent 必须为每一个 `run_ref` 分别调用 `prepare-session-archive`；右侧出现两个独立 Review，而不是一个合并方案。
7. 批准其中一个、拒绝另一个：两条状态分别变化，拒绝一条不影响另一条。
8. 批准产生项目资料、团队草案和 Work Task 的方案；Session 详情按三类显示去向，链接打开正确对象。
9. 移动或删除目标后，旧链接允许失效并由目标页说明找不到；Session 原记录保留，不要求级联更新。

### T2b 隐私与权限（发布门禁）

1. 让 Agent 在扫描行里加入未知字段 `transcript`：调用必须失败，不能静默存储。
2. 上报 21 条：必须失败；20 条成功。
3. 用 Agent A 尝试 prepare Agent B 扫描出的 `run_ref`：必须拒绝。
4. 在 state 数据库的 `reconcile_run.doc` 抽查本轮记录：不得出现原始 `source_key`、provider session id、完整 transcript、token、prompt 或工具输出；只应看到 digest 与有限元数据。
5. 准备归档的内容超过 64 KiB 或为空：必须拒绝。
6. 未明确批准 Review 前，项目、团队和 Work 不应有 owner write；批准只执行该 plan digest。

### T3 Work Agent 执行器

1. 打开创建 Task，切到自动执行：选择项是“Agent 执行器”，不是机器和 Agent 两个内部字段。
2. 只显示在线、服务当前项目且有对应 Agent kind 的执行器；显示机器、负载和容量。
3. 同一台机器上的不同 Agent kind 共享同一机器容量；不能各自显示一份虚假的空闲容量。
4. 选执行器创建 Task，检查写入的调度约束仍是 machine + agent；`agent-executor://…` 不成为数据库中的新调度权威。
5. 执行器离线或项目不匹配时不能被选择；已打开表单中的过期执行器在提交时由服务端拒绝，而不是静默换人。
6. 手动 Task 流程不变。

### T4 自动化中的实时 Session

在 canary hosting 上启动一个需要多轮工具调用的自动 Task。

1. 自动化 › 执行出现一个实时 Session，显示 Task、机器、Agent、状态、活动、round 和 restart count；页面不显示 transcript。
2. hosting 上的 provider 原生 session id 与页面 `hs_…` 不同；中心 OC 只持有不透明 ref。
3. 暂停该 Session：只影响对应 Lease；下一次 check/report 能看到暂停。
4. 继续后能恢复；“调整方向”只更新当前指令，不清掉既有进度。
5. 同一机器同时运行两个 Session 时，停止其中一个，另一个继续；用旧 revision 控制必须报冲突，不能误控。
6. hosting 进程重启并恢复 Task 后，restart count 增加，Task/Lease 审计仍连续。
7. Session 结束后不再出现在实时列表；Task 的历史与 Lease event 仍在。

### T5 兼容、刷新与失败恢复

1. 浏览器刷新 Agent 的机器、Agent、Session 三种 URL；对象都能恢复，找不到时显示明确的失效提示并可回到全部 Agent。
2. 扫描完成、Review 决策、hosting progress 后页面的 live notice/refetch 能更新对应对象，不要求整页刷新。
3. 临时断开 hosting 网络再恢复：中心保留最后安全投影，不把离线误写成完成；恢复后继续更新。
4. 中心 OC 运行但没有新 hosting 投影时，自动化页显示没有实时 Session，不影响既有 Task 控制。
5. 用升级前备份做一次隔离回滚演练；不要在正式实例上用手工删行代替。

---

## 5. 发布停止条件

出现以下任一项，停止扩大发布并保留 state、服务日志与版本信息；不要为了继续测试而手工修数据库：

- state 中出现原始 provider session id、完整 transcript、prompt、token、secret 或工具输出；
- Agent A 能读取或准备 Agent B 的扫描候选；
- 扫描本身产生项目、团队或 Work 写入，或者批量操作绕过逐份 Review；
- 重扫把待批准/已归档记录退回待归档；
- 控制一个 `hs_…` 影响了另一个 Lease/Session；
- 新中心 + 旧 hosting 使既有 Task 无法继续执行；
- 执行器容量按 Agent kind 重复计算，导致超出机器 slot；
- 任何旧项目、团队、Task、Session 归档记录或 Lease event 数量下降；
- 前端必须依赖反向索引或级联改写才能打开，否则就崩溃；
- 回滚只能靠删除 reconciliation/lease 行才能启动。

---

## 6. 已知限制，不应误报为回归

1. Agent 页历史 Session 不是聊天窗口，不能在 OC 内切换并继续 provider 对话。
2. 扫描能力依赖 Agent 自己能读取它的历史；OC 不直接调用 Claude/Codex 的私有 Session API。
3. 旧 hosting 不上报实时 Session，因此新自动化页在它执行 Task 时可能只有 Lease，没有 Session 卡片。
4. Session 产出链接是归档时位置的软链接；目标移动或删除后允许失效，不引入反向索引或级联更新。
5. `agent-executor://…` 是 presence 派生的短期选择键，不保证跨 presence 重建保持不变。
6. 一次扫描和一次批量选择都最多 20 条；这是安全边界，不是分页缺陷。
7. Agent 首屏不提供搜索；卡片墙分批加载，搜索在详情树里。
8. 开发机没有针对本次源码做真实浏览器截图验收；T1 的真机视觉检查不能省略。

---

## 7. 接棒者回填模板

测试完成后新增一份 `docs/evidence/` 记录，不要改写本交接的历史结论。至少填写：

```text
中心 OC 版本 / commit：
前端版本：
hosting 版本与机器：
Agent 类型与版本：
state 备份位置与恢复验证：

T0：通过 / 失败（证据）
T1：通过 / 失败（截图）
T2：通过 / 失败（run_ref、状态，不含原生 id 或内容）
T2b：通过 / 失败（只记字段名与是否存在，不导出敏感值）
T3：通过 / 失败（executor_ref、machine、agent、容量）
T4：通过 / 失败（hs_ ref、lease id、控制结果）
T5：通过 / 失败（刷新、断网、回滚）

是否允许进入发布：是 / 否
阻塞项：
回滚或后续动作：
```

证据中不得粘贴 token、secret、hash、provider 原生 session id 或 transcript。只记录 OC 不透明引用和聚合结果。

---

## 8. 代码入口

| 领域 | 入口 |
|---|---|
| 产品设计 | `docs/briefs/agent-session-executor-product-proposal.md` |
| Agent Session Tool | `oc_app/capabilities/agent/sessions.py` |
| 扫描与准备归档 | `oc_app/modules/agent/application/sessions.py` |
| Session 状态与页面投影 | `oc_app/modules/agent/domain/sessions.py` |
| Work Session 控制与执行器投影 | `oc_app/modules/work/application/leases.py` |
| HTTP 路由 | `oc_app/http_api/routes.py` |
| hosting 安全投影 | `hosting/oc_hosting/driver.py`、`hosting/oc_hosting/oc.py` |
| Agent 资源树与对象 | `frontend/workspace/src/surfaces/agent/agent-tree.tsx`、`agent-objects.tsx`、`agent-page.tsx` |
| 自动化实时控制 | `frontend/workspace/src/surfaces/automation/running-surface.tsx` |
| Work 执行器选择 | `frontend/workspace/src/surfaces/work/create-task.tsx` |
| Action 与流程 | `oc_app/capabilities/agent/actions.py`、`oc_app/capabilities/agent/actions/` |

