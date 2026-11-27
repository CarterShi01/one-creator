---
doc: report
report_kind: handoff
title: "CHANGE：持久 Operation、授权 diff 与右栏交接"
status: in-progress
owner: architect
workitem_ref: "workitem://one-creator/wi_20261126"
summary: "CHANGE 两阶段纵切已实现；主控已接正式组合，留存 ENTRY 修订前源码基线并由主控统一最终 PIN，保留真实原生文件日志/强杀验收边界。"
---

# CHANGE 开发交接

## 1. 已实现，不是 stub

- `oc_app/platform/change_operations.py`：持久 Operation 服务、显式 begin/apply/finish/resume/list/read、实时 owner 授权、租户/主体/凭据绑定、跨调用幂等键与结果回放。
- `operation_history.py`：共享 content Store 中的 JSON 快照 journal；`operation_context.py` 只承担一次受权进程内调用的关联，绝不假定它能跨 MCP/网络保留。
- `ProjectFiles` 写、建目录、移动、递归删除进入持久写链：先保存不可变 before/after 和 prepared intent，业务写入后持久 applied，再追加原 FileHistory 并关联 mutation。目录移动/删除逐文件保留版本，空目录有结构证据。
- 同文件连续版本边折叠首末；A→B→A、新建→删除保留原始写入并标无净变化；显式移动保留路径关系。相同内容摘要不证明连续：不同 Operation 穿插，即使外来写者又写回相同摘要，也必须分段。
- FileHistory 保留原 API/JSONL/内容寻址对象。新增可选 `operation_id`、`mutation_id`、`version_order`、恢复标记。没有旧记录迁移、没有追造历史目标。逐路径持久顺序避免延迟恢复的旧 append 把较新的业务版本错误地变成 history head，也不暴露无关资源的全局计数。
- `operation_diff.py`：UTF-8 原文 unified diff（CRLF/末尾换行元信息）、owner 已规范化/脱敏的结构字段 diff、二进制元信息、目录元信息、明确 too_large/truncated/unavailable；绝不事后读当前磁盘伪装历史版本。
- 列表/详情先逐 scope/资源实时授权；旧/新版本读取分别用 `version` 再授权。混合 scope 中任一个资源失去权限时，整个报告隐藏，避免通过意图、旧路径或总数泄露另一项目。
- HTTP adapter 和真实 Contexture Tool 纵切已验证。显式 `apply` 仍调用现有 ProjectApplication，权限、Type Role、CAS、领域写入与原事件发布均不绕过。
- 右栏默认一条 Operation 一行，展开资源、错误、原始证据，点击资源读通用 diff；并发分段、部分完成、失败、中断和无净变化可见。未关联旧记录标为单次历史，不按时间、会话或操作者猜分组。
- `ResourceChange` 可携带当前 `operation_id`；原 ChangePublisher 的逐事件顺序、订阅、observer、溢出/resync、SSE 公共字段选择均保留。没有 debounce 或丢弃原写入事件。
- Agent change notice 使用稳定 Operation key 和已存在的消息 producer/type 持久幂等；同 Operation 后续写入、跨项目和已读后再次写入不会产生重复通知；两个目标仍是两条通知。通知 ref 使用现有安全 scheme `oc-app://change-operation/{id}`，没有放宽消息模型允许的 scheme。Audit 未删减，Team 治理和分享人工 Send 未修改。

### 持久性和真实失败边界

数据位于共享内容根的 `content/.oc/history/`：

```text
log/<day>.jsonl
objects/<digest-prefix>/<digest>
operations/<day>/op_<yyyymmdd>_<uuid>.json
sequences/<path-hash-prefix>/<path-hash>
```

Operation 不持有跨调用锁，也不是跨文件回滚事务。一次同步 owner call 使用现有 root Store 锁，与文件/日志捕获一致；不同调用之间其他 Operation 可正常穿插。

ProjectFiles 的版本保存失败在业务写之前报错；业务已经写入而 journal/历史/receipt 不完整则返回 `committed=true` 的错误，不诱导安全重试。可信 owner 的 postcommit 投影 hook 连 Operation 边界创建失败也明确带 committed 错误，不把已发生领域提交伪装成安全可重试。恢复只信任 applied 标记或已追加的 mutation 证据；仅 prepared 的 intent 即使当前内容碰巧相同，也保持 uncertain，不冒称成功。已结束 partial 报告可补齐迟到历史，但不抹去原失败。

活动 lease 为 **30 分钟**，每次 journal 活动续期。构造及读取会扫描恢复；未超期的跨进程意图仍保留 open，避免另一个 worker 启动误中断正在执行的目标；到期只变 interrupted，不自动 completed。漏 finish 的已提交内容立即可见；超期后中断可见。显式 resume 不允许绕过 uncertain。

## 2. 首阶段精确接线合同（主控已完成的正式组合见 6.5）

自有包没有修改 `bootstrap/services.py`、`http_api/application.py`、`routes.py`、Account 现有 role/domain 或导航/SurfaceWorkspace/manifest。

### 2.1 Services

在同一 `file_history` 与 `project_api` 建立后：

```python
from oc_app.platform.change_operations import ChangeOperations

self.operations_api = ChangeOperations(
    history=self.file_history,
    tenant_id=self.tenant_id,
    project_api=self.project_api,
    authorize=self._authorize_change_history,
    clock=self.clock,
    changes=self.resource_changes,
)
```

