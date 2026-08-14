---
ticket: 2026-08-14-storage-authority-cockpit-closeout
seq: 002
side: dev
status: done
---

# Storage Authority / Cockpit 收口 — 002 · dev 完成报告

> 本文件推送后不再修改；后续更正另写新序号。本文只报告 `001-dev-brief.md`
> 的 Storage/Authority/Cockpit 收口，不把尚需 P13 人工确认的 Context P14 算成完成。

## 结果

已完成。Storage Catalog v2、Memory/Desk/Notebook 一等 Authority、owner MCP Resources、
安全 Storage Health receipt、Cockpit on-demand 路由与顶层 UI、Notebook Manager Project 退役，
均已落地并通过仓库、Node、浏览器验证。

Context 仍保留一级公民、`ContextManager`、`context_read` 与四个 compatibility scheme
（`artifact/repo/runlog/work`）。Memory/Desk/Notebook 的公开 Resource ownership 已迁回各自
Authority；这里没有提前宣称 Context P14。

## 实现提交

```text
bcd66b5d feat(authorities): land storage catalog v2 and data domains
19cad30c feat(cockpit): expose owner authority surfaces
37bd93f2 refactor(notebook): retire manager project semantics
```

基线：`1e84220c handoff(2026-08-14-storage-authority-cockpit-closeout): 001 dev 交接收口工作`。

## 已落地事实

1. Storage Catalog v2 对每个 address 显式声明 backend、format、versioning、custody 与 recovery；
   v1 activation 只能经显式、可自测的 v1→v2 classification upgrade 升级，不把分类升级伪装成
   payload 迁移。
2. Memory、Desk、Notebook 已有顶层 domain/model/manager/port/adapter/Resource contract；Notebook
   Vault 只接受 `OC_NOTEBOOK_DIR`，仓内 `notebook/` 只装源码，不作正文 fallback。
3. Context provider 精确保留四个 compatibility templates，`resources/list` 为空；全局发现聚合
   Authority manifests，Memory/Desk/Notebook 正文由 owner Resource provider 按需读取。
4. Storage Doctor 可复用但不穿过 Brain；异步 `storage-health.json` receipt 只含安全状态，不泄漏
   物理路径、principal、表名、git 细节或原始异常正文。Snapshot 只读 receipt 和轻量 metadata。
5. Panel 新增 Memory read 与 Desk list/stat/read/write/mkdir/move/trash/restore 薄路由；owner 只来自
   authenticated principal，路径、body、byte budget、etag、base64 与 snapshot invalidation 均有
   fail-closed 边界。Desk audit 保持 content-free，并能诚实披露 mutation 已提交但 audit 失败。
6. Web 顶层显示 Memory、Desk 与 Storage Health；正文不进入 snapshot，unavailable/empty/stale
   分态显示。Notebook 继续 metadata-first、body-on-demand。
7. `project://notebook-manager` 只保留 archived tombstone，不再进入 active closed set、Board、导航、
   Area/Goal 映射或新 WorkItem 路由。三个 Notebook Role 为 `project: "*"` 的 Authority/global 能力。
8. Compose 明确分开 Notebook 源码挂载与外部 Vault；SilverBullet 只编辑外部 Vault。

## 验证回执

全部命令在 Linux worktree、未导出 `GIT_*` 的环境运行。

```text
bash storage/storage-ops/run-selftests.sh
  Storage custody selftests: all green

bash brain-mcp/run-selftests.sh
  brain-mcp selftests: all green
  Workflow Storage E2E: SKIP（仓库已有显式条件：backlog binary unavailable）

python3 domain/ops/validate_domains.py
python3 domain/ops/gen-domain-capabilities.py --check
python3 context/ops/validate_carriers.py --carriers --scheme-registration
python3 brain-mcp/app/snapshot.py --selftest
  全部 exit=0；snapshot 35/35，Notebook 16/16，ref scheme 23/23

Project gates
  validate_projects: 6 个声明通过（2 个既有非阻塞警告）
  schema coverage: 41/41
  lifecycle: 11/11

Team materialize gates
  roster/manifest/emit/projector/gen-profiles/plugins/bundle 全部通过
  ruler conformance: CLAUDE.md/.mcp.json/.claude/skills 均到达

cd cockpit/panel && npm ci && npm run smoke -- ../../brain-mcp/app/fixtures/populated.json
  consult 19/19；projection smoke 211/211

cd cockpit/web && npm ci && npm run lint && npm run build
  lint 零告警；Vite production build 成功

cd cockpit/web && npm run e2e:layout
  Chromium 56/56 passed

docker compose config --quiet
  exit=0（仅报告部署环境未注入的可选 secret 变量警告）

python3 project/documents/ops/gen-design-index.py docs/design
python3 project/documents/ops/gen-adr-index.py docs/adr
python3 project/documents/ops/validate-adr.py
python3 tools/check_comment_hygiene.py
  115 份 ADR 通过；33 条仓内既有非阻塞建议；comment hygiene clean

git diff --check
  clean
```

`node_modules`、`dist`、`.tsbuildinfo`、`test-results`、`__pycache__`、生产 Vault/Storage/receipt/backup
均未 stage。

## 设计上浮

已回写并重生 design index：

- `docs/design/storage-authority-refactor.md`
- `docs/design/storage-plane.md`
- `docs/design/runtime-storage-plane.md`
- `docs/design/domain-resource-protocol.md`
- `docs/design/context-interface.md`
- `docs/notebook-manager.md`
- `storage/README.md`
- `notebook/README.md`

## 阻塞 / 后续

本 ticket 无阻塞。Context P13-P15 是相邻的独立交接：必须先产出 production fresh-cut manifest、
backup/restore/dry-run receipts，并取得绑定该 manifest digest 的人工确认；`001-dev-brief.md` 或泛化的
“继续执行”都不是该确认。未取得确认前不得执行 P14 destructive cleanup。
