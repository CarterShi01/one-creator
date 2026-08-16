---
ticket: 2026-08-14-context-refactor-closeout
seq: 001
side: dev
---

# Context 重构 P13–P15 核心机收口 — 001 · dev → core

> ⚠️ **本文件推上去之后不再修改。** 更正或补充必须写下一条消息。
>
> 本单把 Context 重构的剩余工作交给核心机。必须严格串行执行 **P13 不可逆 fresh cut → P14 旧
> Context 退役 → P15 恢复/Canon/release 收口**。不得为了赶进度绕过人工确认、备份或恢复演练。

## 基于哪个 commit

```text
one-creator@b61f24ec366bcb8048ded6341fea7bf7a8673910
  WorkItem 生产读写已切到中央 Object DB；Memory/Desk mutation 已迁出 ContextManager；
  deletion manifest 只有只读 inventory，尚未执行生产删除；全量 brain-mcp selftests 已绿。
oc-cockpit@N/A
  本单不要求另一个仓库配合。
```

核心机先拉包含本 brief 的最新 `master`，并确认上面的实现提交是祖先：

```bash
set -euo pipefail
cd /path/to/one-creator
git pull --ff-only origin master
git merge-base --is-ancestor b61f24ec366bcb8048ded6341fea7bf7a8673910 HEAD
git status --short
```

预期除核心机明确知道的本地 ignored runtime 文件外，仓库工作树干净。**不要提交 `.env`、凭据、生产
manifest、数据库、备份或恢复产物。** Git 提交作者只使用：

```bash
git config user.name "Kexing Shi"
git config user.email "kexingshi@microsoft.com"
```

## 一、不可违反的边界

1. `$OC_STORAGE_ROOT/state/oc.db` 是**新中央 authority**，只备份、验证、保留，绝不能作为旧数据删除目标。
2. P13 删除候选只能来自 `$OC_STORAGE_ROOT/state/tenants/<principal>/oc.db` 及 manifest 明确关联的旧
   Work Unit/Backlog/export/runtime；任何未被 manifest 解释的对象都必须使 dry-run 失败。
3. 删除前必须停止所有 Brain/Runner/Gateway/cron writer，并证明停机窗口内数据库与目录 hash 不再变化。
4. 快照/SQLite 备份必须位于 `$OC_STORAGE_ROOT` 外；恢复只能恢复到全新临时根，不能覆盖生产路径。
5. 删除必须绑定：`deletion manifest sha256 + backup receipts + restore drill receipt + cleanup dry-run receipt +
   人工确认 receipt`。脚本默认拒绝 destructive mode。
6. **001 本身不是人工删除确认。** 完成下文“确认前阶段”后，core 必须先写
   `002-core-report.md`，`status: needs-dev`，贴 manifest digest 和各闸结论，然后停止。只有创始人针对该
   digest 明确确认后才可执行删除；不能把以前的原则性同意当作本次 receipt。
7. P13 未完成不得开始 P14；P14 未完成不得宣告 P15 release closeout。
8. 不迁旧 WorkItem，不保留 dual reader/writer，不加 compatibility fallback。
9. Records 可保留历史 `target_ref`，但 validator 必须把它识别为 historical ref，而不是 live orphan。
10. 日志只回报最小诊断片段；token、cookie、密码、authkey、数据库正文和 `.env` 必须打码。

## 二、确认前阶段：P13 inventory、备份、恢复演练、dry-run

### 2.1 环境与基线

```bash
set -euo pipefail
cd /path/to/one-creator
: "${OC_STORAGE_ROOT:?OC_STORAGE_ROOT must be configured on core}"
: "${OC_STORAGE_SNAPSHOT_ROOT:?OC_STORAGE_SNAPSHOT_ROOT must be configured outside authority}"
test "$(realpath "$OC_STORAGE_ROOT")" != "$(realpath "$OC_STORAGE_SNAPSHOT_ROOT")"
case "$(realpath "$OC_STORAGE_SNAPSHOT_ROOT")/" in
  "$(realpath "$OC_STORAGE_ROOT")/"*) echo "snapshot root is inside authority" >&2; exit 1 ;;
esac

bash -n brain-mcp/run-selftests.sh
bash brain-mcp/run-selftests.sh
python3 domain/ops/validate_domains.py
python3 domain/ops/gen-domain-capabilities.py --check
python3 storage/storage-ops/doctor.py \
  --storage-root "$OC_STORAGE_ROOT" \
  --snapshot-root "$OC_STORAGE_SNAPSHOT_ROOT" \
  --require-activation --require-backups --json
```

严格 Doctor 若红，先修备份/activation，不得把 warning 降格后继续删除。