构造函数会绑定 `self.file_history.operations`。**必须共享 ProjectFiles 正在使用的同一 FileHistory**，不能另建一份未接写链的实例。构造不会创建无内容的假 Operation；会恢复已有到期 journal。

授权回调固定合同为 **`authorize(path: str, action: str) -> None`**：

- `path` 是规范 space-relative 路径，例如 `projects/demo/resources/a.md`。
- `action` 为 `read`、`version`、`write`。
- 拒绝时抛 PermissionError/FileNotFoundError，不能返回 False 当成拒绝。
- Project 必须实时检查存在性和当前 Project 访问权；write 对应现有 update。历史删除文件不能要求当前文件仍存在，只检查其 Project/版本权限。
- 一个保守、可直接接现有服务的回调如下；其他 area 先沿用 space 管理权限，不能猜 Team/Work 的细粒度授权名称：

```python
def _authorize_change_history(self, path: str, action: str) -> None:
    parts = path.split("/")
    if parts[0] == "projects" and len(parts) > 1:
        self.project_api.get_project(parts[1])
        self._authorize_project_context(parts[1], action == "write")
    else:
        self._authorize_space_admin()
```

首阶段的原生元信息边界已在第二阶段扩展，详见第 6 节。`record_projection` 始终是可信 owner 的内部 hook，**不是**可让 MCP 自报“我改过领域”的通用写入口，不能由通用服务绕过 Team 治理或发明图版本。

### 2.2 HTTP 装配

```python
from oc_app.http_api.change_history import ChangeHistoryHttpApplication
```

在 `HttpApiApplication` 新增可选 `change_history` 字段；`try_handle` 在最终 `/v1/*` 404 前调其 `try_handle(scope, receive, send)`；`build_http_api` 用既有认证器构造：

```python
change_history=ChangeHistoryHttpApplication(human, channels.operations_api)
```

MCP Agent 使用下面的工具，不必放宽 `human` 的凭据种类。HTTP 不新增审批：写入照现有 owner 的实时授权和 CAS 执行。新 adapter 已包含无身份 401、无权 403/不可见对象 404、冲突 409、预算 413、字段 422、已提交但证据不全 503（`committed: true, retry_safe: false`）。

| 路径 | 输入 / 返回 |
|---|---|
| GET `/v1/change-history/operations` | `path=""`, `limit=50`（1..100）, `cursor?` → `{operations, next_cursor}` |
| GET `/v1/change-history/operation` | `id` → `{operation}`，含 deltas、原始 mutations、call 状态和 errors |
| POST `/v1/change-history/begin` | `{intent,scope:[spacePath],source?,parent_ref?}` → `{operation}` |
| POST `/v1/change-history/apply` | `{operation_id,mutation_key,action,project,path,body?,expected_etag?,target?,encoding?,title?}` → `{operation_id,mutation_key,result,replayed}` |
| POST `/v1/change-history/finish` | `{operation_id,outcome?:"completed"|"failed"|"interrupted",error?}` → `{operation}`；有失败不伪装 completed |
| POST `/v1/change-history/resume` | `{operation_id}` → `{operation}`；仅 interrupted，uncertain 拒绝 |
| GET `/v1/change-history/diff` | `operation_id,delta_id,segment=0` → `{operation_id,delta_id,interleaved,net_change,segments,next_segment}` |
| GET `/v1/change-history/version` | 上述 id + `side=before|after,segment=0` → 受预算约束的 base64 版本预览 |
| GET `/v1/change-history/download` | 同 version → 完整、重新授权的确定版本 bytes，no-store、attachment |

`action` 为 `write/upload/append/mkdir/move/trash`；project 是 slug、path/target 是 collection-relative 路径（如 `resources/a.md`）；expected_etag 为现有 Project API 的裸 SHA-256。跨调用的唯一公共关联是显式 `operation_id`，mutation_key 相同而 payload 不同明确 409；成功重试仅回放持久 receipt，不重复业务写/通知。

Summary 是 snake_case：`id,ref,intent,actor,credential_kind,source,scope,status,started_at,updated_at,finished_at,revision,mutation_count,resource_count,changed_count,no_net_change,interleaved,history_ids,paths,errors,parent_ref`。Detail 追加 `deltas,mutations,calls`。Delta 的 `segments` 才是授权 diff 的准确版本边；`net_change=unknown` 不应被客户端擅自转成首末净差异。

前端新增 query key 已在原有 `["space-files", ...]` 失效家族中，不需另加导航注册或修改 SSE 分类。HTTP 未装配时只有 404 才兼容退回旧历史；500/403 等不会被当成“空列表成功”。

### 2.3 Account 工具/声明

在既有 AccountRole 的 tools 中追加：

```python
from .change_operations import operation_tools
# tools=[..., *operation_tools()]
```

准确的 tool refs：

```text
account/begin-change-operation
account/apply-change-operation
account/finish-change-operation
account/resume-change-operation
account/list-change-operations       # read_only=True
account/read-change-operation        # read_only=True
account/diff-change-operation        # read_only=True
```

主控在 Account domain.yaml 的相关 read/mutation 声明登记这些 Platform Operations 面；标记为 factual/no-approval，不要挂 Team 审批或分享 Send。若登记 Resource，可用 `oc-app://change-operations` opens `account/list-change-operations`；单项 ref 是 `oc-app://change-operation/{id}`，详情 tool 以 operation_id 查询。没有要求另造业务模块或新常驻角色。

**已实际验证 Contexture ABI**：锁定 `202b414d...` 的 SystemAPI.invoke 会重新绑定显式 `principal=`，不能仅依赖外层 bound，更不能猜 invocation metadata 会跨调用透传。新增 MCP 测试使用真实 `compile_parts`/`SystemAPI.invoke` 和 `invoke_read_only`，逐次传当前 Principal、operation_id、mutation_key，五次实际文件写入后只形成一份报告。

## 3. 固定预算与已知限制

- 每 Operation 最多 1000 mutation / 500 owner call，快照最多 4 MiB；scope 最多 100，intent 最多 500 字符。
- 单次 apply body 最多 12 MiB；仍服从 Project owner 的文字/二进制/配额限制，不绕过原 8 MiB 文件预算。
- diff 每侧计算输入 256 KiB、4000 行、最多 4,000,000 行比较单元；unified/结构输出最多 96 KiB，结构字段最多 500。超过明确 too_large/truncated，不伪装完整。
- 多段 diff 每页最多 10 段，并返回 next_segment；一个大版本可以读取其 provider 有界的原始对象后判 too_large，完整下载依然受 provider 文件上限约束。
- 每天最多扫描 9999 个 Operation 文件，达到边界报预算错误而不是悄悄丢记录；没有新增破坏性自动保留/GC 策略。部署前应据实际量级确定归档/备份策略，不能直接删有报告引用的 objects。
- Windows 对 journal 的短暂 atomic-replace sharing violation 仅对**幂等快照**作 4 次有界重试；不会自动重试业务写或不确定外部副作用。
- 二进制提供元信息与授权确定版本下载，尚无专门图片并排预览。
- 共享 context Store 的现有跨进程 root 锁和原子写是前提；不宣称跨多种 DB/远程副作用具备事务回滚能力。

## 4. 本机实际命令和结果

每次 Python 验证使用用户指定的精确框架与隔离依赖：

```powershell
$base=(Get-Location).Path
$env:PYTHONPATH="$base\.gen\product-evolution-contexture-202b414d0318;$base\.gen\product-evolution-deps"
```

### 已通过

1. `py -3.12 -m unittest oc_app.tests.test_change_operations oc_app.tests.test_resource_changes oc_app.tests.test_resource_stream -q`
   - 首阶段最后结果：**84 tests，16.443s，OK，退出 0**（CHANGE 新增 26 例 + 原 publisher/SSE 58 例；第二阶段综合结果见 6.4）。
   - 后续组合运行将 TEMP/TMP 指到项目内 `.gen\change-regression-tmp`；新增用例本身只在 cwd 下规范长路径 `.gen\change-operation-tests\<uuid>` 创建/清理，SQL notice 测试显式 `close_pooled()`。
   - 覆盖真实文件持久化、五次真实 MCP、HTTP begin→写入→finish→diff→旧版下载、幂等、两个目标、真实线程 CAS、穿插后同摘要、移动/递归删除、无净变化、partial/failed、漏 finish、prepared-only 崩溃、提交后历史失败/receipt 失败、恢复晚于另一写者、租户/凭据/跨 scope/旧版权限、legacy 不回填、结构字段类型/缺失与 null、二进制/CRLF/大文件/缺对象、持久通知已读后去重、原通知政策与 SSE overflow 后报告重读。
2. `frontend\workspace` 内：
   ```powershell
   $register=([uri](Join-Path (Get-Location).Path 'scripts\test-register.mjs')).AbsoluteUri
   node --experimental-strip-types --no-warnings --import $register --test .\tests\views\change-history.test.mjs .\tests\views\resource-rails.test.mjs .\tests\views\space-files.test.mjs
   ```
   - **20 tests / 20 pass，退出 0**（新增 8 例、既有 rail/file adapter 12 例）。
   - Windows Node 的 `--import .\scripts\...` 不是合法 ESM specifier；最终命令使用绝对 file URI，未改测试 loader。
3. `npm run typecheck -- --pretty false`：退出 0。
4. 定向 `oxlint.cmd`：`activity-rail.tsx resource-diff.tsx resource-data.ts resource-page.tsx query/views/resource-activity.ts query/views/change-history.ts query/change-history.api.ts`，最新退出 0、无 warning。
5. `npm run check:architecture`：`Cockpit client-first architecture boundary passed`，退出 0。
6. 所有新增 Python 模块 compileall；自有 tracked diff 的 `git diff --check`：退出 0。
7. `npm --prefix frontend\web run check:css-tokens`：退出 0，`Cockpit CSS token references are defined`。
   - NAV 组合检查发现本包 `change-history.css` 的 7 个未定义 token，已在自有文件改用现有 `--oc-color-line/trace/chip/canvas/attention/attention-soft/instrument/graphite`；diff 增删色也复用既有 success/critical 语义色及 instrument 混色，不新增 palette token 或固定浅色主题色。

### 环境补齐和没有伪报通过的回归

- 首轮 SSE 58 例有 1 例缺 manifest 中的 `watchfiles`，不是业务失败。按 uv.lock 的 **watchfiles==1.3.0**，使用 `py -3.12 -m pip install --quiet --disable-pip-version-check --no-cache-dir --no-deps --target .gen\product-evolution-deps watchfiles==1.3.0` 恢复到隔离 target；未改全局 Contexture、vendor、manifest 或 lock。随后最终 84 例组合全通过。
- `py -3.12 -m unittest oc_app.tests.test_resource_change_owners -q` 曾运行 5 例，最终 errors=4；输出可确认原套件在系统短路径 TEMP 清理 pooled `oc.db` 时的 Windows `WinError 32`。不把它宣称通过，也没有改动原套件/无关存储。新增 notice SQL 测试已用规范长路径与显式 close_pooled，通过。
- 初轮前端 typecheck 遇 NAV 同时编辑 route.ts 的 TS2367，已通知该实施者；对方修复后本包 typecheck 通过。未代改其文件。