### 2.2 先补齐 P13 安全工具

现有 `tools/workitem_fresh_cut.py` 只会生成只读清单，尚未覆盖计划要求的全部对象，也没有 destructive
执行入口。先以正常代码提交补齐，并扩展自测。至少要求：

- 每个旧 WorkItem：`ref/revision`、唯一 required Work Unit ref、live/archive path；
- Board：board ref、root card、card count、DAG/Backlog 实际路径；
- runtime：lease、run event、runner execution、checkpoint；
- artifact refs、pending/session anchors；
- recovery WorkItem export 与 `export_state`；
- record refs及其“保留历史引用”策略；
- 每个数据库、目录、待删文件的大小与 SHA-256；
- manifest 中明确区分 `legacy principal DB` 与 `state/oc.db`，中央 DB 出现在 protected inventory，不能
  出现在 deletion targets；
- `--dry-run` 对 manifest 逐项重查，遇到新增、缺失、hash 漂移、未知对象、活跃 writer 或 unresolved
  Work Unit 时非零退出；
- destructive mode 必须显式给 manifest、manifest digest、backup/restore/dry-run receipts 与本次人工
  confirmation receipt；任一缺失/不匹配即 fail closed；
- SQLite 删除使用单事务，文件删除先移入同文件系统 quarantine，全部验证通过后才最终清理；失败时不
  产生“数据库删了一半、文件删了一半”的假成功；
- 加入 crash/retry、错误 digest、把中央 DB 当目标、未知对象、writer 未冻结等反例测试。

不要把 production 路径、principal 名或 manifest 内容写进测试 fixture。完成后执行：

```bash
python3 tools/workitem_fresh_cut.py --selftest
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_workitem_fresh_cut.py
bash brain-mcp/run-selftests.sh
```

### 2.3 冻结 writer

按核心机实际部署拓扑停止所有会写 WorkItem/runtime/Work Unit/Backlog 的入口。至少核对并停止：

```text
brain-mcp
brain-mcp-orchestrator
brain-mcp-cockpit-bot
oc-runner-hermes
oc-run@claude
oc-run@codex
Hermes cron / Gateway inbound writer
```

服务名以核心机实际 `docker compose ps` 和 `systemctl --user` 为准；不要猜不存在的 unit。report 中必须
记录停止命令、退出码、停前/停后状态。冻结后连续两次计算 legacy DB 与待删目录 hash；两次必须相同。

### 2.4 生成唯一真实 deletion manifest

旧 principal DB 的发现边界固定如下，不能扫描任意 SQLite 后“顺手删”：

```bash
set -euo pipefail
CUT_ID="$(date -u +%Y%m%dT%H%M%SZ)"
CUT_ROOT="$OC_STORAGE_SNAPSHOT_ROOT/context-workitem-fresh-cut/$CUT_ID"
mkdir -p "$CUT_ROOT"
chmod 700 "$CUT_ROOT"

mapfile -d '' LEGACY_DBS < <(
  find "$OC_STORAGE_ROOT/state/tenants" -mindepth 2 -maxdepth 2 \
    -type f -name oc.db -print0 | sort -z
)
test -f "$OC_STORAGE_ROOT/state/oc.db"
printf 'legacy principal db count: %s\n' "${#LEGACY_DBS[@]}"

ARGS=()
for db in "${LEGACY_DBS[@]}"; do ARGS+=(--db "$db"); done
python3 tools/workitem_fresh_cut.py \
  "${ARGS[@]}" \
  --storage-root "$OC_STORAGE_ROOT/durable/git/projects" \
  --output "$CUT_ROOT/deletion-manifest.json"
sha256sum "$CUT_ROOT/deletion-manifest.json" | tee "$CUT_ROOT/deletion-manifest.sha256"
```

如果没有 legacy DB，工具仍须生成“零删除目标”的受保护清单，随后证明旧 Work Unit/Backlog/export
也为零；不能把“DB 数量为零”直接当作 P13 完成。

### 2.5 完整备份与空目标恢复演练

必须同时完成：

1. `$OC_STORAGE_ROOT/state/oc.db` 中央 DB 的一致性 SQLite backup；
2. 每个 legacy principal DB 的一致性 SQLite backup；
3. durable Git commit + push，且远端 HEAD 回读一致；
4. Work Unit/Backlog/exports 已包含在 durable Git 备份并可从空目录 checkout/verify；
5. 每个 Desk principal 的 snapshot（若存在）；
6. Hermes Provider snapshot（writer 已停，使用 `--source-stopped`）；
7. 所有 SQLite backup 在新的临时目录恢复并通过 `integrity_check`、`user_version`、table counts 与业务
   semantic inventory 对账；
8. snapshot 在新的临时目录 restore + verify；不得恢复到生产根。

仓库已有的 primitives 必须复用，不要另造不校验 checksum 的 `cp` 备份：

```text
storage.sqlite_backup.create_backup / verify_backup / restore_backup
storage/storage-ops/backup_git.py --commit --push --json
storage/storage-ops/backup_snapshot.py --create|--verify|--restore
storage/storage-ops/doctor.py --require-activation --require-backups
```

所有 receipt 保存到 `$CUT_ROOT`，不要进业务仓 Git。恢复演练完成后，再运行新工具的 cleanup
`--dry-run`；结果必须为零 unresolved/unknown/drift，并记录 digest。

### 2.6 强制停在人工门并回报

新建并单独提交：

```text
docs/handoff/2026-08-14-context-refactor-closeout/002-core-report.md
```

frontmatter 必须含 `status: needs-dev`。报告只贴：

- 实际 `HEAD`；
- writer freeze 事实；
- legacy DB / WorkItem / board / card / Work Unit / export 的数量汇总；
- deletion manifest SHA-256；
- 中央 DB protected inventory 结论；
- backup、restore、dry-run receipt 的 SHA-256 与 green/red；
- strict Doctor 与新 WorkItem E2E 结论；
- 明确一句：`尚未执行 destructive cleanup，等待创始人确认该 manifest digest`。

不要贴数据库内容、真实文档正文、密钥或完整生产绝对路径。写完 report 后提交并推送，然后停止。

## 三、收到针对 manifest digest 的显式人工确认之后

只有后续不可变消息明确给出同一个 manifest SHA-256，并确认 backup/restore/dry-run receipts，才执行：

1. 再次证明 writer 仍冻结；
2. 再算一次目标 hash，必须与 manifest 相同；
3. 运行 destructive cleanup；
4. 运行 post-cut Doctor、orphan scan、新 WorkItem 全链 E2E；
5. 启动只包含新 authority writer 的服务；
6. 创建一个全新 WorkItem，验证中央 DB → Work Unit → Board/DAG → Runner/Gateway Session →
   Artifact/Record 主链；
7. 确认生产代码无 legacy `WorkItemStore()` reader/writer、无 `context.root_ref`，legacy principal DB 中无
   live WorkItem/runtime authority；
8. destructive 失败只能按 receipt 从 cutover 前**整环境恢复**，禁止局部恢复后与新数据合并。

P13 完成门：新 WorkItem 全链、post-cut Doctor、orphan scan、dry-run after-state、无 dual
reader/writer 全绿。将执行结果写入下一条 core report；P13 绿后才能继续 P14。

## 四、P14：旧 Context 与双读面退役

目标是只保留 `domain/context.py`、各领域 `context.py` 与 application Context compiler，不再保留顶层
Context 一级公民或兼容读面。按以下顺序实施，避免先删 provider 后炸运行链。

### 4.1 先迁消费者

- 将 `context/api.py` 中仍被使用的 ref parsing 下沉到对应 owner Resource boundary；
- WorkItem harvest/document 语义归 `workitem/` / Work Unit；
- Desk ref/template 归 Desk Resource；
- Project/Goal Resources 直接由 owner provider 暴露；
- budget/trim 只留在 Context compiler + Disclosure；
- global discovery 改为 Capability Catalog + MCP resources/list/templates；
- Panel/source/dist/mock 中不再调用 `context_read`；生成产物必须由真源重建，不能只手改 dist。

重点检查：

```text
brain-mcp/domains/work/workitem_service.py
brain-mcp/app/context_resources.py
brain-mcp/app/context_reader.py
brain-mcp/app/desk_resources.py
brain-mcp/app/context_resources_api.py
brain-mcp/server.py
brain-mcp/kernel/boundary/persona.py
cockpit/panel/src
cockpit/panel/dist
team/core/roster.yaml
```

### 4.2 再删除旧一级公民和聚合面

- 删除 `ContextManager`、`context/model.py`、`context/manager.py`、`context/domain.yaml`；
- 从 `gen-citizen-manifest.py` manager registry 与 `validate_domains.py` domain closed set 移除 context；
- 删除 `context_read` Tool、`context://index` Resource 和手写 extra resource aggregation；
- 删除 carrier catalog compiler/validator、生成物、CI、旧 tests/fixtures/README/install glue；
- WorkItem 文档脚本若仍在 `context/workitem/`，迁到 WorkItem owner 后再删旧路径；
- 重新生成 `.gen/domain-capabilities.v1.json`；Memory/Desk capability 数量不得减少；
- 不得重新引入长期 compatibility layer。

### 4.3 P14 完成门