## 5. 主控/测试部署机真实待测

1. 主控已完成第 2 节组合根、HTTP 和 Account 声明接线，见 6.5；在最终语义 review/PIN/seed 后重编译能力快照，确认项目普通成员能读自己获权项目、不能由新的 Account tool root 获得 account.manage 或他人项目权限。
2. 对最终组合服务做完整认证 HTTP/MCP smoke，不把本包独立 ASGI/真实 Tool 纵切等同已验证最终路由表。
3. 测试机做跨**进程**争抢、OS 强杀在 prepared/applied/history/receipt/finish 各窗口、重启和真实文件系统故障；本机已验证实际线程并发和持久记录重开/故障注入，没有声称已做 OS 强杀或断电。
4. 浏览器/原生实机验证右栏展开、diff Dialog 键盘与焦点、二进制保存、手机窄屏、SSE 断线/队列溢出后重读；本机已做类型/adapter/架构和原 SSE 回归，未声称已跑最终桌面/浏览器交互。
5. 第二阶段已接原生 Team graph、Project 元信息和 Work Task 的真实提交 hook；仍需在部署机验证 SQL commit→跨介质报告之间的强杀间隙及补偿边界。现有旧记录继续兼容，不许为了“全覆盖”伪造历史 Operation。
6. 拷贝升级前备份整个 `.oc/history`（含 operations、sequences、objects、log），不要只备份 JSONL。回退旧服务仍可读新增字段的原 JSONL，但旧服务不维护新 Operation journal；禁止新旧写服务同时运行后声称新报告仍覆盖旧服务的所有写入。

本包未切分支、stash、commit、push、回滚，未触碰 official/site、official/identity、Account sharing/portable package 或生产部署。

## 6. 第二阶段增补：实际 owner 元信息与导入批次

本节是主控后续授权的增量；**第 4 节首阶段 84 + 20 的已运行记录保留，不以增量结果覆盖它。**

### 6.1 三个 owner 的精确回调合同

主控在 `operations_api` 和三个 owner 建立后接：

```python
self.project_api.record_change = self.operations_api.record_projection
self.work_api.record_change = self.operations_api.record_projection
self.work_api.change_batch = self.operations_api.owner_scope
self.team_api.record_change = self.operations_api.record_projection
```

- Project 的 create/update/transition 在原 CAS 提交后使用同一份 before/candidate，不事后重读当前行冒充 after。路径 `projects/{slug}/project.json`，ref `project://{slug}`。
- Work 的 **ObjectDbWorkStore 原事务内**捕获真实 before/after，在事务实际提交后交给 WorkApplication 的同步 hook；不使用易丢的 ChangePublisher observer 作事实源，不改变原 CAS/数据库 schema。路径 `work/{id}/task.json`，ref `work://task/{id}`。覆盖实际创建、标题、说明摘要/字节数、状态、依赖、分工及 Profile 版本坐标、归档；不复制说明正文、评论、lease/heartbeat/机器凭据。相同值、去重创建、仅材料投递字段不新增人类报告。`commit_plan` 使用公开同步批次，多个真实 Task 提交只一份报告，幂等查单不新增默认报告。
- TeamApplication 在真实 native authoring port 上设置同一回调；只有原有审批之后的 **GraphOwner.commit** 才记录，review/approve/outbox/release 不冒充定义变更。通过真实 `owner.read(graph_id, revision)` 读取确定旧/新版。单成员路径 `team/members/{name}/definition.json` / `team://role/{name}`，多成员用 `team/definition.json` / `team://definition`。只投影 Team Profile 子树；不复制 Account 根、connector 配置、tool schema、literal instructions。方法和 binding 用摘要/字节数表示，普通名称/说明/成员结构可做字段 diff。
- Hook 的失败显式 `OperationEvidenceError.committed=True`；原 owner 失效事件保留。历史失败不回滚真实领域提交，也不诱导盲重试。
- 可信 owner 记录可带稳定 `idempotency_key` 和原生整数 `version_order`；相同 native commit 的补偿修复同一份报告，而非重放业务或新增目标。修复不清除先前 partial 的真实失败。
- 只有业务白名单发生差异才记录；原生 revision/updated_at 单独变化不生成记录。Project/Work 的借用外层事务不能在内层声称已 commit，配置记录时在写之前明确拒绝这种用法；当前生产组合使用的独立 factory 提交路径已接通。
- 领域投影为 `kind="resource"`，只存 Operation mutation journal 与内容寻址对象，不混入旧 FileHistory 文件日志，也不把虚拟 `*.json` 选择器当成可恢复磁盘文件。真实文件日志、旧 native Team history 和 audit 原样保留。Team 新提交用 owner 明确提供的 `team:<revision>` 链接替换右栏重复行，不反推旧 Operation。
- Native 写入在已有 Operation 中先做 actor/scope/可继续检查，并在一次同步 owner mutation 的短边界内防止 finish 竞态；不跨 RPC 或整个导入 body 持锁。Work 创建的资源可凭实际 owner 的 Project 归属附着到已声明 Project 目标，不能由 MCP metadata 或客户端随意传 parent 来扩大范围。

权限回调不应继续把 `work/*` / `team/*` 一律当 space admin：

```python
parts = path.split("/")
if parts[0] == "projects" and len(parts) > 1:
    try:
        self.project_api.get_project(parts[1])
    except (KeyError, FileNotFoundError):
        if action == "write" and len(parts) == 2:
            self._authorize_project_create()  # 仅缺失的精确 Project 根写意图
            return
        raise FileNotFoundError("Project not found") from None
    self._authorize_project_context(parts[1], action == "write")
elif parts[0] == "work":
    if len(parts) == 1:
        self._authorize_work_access(None, "create" if action == "write" else "read")
    else:
        task = self.work_api.get_task(parts[1])
        self._authorize_work_access(task.get("project"), "update" if action == "write" else "read")
elif parts[0] == "team":
    self._authorize_tenant_resource(
        "govern" if action == "write" else "read",
        "team.declaration-governance-learning-usage",
    )
else:
    self._authorize_space_admin()
```

此为主控已接的真实 owner 权限组合；Project 缺失分支还会验证合法 slug。可信 postcommit recorder 只接内部 owner 已授权提交的事实，不额外要求写入者取得快照导出权限，不新增 update/approve 门。记录 API 不对 HTTP/MCP 暴露；查询 API 的 list/detail/旧新 version 都实时调用上述授权。普通 Operation `apply` 仍校验 write 并执行 Project owner。当前 Credential 的源权限约束仍由 Root/owner 执行，不把底层账号是 founder 当作无条件的资源授权。

**Work 历史 ACL 的明确前提**：现行 Task 的 `project` 是不可变关联，带 id 请求中的 `project` 只是关联断言，不是迁移目标。合法 update/status/dependency/archive 和 metadata 写入口都不能改变它；事务内额外断言防止异常文档投影绕行，recorder 收到 id/project 改变会明确拒绝，绝不按新归属记录旧正文。已用真实 SQL 测试错误关联参数、metadata 注入、异常投影回滚。故当前历史读取必须经当前 Task 及其固定 Project/tenant 授权，不另造 `work/scopes/*` / `team/scopes/*` 协议。未来若开放真正迁移或运维跨项目改行，必须先增加 owner 提供的前后权限证据/迁移规则；不得沿用当前不变量后只检查目标项目，也不能由 Platform 猜投影字段。

**公共 HTTP 错误边界已由主控接线**：`http_api/routing.py` 的 RuntimeError 分支优先识别 `getattr(error, "committed", False)`，返回 503 + `{"error":"operation_evidence_incomplete","committed":true,"retry_safe":false}`，不再由旧 `source_unavailable` 丢掉新 owner 错误的重要事实。本包没有抢改该公共边界；收口时已检查共享代码，主控反馈连同下述 SSE 精确 read-path 共 37 项测试通过。

**MCP 不依赖异常属性透传**：已实际确认锁定 SDK 会把 RuntimeError 遮蔽成 `UnexpectedToolError: Error executing tool update-project`，且 committed 属性丢失。对应 Project/Work/Team/Operation 写工具增加薄层结构化 `ok:false/committed:true/retry_safe:false` receipt；普通权限/CAS 拒绝不因此放行。Project/Work/Team 的真实 MCP 故障测试覆盖此边界。

**报告失效事件已由主控接线**：只聚合报告自身的失效，不合并或丢弃原 owner 事件。`ChangeStreamHttpApplication._visible` 的 read-path allowlist 已给 `space` 加 `("/v1/change-history/operation",)`，且只允许该精确路径；事件固定以 `{id: operation_id}` GET 探测、`aggregate=True`，整份报告无权则不投递，不拿虚拟 JSON 当磁盘目录。前端原 Work/Team 事件也已加入 `space-files` 查询族失效。收口时已检查共享代码；finish/partial 独立报告失效不再缺公共 allowlist 接线。

### 6.2 Account import_commit 的公开同步批次 API

```python
with self.operations_api.owner_scope(
    intent="导入项目资料",
    scope=[f"projects/{target_slug}"],
    actor=self.caller().ref,       # 可用裸主体 ID、principal://ref，或省略用当前认证主体
    source="account-import",
) as operation:
    # 原有 create/pause/upload/write/resume owner 调用，保持权限与幂等不变
    ...
operation_id = operation["id"]
```

这个 API 已实现并通过真实 Project + ProjectFiles 用例，不是假 begin：

- **实际 bind 当前 operation_context**；文件写链与三个 owner 的原生版本记录会加入相同 id，默认只一条人类报告。
- 同步嵌套加入已有绑定，不得扩大 scope；也可显式传 `operation_id=` 加入一个仍 open、主体/凭据匹配的 Operation，此时不代外部调用者 finish。
- 只在创建新批次时预检 `authorize(path, "write")` 意图，允许主控用上例 Project.create 分支处理尚不存在的项目根。scope 只能列出本次目标，不能用用户/信封传入 actor 或远端 sender 冒充当前本地主体。
- 主控仍调用原 owner 创建项目；授予 intent 不等于创建权限。read/list/version 不继承“项目可以创建”的例外，项目不存在仍不能读取历史。
- yield 前释放 root 锁，不跨调用持锁。正常结束按真实证据 finish；异常保留 partial/failed/interrupted，先前有已提交效果则抛 committed 异常。不要捕获后把整个 import 当作无效果而盲目再执行。
- 零效果的 completed 自动批次不进入默认人类列表，但其 intent journal 保留；A→B→A 有原始 mutation，仍保留一条“无净变化”报告。
- 只用公开 `owner_scope`（`batch` 同签名兼容）与 `operation["id"]`，不要求主控调用 `_begin/_context/_owned` 或手动操作 ContextVar。主控已接的公开签名不再变更。
- 错误只持久化安全的类型/committed 信息，不把导入层异常中可能包含的 Account 信封正文、凭据或整个验证 input 复制到 Project 报告。