对**运行代码、配置、生成物和 CI**搜索，以下六项必须为零；历史 ADR/brief 中的文字记录允许保留：

```text
ContextManager
context_read
context://index
context.root_ref
carrier-catalog
board_ref_for_context
```

同时执行：

```bash
python3 domain/ops/validate_domains.py
python3 domain/ops/gen-domain-capabilities.py
python3 domain/ops/gen-domain-capabilities.py --check
bash brain-mcp/run-selftests.sh
```

还必须跑 Storage、Runner、Cockpit/Panel 相关测试和构建；`resources/list`、`resources/templates/list`、owner
Resource read、ContextPack 编译、WorkItem close/harvest 均须有正反例。

## 五、P15：Recovery、Canon 与 release closeout

### 5.1 Empty-root recovery acceptance

在全新临时根，从已验证备份恢复并语义对账：

- center Object DB：Area/Goal/Focus、Project/member/Intent、WorkItem/runtime；
- Project documents、Work Units/Backlog、Memory、Desk、Notebook、Provider Home；
- 相同 subject/environment 生成相同 ContextPack hash；
- explicit refs 全部可解析；
- unavailable external authority 显式报错，不能静默删除 Source；
- backup/recovery 路径不成为正常读取 authority。

产出机器可读 receipt（hash、table counts、semantic inventory、测试 commit），存于 snapshot/recovery
区域；Git 只提交无生产数据的测试、runbook 与结果摘要。

### 5.2 Canon 更新

按实际终态更新下列 current design，并刷新 `last_reconciled` 与代码锚点：

```text
docs/design/2-interfaces/context.md
docs/design/2-interfaces/context.md
docs/design/2-interfaces/context.md
docs/design/1-citizens/citizens.md
docs/design/1-citizens/citizens.md
docs/design/5-storage/storage.md
docs/design/5-storage/storage.md
docs/design/2-interfaces/boundaries.md
docs/design/1-citizens/project-goal-intent.md
docs/design/1-citizens/workitem.md
docs/design/2-interfaces/interfaces.md
docs/design/2-interfaces/interfaces.md
```

`context-interface.md` 从 draft 升为 current/接替旧 Context Canon；历史 research/brief/ADR 不重写。
同步更新 design index，并验证 ADR/文档。

### 5.3 Release gate

```bash
python3 project/documents/ops/gen-design-index.py docs/design
python3 project/documents/ops/gen-adr-index.py docs/adr
python3 project/documents/ops/validate-adr.py
python3 tools/check_comment_hygiene.py
python3 domain/ops/validate_domains.py
python3 domain/ops/gen-domain-capabilities.py --check
bash brain-mcp/run-selftests.sh
```

另跑仓库已有的全量 Storage、Runner、Cockpit tests/build、secret/path leak scan、empty-root restore drill、
production smoke。最终 inventory 必须证明：无旧 Context compatibility path、无 dual authority、Tool/Resource
surface 符合目标。

## 六、提交与最终回报

- 代码按 P13 safety tooling、P13 cleanup、P14 migration/delete、P15 recovery/Canon 分为可解释、可 revert
  的正常提交；不要把代码与 handoff report 混在同一提交。
- 每阶段先 `git fetch origin master`，再 `git rebase origin/master`；不得 force-push。
- 作者固定为 `Kexing Shi <kexingshi@microsoft.com>`，禁止任何 Co-Authored-By 尾注。
- 最终单独写 `00N-core-report.md`，`status: done`，列实际 commit、命令/退出码、测试矩阵、production
  smoke、恢复 receipt 摘要和六符号零扫描结论；然后推送远端 `master`。

## 怎么算成功

- P13 有可审计人工 receipt，旧 WorkItem/runtime 完整 fresh cut，新中央 WorkItem 主链绿；
- P14 六个旧符号在运行面为零，Memory/Desk/owner Resources 能力无净减少；
- P15 empty-root restore、ContextPack deterministic hash、全量测试、production smoke 全绿；
- 所有代码与最终 core report 已推送 `origin/master`，工作树干净且无秘密/生产数据入 Git。

## 怎么算失败

任一情况立即停止并写 `status: needs-dev` 的新 core report：

- writer 无法完全冻结或 hash 漂移；
- manifest 有 unresolved/unknown 对象，或中央 DB 出现在删除目标；
- backup/restore/dry-run/strict Doctor 任一不绿；
- 没有与 manifest digest 精确绑定的人工确认；
- destructive cleanup 部分失败；
- P14 删除造成 owner Resource/Memory/Desk/WorkItem 能力回归；
- empty-root restore 或 production smoke 不绿。

失败报告只附失败命令、退出码、前后约 20 行和必要状态摘要；不得贴整份日志或敏感值。