### 6.3 Agent 使用引导和主控 PIN/seed

新增 `capabilities/change_operation_guidance.py`，通过集中 `capabilities/actions.py` 注入每个现有 Agent Action，同时接入 Project root/resource、Agent root 和旧资料 write/append Tool 描述。它明确指导同一目标 **begin → 每次显式 apply(id,key) → finish（包括异常）**；读操作不 begin；旧裸 write/append 不会自动继承此前 begin，真正单写兼容路径仍标单调用。Team 治理、分享人工 Send 没有被该指令绕过，也没增加审批队列。

**有意的能力文字校准**：示例固定为 `notes/decision.md` / `resources/overview.md`；删除了共同前言“OC's Tools cannot delete”的过时绝对断言。新增 wrapper 的 move/trash 仅为 editable collection 内经 owner/CAS 的移动、可恢复回收，文件内容先保留以便受权恢复，绝非任意路径或永久删除。某个旧 Action 仍规定“只建议、人来回收”时继续遵守更严格边界。没有放松 Team 治理或人工 Send。动作写作规范已同步更新。

没有修改 Project/Team 分享 Action 声明。以下 34 个 program 的 UTF-8 原始 instructions source SHA-256 已从真实 `compile_parts` 结果计算，是 **CHANGE 交付、主控最后公共 ENTRY 校准前的源码基线，不是最终 PIN 清单**。主控随后按 C03 统一移除公共前言中逐文件/逐版本求审批的矛盾，保留明确目标授权、扩范围/不可逆/owner 明确门、Team 治理、分享人工最终 Send 和 Action 内更严格限制，并统一 review/PIN/seed；本包不再覆写该 ENTRY/相关收口段，**不放宽任何语义 gate**。最终哈希与 PIN 以主控生成物为准。此外 `project/resource/write`、`project/resource/append` 的 routing description 有引导文本变更，能力快照也应重生成。

```text
agent sha256:12efae78f60fc23b38f01c665a6c78e0f21bfad9ad9981cbbfd9c80c78e0467a
agent/archive-session sha256:7b4fe3d656f542bc3b1416bbfe951c43b2604711fd42169f3ca41ff82a104747
agent/inventory sha256:5c3a8df70c34cf5588ffd83b01996a97a7ee7bbd24a81c9538f08985278cb575
agent/resume sha256:a2ee03ce37bbfc46adf3e6bf03bb8eb0455db899e07201106587e85bf859655b
agent/organize-sessions sha256:32dd1d67f82068c629bb7c029e7afb7de8116a6ff2c34233f9e964c806d77e57
agent/prepare-scanned-session sha256:0dd21b62299dbb94840a2eeff59d4c1a238917a514924f203720486408fb0f44
agent/archive-selected-sessions sha256:e84ec71ff43a54fe7a1e3500c867a42edd219f215245469b5ef66f64df093bbd
project sha256:df81890fc08c45d58b96ea2042688f7ae0519e52668844a449e04c28c11f4988
project/resource sha256:86a5cbd02f9ec63570871ed8da922a72e2cc4be5f62eabaf631989f793e880f7
project/save sha256:4f1b8b829081fda63ce3f0696a4b57eddac5391703d4940e8bd82b85dd6c21ee
project/organize sha256:bcbd034ee9e5f2a0c7a8bca4d0f5e88c350c6a5a8550609f3374919dcebdde3f
project/merge sha256:cc237d5e30a082c493ddd9922c4497f66869d6c8f58b20e165380c321711c860
project/distill sha256:92ff61d2050a540125be96dd9e287b2a82246f2820eeb394c46e1a6d575ed6fb
project/create sha256:b9d7c28dc23751127aae246468092ebf44953e0d817fe93bc3d6e0c910caf40e
project/create-sub sha256:46aa1e7a0ff31c1c1e53968a5032bdebed91b962570aeefbdef3bf596184c8d8
project/use sha256:df7cb54c232104cc16272fad1f5194503395ada3e26725120cdcc916b4901c01
project/plan sha256:f327e9937c279d3eff12bf595a49c4a8c2547fd184f022dd2da90efcda6582fd
project/organize-all sha256:78541c89c64449917391d25592afd20c6f57ce57f8b15e99cc308243e13b4417
project/review-portfolio sha256:6c45c919eee1fefbfa730e6820cdea6cca2e0b69962797618b06483a0dd1dd2d
work/plan sha256:0f94f604bcc14ca5d639b9bad035455f728e0ec8291351d593689aaec6628127
work/take sha256:3c6cb0f70800b53aff21d7121f82f30a36453ca8612d18a259c94859009fd7a4
work/take-task sha256:cff6be0b55a9a8081c7be294414bfb8fe395b4b7e579f9594934021d1f3fa21a
work/split sha256:0bf7178d16daeaa3d34ecdc4dff347ef64ec8432446bb902172c03365ba91e7a
work/explain sha256:0d7964f0dd2160db3729e3ea159cac2df3b89212889e7c7098a9f4b7809cdd76
work/tidy sha256:2142506b562cae9933434374424697626398aa177f9d6a2a28fab405b2406e00
team/consult sha256:7f9183861859bd44593ed5e4996999471e0dd21275c01e5fff22c83e4f76bac6
team/discuss sha256:4a0db8ad57876625f88c2247cda398a3e55674f822fabe90312f49f6f565e4f5
team/capture sha256:267832febb0b3884df4682b7a9d2baf67ee0119af5a7c0ef6969c35367cbfea3
team/capture-member sha256:f29eaf2de258a994d34ed7af79b6090c03627fc82c02adc123c94124f7a33942
team/hire sha256:6d39d4dfde398022568a7c22d0b9b92dcf4f4b4e6f09925cce341bdac9b460b3
team/assign sha256:02b4668f7891edcfd1cae99b09d32459f3cf106023b633fb0c813f6c381cd130
team/organize sha256:9f62e8461e5c2ef889536409a0b7e11a2ef239ccce0e3581e2e7608859d76cfb
team/gaps sha256:b05980464f4823a40045fc1a4028da157566ad8c1a08888f612601b224035b53
automation/review sha256:1281e694aff907f5ba3e5227a2f1652cb883fb1149ee699f6f53877697092e19
```

### 6.4 第二阶段验证状态

- 完整新增及首阶段回归，Python 环境仍使用第 4 节精确 `PYTHONPATH` 与 `py -3.12`：
  ```powershell
  py -3.12 -m unittest oc_app.tests.test_change_operations oc_app.tests.test_change_owner_projections oc_app.tests.test_resource_changes oc_app.tests.test_resource_stream -q
  ```
  **114 tests，34.508s，OK，退出 0**。其中首阶段 84 例原样保留，第二阶段新增 30 例。包括真实 Project/Task SQL、反序完成的并发 recorder、旧/新确定版本、public owner_scope 真批次、新项目未来 scope、partial、安全错误记录、零效果批次、Work 计划多 Task 聚合/幂等查单、Task project 关联断言/metadata 注入阻止/事务回滚/recorder 拒绝跨项目伪快照，以及真实 MCP 的 committed 结构化失败。额外权限用例确认：非 Founder 只有目标 Project read 与 Work create/read、明确没有 tenant/Project-update 权仍可规划；原 Team 可提案者只触发原 tenant create，不触发新增 govern/approve 或 definition recorder。
- 前端在 `frontend\workspace` 运行与首阶段相同的 file-URI loader，四个精确 selector：
  ```powershell
  node --experimental-strip-types --no-warnings --import $register --test .\tests\views\change-history.test.mjs .\tests\views\resource-rails.test.mjs .\tests\views\space-files.test.mjs .\tests\app\resource-changes.test.mjs
  ```
  **28 tests / 28 pass，退出 0**；原先 20 例保留。新增 Team member 对象归属、owner native-history 链接去重，原 resource-change 7 例亦覆盖新增 Work/Team→报告查询族失效。
- `npm run typecheck -- --pretty false`、自有 TS/TSX（含 `query/resource-changes.ts`）定向 `oxlint.cmd`、`npm run check:architecture`：均退出 0。`npm --prefix frontend\web run check:css-tokens` 退出 0，未定义 token 已修复，不新增 palette token。
- `py -3.12 -m oc_app.tests.check_work`、`py -3.12 -m oc_app.tests.check_project_mcp`、`py -3.12 -m oc_app.tests.check_actions`：均退出 0；Action 合同实际输出 **31 Agent + 23 direct / 5 modules pass**。
- 从真实 `compile_parts` 的 instruction 文本重新计算，并用正则读取本报告 6.3 表逐项比较：**Source hashes verified against report: 34，退出 0**。此为主控最终公共 ENTRY 修改前的基线核验；此后本包未再改任何 program instruction，主控 C03 收口后的哈希以其最终 PIN/生成物为准。MCP 薄层保留原输入参数 schema，不用该改动放宽语义 gate。
- Team 的 native GraphOwner 定向测使用显式 `test-memory` JournalPort；保留真实 native admission/approval/commit/历史读取，业务 SQL 与 Operation 历史真实落盘。Contexture FileJournal 明确禁止源码 worktree 内的 journal，本包没有绕过该保护或向仓库外写临时数据。该 fixture 不具原生 FileJournal 的 durable release 资格，测试必须断言 release guard 拒绝，不宣称验证了真实 release/FileJournal/强杀持久性。
- 第一轮第二阶段测试发现的问题均已定向修复后复跑：新项目测试 ACL fixture 未包含创建目标、线程池 SQL 句柄须在所属线程关闭、slots 测试对象须 patch class 而非实例。没有借此改无关存储/原旧测试，也没有把中间失败误报通过。
- 按主控后续文档生命周期反馈，仅修正三处直接相关项：`cockpit.md` 删除已退役 `MobileReviewsSurface.tsx` 锚点，改为真实轻量端 `MobileNextApplication`/`MobileUserSurface`/router，并将旧 `/m/review` 描述为桌面交接；`action-writing.md` 首次 Resource 和 `http.md` 首次 Contexture 链接 glossary。目标文件存在性与链接已定向检查，未冒称无关 research/delivery 的全量生命周期错误已清零。

### 6.5 主控已接的正式组合、验收口径与剩余边界

以下是**主控在同任务中反馈并已接的正式组合**，不是声称已部署生产：

1. `AccountSharing.import_commit` 使用本包公开 `owner_scope`，支持 nested/null 兼容；partial 结果用内部错误保留为 partial，不假装 completed。主控真实 Project + Account + Operation 用例反馈：一次导入 2 文件只一条 completed 报告，非 mock 历史。加上 metadata hook 后，预期另有一个 `projects/<slug>/project.json` 结构 delta；创建/暂停/恢复的同资源边可折叠，不应按“只有两个资源/两次 mutation”硬编码断言。
2. `project_api.record_change`、`work_api.record_change`、`team_api.record_change` 已绑定 `record_projection`，`work_api.change_batch` 已绑定 `owner_scope`。Root 的精确新项目根 write intent 检查真实 Project.create；读和 version 不走此例外。
3. Root 对 `work/<id>` 通过真实 get_task 和当前 Project/tenant 权限；Team 走原 tenant read/govern，不用 account.manage，也不把 SpaceAdmin 当细粒度授权替身。当前 Task 所属 Project 不可迁移是这一历史权限推导的明确安全不变量，已按主控澄清收口，没有新增迁移功能或新路径协议。
4. 主控所有的 `ManagedTeamSpace.commit/commit_member` 已接两个公开 helper，覆盖普通 Space、朋友和市场的接受路径，不止 Team draft：
   ```python
   with team_definition_mutation_scope(preview=preview, actor=context.actor_id):
       receipt = owner.commit(preview, approval_ref=approval)
       record_team_definition_commit(
           record_change, owner=owner, graph_id=graph_id,
           before_revision=preview.prepared.base.revision,
           receipt=receipt, actor=context.actor_id,
       )
   ```
   helper 校验真实 owner 的 receipt，要求 immediate native base revision，读取精确旧/新版，稳定 key 可修复同一份报告。主控不用调用任何 CHANGE 私有 helper。
5. 主控反馈首阶段组合曾完成冷编译 **272 节点 / 5 Resources**、33 个私有分享/Project/HTTP 用例及 3 个真实 Python↔Node↔Project 组合；这是主控运行记录，本包未冒称自己执行。34 个 program 的统一 review/PIN/seed 及原生 Team/专家往返由主控结合最终公共 ENTRY 的 C03 校准继续，不降低 gate。
6. 主控后续反馈真实 Python↔Node 分享/类型 HTTP 合计 **65 tests** 再次通过，Project update 人类 CAS/usage 已接，隔离 `-I` 子进程导入及 **650 app / 18 native** 源码门禁通过，中文 native 名/稳定 profile_id 的公共路径翻译 4 例通过。此为主控执行信息；本包 Team 投影以稳定 profile_id 为资源身份，native receipt/版本坐标为证据，不依赖显示名称猜历史。正式 native 往返仍待主控最终 PIN 稳定后跑。
7. 主控最终确认 routing committed 503 + stream 精确 operation read-path 已补并 **37 项测试通过**；本包也已定向阅读共享代码确认两条公共接线存在。该结果归主控执行，不与本包 114 项简单相加冒称独立覆盖数。

最终组合仍需主控/测试部署机准确复核：

- 公共 HTTP committed 错误映射和 `space` 元报告失效事件 GET allowlist 已接且主控 37 项回归通过，不再列作漏接。测试部署机仍需覆盖真实浏览器 SSE 重连、finish/partial 刷新与权限撤回后的缓存/下载失效。
- 真实 native FileJournal、正式 managed Team/专家导出→接受→release→serving 的往返；本包 native unit 使用明示的 memory port，不冒称 native journal 断电/强杀验收。
- 原生 SQL→跨介质报告之间的硬杀窗口不具共同事务原子性；正常错误已明确 committed，已有 Operation/版本证据会保留 partial/interrupted。硬杀发生在 native commit 而 postcommit hook 尚未持久化时，不得拿当前 DB 值补成假的旧版或假称已具备完整 outbox。若测试部署要求覆盖该窗口，应在原 owner 事务内接真实 outbox/可恢复证据，不另建业务权威。
- Task 迁项目当前不支持；任何后续功能/运维绕行改 project 的方案必须先设计 before/after 历史 ACL，不能按新项目读取旧快照。被硬删除/无法再按当前 owner 授权的资源，历史可保守不可读，不由通用层 SpaceAdmin 自动放行。
- Team recorder **仅记已接纳 native definition**，不记普通 create_draft/草稿保存。现行 create_draft 原本已要求 `team.govern` 能力和 tenant `create`；本包既未放宽该旧规则，也没有把 tenant create 抬成 govern。提案、审阅、接受和 runtime serving 必须保持各自事实，不因报告层多一份数据而扩大权限。
- Team 的 method/binding 和 Work 说明只存 digest/字节数；不是全文归档，不能承诺从该投影恢复原方法/正文。Account 收件正文、凭据、lease/heartbeat 不进入本报告数据。
- 单 Operation 的 1000 mutation / 500 apply-call / 4 MiB journal 预算仍有效，导入/计划的预览应计入 Project 创建/暂停/恢复等 metadata 开销，不能宣传无限大批次或在触限 partial 后盲重跑。
- 文档改动严格限本交接与 `docs/design/30-interfaces/action-writing.md`、按主控点名修复的同目录 `cockpit.md/http.md`；没有并改主控 README、privacy、P-0001、modules/collaboration，未动 NAV handbook/导航、Account sharing/portable package、生产配置。
