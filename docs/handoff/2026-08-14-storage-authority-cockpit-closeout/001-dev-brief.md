---
ticket: 2026-08-14-storage-authority-cockpit-closeout
seq: 001
side: dev
---

# Storage Authority / Cockpit 收口 — 001 · dev → 执行 Agent

> ⚠️ **本文件推上去之后不再修改。** 更正或补充必须写下一条消息。
>
> 这是给下一位开发 Agent 的执行交接，不是生产删除确认，也不是 Context P13/P14 人工门的替代品。
> 工作必须继续在独立 worktree `oc-wt-storage-classification` 完成；主工作树当前有大量未提交在途改动，
> 禁止清理、覆盖、顺手提交或用它代替功能 worktree。

## 一、任务目标

继续并完成 Storage/Authority 重构的剩余工作，最终把经过完整验证的实现合入并推送远端 `master`：

1. 收稳 Storage Catalog v2 与 Memory / Desk / Notebook 一等 Authority；
2. 完成 Cockpit 的 Memory、Desk、Notebook、refs 与 Storage Health 投影和按需操作面；
3. 彻底退役活跃的 Notebook Manager Project 语义，保留历史 tombstone；
4. 继续缩小旧 Context 聚合面，但严格尊重生产 P13 → P14 人工门，不提前删除 Context 一级公民；
5. 全量回归、更新 Canon/设计状态、形成可审计提交；
6. 最终通过 WSL Ubuntu 将代码推送 `origin/master`。

当前实现约完成 80%–85%。核心 Storage/Authority 已落地，剩余风险主要集中在：

- 当前 Storage Health 在 snapshot 请求路径同步运行重型 Doctor；
- 当前 Desk snapshot 探头可能递归 hash/读取整棵 Desk；
- Desk / Memory 按需 Panel 路由和 UI 未完成；
- Web 构建环境未满足；
- linked worktree 的 WSL Git 元数据与测试子进程存在环境污染；
- 最终文档、回归、提交/合入尚未完成。

## 二、必须先读的权威材料

按以下顺序读，不要从旧 ADR 堆反推现状：

```text
CLAUDE.md
team/core/skills/oc-cross-machine.md
docs/design/README.md
docs/design/storage-authority-refactor.md
docs/design/5-storage/storage.md
docs/design/5-storage/storage.md
docs/design/1-citizens/citizens.md
docs/design/2-interfaces/context.md
docs/design/2-interfaces/context.md
docs/handoff/2026-08-14-context-refactor-closeout/001-dev-brief.md
```

核心原则：

- OC 是上下文编译器；人面 exception-first，agent 面意图保真；
- glue-only：优先复用已有 Authority/Port/Resource/Doctor，不复制第二份业务实现；
- Context 是横切协议/编译器，不是正文或业务 authority；
- Storage Catalog 只负责地址、custody 和恢复契约，不做代理式正常读面；
- Snapshot 恒 metadata-only，正文只能按需读取；
- 外部/federated Authority 必须 fail closed，但不能拖垮其他源；
- `null` = 源不可达，`[]` = Authority 确认是空，两者禁止混淆。

## 三、仓库、worktree 与 Git 基线

### 3.1 路径

```text
Windows 主工作树:
  C:\Users\kexingshi\kexing_work\one-creator
WSL:
  /mnt/c/Users/kexingshi/kexing_work/one-creator

Windows 功能 worktree（唯一实现工作面）:
  C:\Users\kexingshi\kexing_work\oc-wt-storage-classification
WSL:
  /mnt/c/Users/kexingshi/kexing_work/oc-wt-storage-classification

功能 worktree Git metadata:
  /mnt/c/Users/kexingshi/kexing_work/one-creator/.git/worktrees/oc-wt-storage-classification
```

### 3.2 当前提交

写本交接时的基线：

```text
origin/master = 97f771cf
  handoff(2026-08-14-context-refactor-closeout): 001 dev 交接 P13-P15 收口

feat/storage-classification HEAD = 7c98b4db
  refactor(storage): establish first-class authorities and catalog v2

其父提交：
  ef3d77c8 refactor(storage): separate catalog classification axes
  97f771cf origin/master
```

本 handoff 推送后，`origin/master` 会比上述 `97f771cf` 多一个只包含本文件的 handoff commit；
下一位 Agent 必须先 `git fetch origin master` 再决定 rebase 时机。

### 3.3 Git 硬规则

用户已经明确纠正过：**本仓所有 Git 操作只允许走 WSL Ubuntu，不得使用原生 PowerShell Git。**

作者固定：

```text
Kexing Shi <kexingshi@microsoft.com>
```

禁止任何 AI/Claude/Copilot `Co-Authored-By` 或署名尾注，禁止 force-push。

功能 worktree 的 `.git` 文件写的是 Windows `C:/...` 路径，WSL Git 不能直接解析。仓库级 Git 命令使用
**逐命令显式参数**，不要把变量 `export` 给整个 shell：

```bash
WT=/mnt/c/Users/kexingshi/kexing_work/oc-wt-storage-classification
WTGIT=/mnt/c/Users/kexingshi/kexing_work/one-creator/.git/worktrees/oc-wt-storage-classification

env -u GIT_DIR -u GIT_WORK_TREE -u GIT_COMMON_DIR \
  git --git-dir="$WTGIT" --work-tree="$WT" status --short --branch
```

**严禁：**

```bash
export GIT_DIR=...
export GIT_WORK_TREE=...
bash brain-mcp/run-selftests.sh
```

这样会让测试创建的临时 Git 仓库继承主 worktree 元数据，导致 `git init` 后已经莫名有 `origin`、
`slug_from_path` 读错仓库等假失败。最近一次完整 Brain 回归只剩两个失败，正是这个污染造成：

```text
selftest_projects.py
  slug_from_path 未注册 → basename 兜底

selftest_reachability.py
  git remote add origin ... → error: remote origin already exists
```

修复目标不是跳过测试，而是让 linked worktree 下 Git-dependent tests 在**不泄漏进子进程**的前提下
拿到正确仓库。可选做法：

1. 增加一个只供测试/脚本调用的仓库 Git helper，显式解析 linked-worktree metadata；或
2. 在本机把功能 worktree `.git` 指针改为 WSL 可解析的绝对 `/mnt/c/...` 路径（这是本地 metadata，
   不提交），然后所有测试都保持 `GIT_*` 未设置；
3. 无论采用哪种方式，都必须证明临时仓库测试仍使用自己的 `.git`。

不要用“给全进程 export GIT_DIR”作为修复。

### 3.4 主工作树危险状态

写本交接时，主工作树 `one-creator` 的 `master` 虽然仍指向 `97f771cf`，但存在大量未提交修改，
包含 Storage/Authority、P13 tooling、Context、Cockpit 等文件，且已推送的
`docs/handoff/2026-08-14-context-refactor-closeout/001-dev-brief.md` 也显示被修改。

这些不是本交接要整理的内容。必须遵守：

- 不运行 `git reset --hard`、`git clean`、`git checkout -- .`；
- 不 stash/覆盖/提交主工作树中已有的在途文件；
- 不修改已推送的 `001-dev-brief.md`；
- 本 handoff 提交只允许包含本文件；
- 实现只在 `oc-wt-storage-classification` worktree 继续。

## 四、已经完成并已在功能分支提交的内容

提交 `7c98b4db` 已包含以下核心实现：

### 4.1 First-class Authorities

新增一等 Authority：

```text
memory/
desk/
notebook/
```

- 各自具有 API / manager / model / ports / resources / service / adapter / domain manifest；
- Memory 声明 `memory://project/{project}` 与 `memory://global/{name}`；
- Desk 声明 `desk://{principal}/{path}`；
- Notebook 声明 `notebook://{path}`；
- 全局模板发现与 provider 自有模板已分开：`context.api.templates()` 对全局聚合，
  `owned_templates(domain)` 只返回该 Authority 自有模板；
- Context provider 不再冒充 Memory/Desk provider；
- 缺失、未注册、未授权、未实现的 Resource read 均保持 fail closed。

### 4.2 Notebook federation

- `brain-mcp/_repo.py` 使用别名包 `oc_notebook_domain` 加载顶层 Notebook，避开 Brain 内部平铺模块
  `app/adapters/notebook.py` 的名称冲突；
- Brain Notebook façade 改为懒加载一等 Authority；
- `OC_NOTEBOOK_DIR` 或容器 `/notebook` 是唯一 Vault 配置；
- 仓库源码目录 `notebook/` 绝不能被当作 Vault fallback；
- unconfigured Vault 的 aggregate list 返回空资源，read 统一映射 `ResourceNotFound`，不会拖垮其他源；
- Notebook selftest 已通过 16/16。

### 4.3 Context ownership separation

`context/manager.py` 当前只拥有四个兼容模板：

```text
repo://{project}/{path}
work://{project}/{path}
runlog://{project}/{entry}
artifact://{workitem}/{artifact}
```

Memory、Desk、Notebook 的声明和 provider ownership 已迁到各自 Authority。`context/api.py` 增加泛型
RFC6570 level-1 placeholder 解析，Carrier validation 可识别全局 Authority 模板，但 scheme-registration
只约束 Context 自有 reader schemes。

**注意：**这不等于 P14 已完成。顶层 Context、`context_read`、`context://index` 仍在；生产 P13 未确认前
不得删除。

### 4.4 Storage Catalog v2

`storage/core/layout.yaml` 已升级为 `layout_version: 2`，29 个 store ID 和地址不变，legacy `medium`
拆为正交轴：

```text
backend.kind        sqlite | filesystem
backend.format      relational | json-document | markdown-tree | arbitrary-files | provider-native
backend.versioning  none | git | provider
custody.role        authority | recovery | derived | cache
custody.durability  authoritative | recoverable | rebuildable | ephemeral
custody.normal_read true | false
custody.secret_policy ...
recovery.strategy   git-push | sqlite-export | snapshot | provider-policy | none
```

已更新 model/api/classification/validation/inventory/schema/negative fixtures。Storage activation 支持显式
v1→v2 classification-only upgrade，保留全部 scope evidence，拒绝运行时静默接受 v1。

完整 Storage hard gate 曾输出：

```text
== Storage custody selftests: all green ==
```

覆盖 layout、activation upgrade、Backlog/Core seam、Git backup、snapshot、classification、Desk、Doctor、
迁移、Object DB backup、suggestion writers。

## 五、功能 worktree 当前未提交改动

功能分支 `feat/storage-classification` 在 `7c98b4db` 之上还有 24 个修改文件和 2 个新文件，约：

```text
314 insertions, 112 deletions
```

### 5.1 Notebook Manager Project 归档

已改但未提交：

```text
project/core/notebook-manager.yaml
project/.gen/projects.v1.json
team/core/roster.yaml
team/core/catalog.yaml
team/core/roles/notebook-gardener.md
docs/notebook-manager.md
```

结果：

- Project status 改为 archived historical tombstone；
- Notebook gardener/synthesizer/editor 从 `project: notebook-manager` 改为 `project: "*"`；
- 文档标记 historical，并指向一等 Notebook Authority；
- Cockpit fixture 和文案中的活跃 `notebook-manager` 已开始清理。

### 5.2 Doctor 可复用报告

`storage/storage-ops/doctor.py` 已抽出：

```python
build_report(
    storage_root=None,
    snapshot_root=None,
    max_backup_age_hours=48.0,
    require_activation=False,
    require_backups=False,
)
```

CLI `main()` 只负责参数解析和渲染。抽取时的缩进 bug 已修复；Doctor selftest 5/5，随后完整 Storage
hard gate 仍全绿。

### 5.3 Brain/Cockpit metadata 投影

新增：

```text
brain-mcp/app/adapters/desk.py
brain-mcp/app/adapters/storage_health.py
```

修改：

```text
brain-mcp/app/adapters/memory.py
brain-mcp/kernel/boundary/egress.py
brain-mcp/app/snapshot.py
cockpit/contract/snapshot.ts
cockpit/contract/cockpit.ts
cockpit/contract/scoping.ts
cockpit/panel/src/project.ts
cockpit/panel/src/smoke.ts
```

当前 shape：

- Memory：global + projects + current；只含 `name/slug/scope/bytes/remote/ref`；
- Desk：root ref + 根目录浅层 entries；只含逻辑 ref、名称、kind、size、mtime、mime；
- Storage Health：每项 `ok`、有限数字/布尔指标、summary；明确不出 physical path、principal 名、
  Git HEAD/branch、table names、错误正文；
- Cockpit read model 新增顶层 `memory`、`desk`、`storage`；
- 项目卡 memory refs 改从 `learning.memory.projects` 派生；
- `SNAPSHOT_SCOPE` 已补：Memory/Desk = per-user，Storage Health = metadata。

已通过：

```text
snapshot selftest: 39 过 · 0 败
projection smoke: 202 过 · 0 败
Disclosure Resources: 25/25
Mounts: 46/46
Architecture selftest: 10/10
orphan fields selftest: 5/5（在正确 Git 环境下）
```

### 5.4 Compose 与 Notebook 文案

`docker-compose.yml` 当前未提交修改：

- Brain 容器分别挂载 `./notebook:/one-creator/notebook:ro` 作为 Authority 代码；
- Vault 改为 `${OC_NOTEBOOK_DIR:-../oc-notebook-vault}:/notebook`；
- SilverBullet 使用同一个仓外 Vault 挂 `/space`；
- Brain 设置 `OC_NOTEBOOK_DIR=/notebook`；
- 不再把仓库 `./notebook` Authority 源码当知识正文。

Cockpit 文案已从“物理在 `./notebook` / 交给 notebook-manager”改为“配置的 Vault / Notebook
Authority”。

## 六、当前实现中必须先修的 P0 问题

不要直接把当前未提交投影当作完成品提交。先处理下面两条。

### 6.1 Storage Health 不得在每次 snapshot 请求中运行重型 Doctor

当前调用链：

```text
snapshot._build()
  -> adapters.storage_health.read()
  -> 动态加载 storage/storage-ops/doctor.py
  -> build_report()
  -> Git subprocess + SQLite integrity + Desk/provider/snapshot 检查
```

这违反 snapshot 自己已有的硬纪律：页面请求路径不得运行 Doctor/外部重探针，不能把刷新页面变成重型
运维动作或可用性乘法。此前发生过 snapshot → doctor → snapshot 的 fork bomb，代码里已有专门断言。

目标方案：

- 将 canonical Storage health 的**采集**留给 cron/ops/显式管理员刷新；
- 产出一个 content-free、带 `generated_at`/freshness 的健康 receipt；
- snapshot adapter 只读取最近 receipt，绝不在请求中执行 Git/SQLite/递归扫描；
- receipt 必须经 egress 构造式白名单，不出路径、principal、正文、Git identity、table names；
- receipt 缺失/过期要清楚表示 unavailable/stale，不能拿空绿冒充；
- 增加行为测试：snapshot build 时 monkeypatch `doctor.build_report`/`subprocess.run`/SQLite probe，断言调用次数 0。

如果仓库已有适合的 `storage/health.py` 或管理 receipt store，复用；没有则只做薄 glue，不复制 Doctor
检查逻辑。可将 `build_report` core 移到 importable package 模块，但这只解决 import，不解决请求路径重探针。

### 6.2 Desk snapshot 不得递归 hash/读取整棵树

当前 `adapters/desk.py` 调：

```text
handle.stat("")
handle.list("")
```

但 `storage.desk.Desk.stat/list` 的 `_entry_locked()` 为目录计算 recursive hash；根目录和每个子目录可能读取
整棵 Desk 文件内容。即使最终输出 metadata，也已经在 snapshot 请求中做了全量正文 I/O，规模越大越危险。

目标方案：

- 提供 O(根目录 entry 数) 的 lightweight metadata list，不能为目录递归 hash；
- 或读取由 Desk mutation/ops 维护的 metadata index/receipt；
- snapshot 只给收件/最近文件/根目录的有界元数据；
- `limit` 必须在昂贵操作之前生效，不是先扫完整棵树再切片；
- 增加行为测试：Desk snapshot adapter 不调用 `read()`，不进入 recursive hashing，正文文件不被打开；
- 仍由 `storage_port.desk(principal)` 绑定 authenticated principal，禁止请求提供 owner。

## 七、后续实施顺序

### Step 1：先稳定当前 worktree 与 Git 测试环境

1. 只在功能 worktree 工作；
2. 解决 linked-worktree WSL Git，不让 `GIT_*` 泄漏到测试子进程；
3. 复跑此前两个 Git 假失败，证明临时 repo 独立；
4. 检查所有新文件均 tracked，无 `__pycache__`、`node_modules`、dist/cache 被 staged；
5. 不要清理主工作树。

### Step 2：改正 Storage Health / Desk snapshot 架构

按第六节完成两个 P0，更新 egress、snapshot 自测和 Cockpit contract。Storage Health 原始 Doctor 报告可以继续
包含运维私域细节，但进入 snapshot 的 receipt 必须是 safe summary。

Storage Health 管理面至少展示：

```text
Object DB/runtime DB health
activation
Git backup freshness
Desk snapshot
provider snapshot
recovery/restore drill receipt
rebuildable derived index
Notebook federation health（若当前有可靠信号；没有就 explicit unavailable，不猜）
```

### Step 3：完成 Memory / Desk 按需 Panel 路由

Notebook 已有：

```text
GET /api/notebook/read
POST /api/notebook/capture
```

需要新增薄路由，业务逻辑继续放 Brain/Authority：

```text
Memory:
  global/project metadata 已在 snapshot
  正文按需 read（不要把正文塞回 snapshot）

Desk:
  list/stat/read
  write/mkdir/move/trash/restore
```

要求：

- Panel 只做输入验证、认证 principal 透传和 HTTP shape；
- 复用 Brain 的 `recall_memory` / Memory Resource 和 `desk_*` tools；
- 检查 `brain-mcp/server.py` 的 Panel surface：旧注释称 Panel 只拿 `recall_notebook`，新增 route 前必须把工具
  capability/surface 显式接上并更新 persona/contract 测试；
- Desk owner 只来自 authenticated principal，body 中出现 `owner/principal` 必须拒绝；
- path traversal、绝对路径、反斜杠、NUL、超大 body、错误 etag 均有反例；
- 读正文设置 byte budget/truncated；二进制使用既有 base64 shape；
- mutation 保留 content-free audit；audit 失败要披露 mutation 已提交，不能谎称回滚；
- 不新增第二套 Desk/Memory 实现。

### Step 4：完成 Cockpit 管理/UI 面

目前只有 contract/projector，尚未真正渲染顶层 Memory/Desk/Storage Health。完成：

- 文件入口：Desk 收件、最近文件、目录、上传/移动/回收站/归入 Project；
- 知识/系统沉淀：Global Memory 授权索引 + 按需正文；
- 项目详情：Project Memory refs；
- Storage Health：管理员/运维页面，不把 SQLite/git/filesystem 介质概念塞进普通内容导航；
- Notebook：继续 metadata index + on-demand body，外部编辑器仍是编辑主面；
- unavailable/empty/stale 三态明确；
- 不用 fixture 假数据掩盖源缺失。

检查并清理遗留字符串：

```text
notebook-manager
Notebook Manager
./notebook
物理住 one-creator/notebook
```

允许历史文档/tombstone 解释性出现，运行 UI、活跃 fixture、Team 角色描述不得把它当活 Project。

`cockpit/web/src/fixture.team.ts` 看起来像生成/快照产物。先查生成器；有生成器就重生，不要永久手改第二份真相。

### Step 5：完成 Notebook Manager 退役验证

- archived project 可以保留历史声明，但不能进入 active closed set、导航、area/goal 活跃项目映射或 Board；
- Notebook 角色 scope 为 Authority/global；
- 新 Notebook WorkItem 不路由到 `notebook-manager` project；
- 相关文档明确 live contract 在 `notebook/`；
- 重新生成 project view 与 domain capability catalog；
- 检查 Cockpit fixture/Team portal 是否由生成器同步。

### Step 6：Context 只做允许范围内的消费者迁移

可以继续做：

- owner Resource provider 直接暴露 Memory/Desk/Notebook/Project/Goal；
- global discovery 使用 Capability Catalog + MCP Resources；
- 清理消费者对 Context mother route 的依赖；
- Context compatibility provider 不重复 Authority template ownership。

**当前不允许做：**

- 删除顶层 `context/` 一级公民；
- 删除 `ContextManager` / `context_read` / `context://index`；
- 宣称 P14 完成。

原因：`docs/handoff/2026-08-14-context-refactor-closeout/001-dev-brief.md` 要求先完成生产 P13 fresh cut、
backup/restore/dry-run receipts 和绑定 manifest digest 的人工确认。001 本身不是确认。没有后续 core report + 人工
receipt 就必须停在 ownership separation/consumer migration。

最终 P14 搜索目标只有在门通过后才能归零：

```text
ContextManager
context_read
context://index
context.root_ref
carrier-catalog
board_ref_for_context
```

### Step 7：更新设计与交接事实

实现终态后更新至少：

```text
docs/design/storage-authority-refactor.md
docs/design/5-storage/storage.md
docs/design/5-storage/storage.md
docs/design/1-citizens/citizens.md
docs/design/2-interfaces/context.md（只写已落地事实，不提前宣称 P14）
docs/notebook-manager.md
storage/README.md
notebook/README.md
```

刷新 `last_reconciled`、代码锚点和 design index。历史 ADR/research/handoff 不重写；本 `001` 推送后不可修改，
补充写 `002-dev-brief.md` 或最终 report。

## 八、验证矩阵

### 8.1 Python/Storage

在 WSL Ubuntu、`GIT_*` 未导出的环境运行：

```bash
cd /mnt/c/Users/kexingshi/kexing_work/oc-wt-storage-classification

python3 -m py_compile \
  storage/storage-ops/doctor.py \
  brain-mcp/app/adapters/memory.py \
  brain-mcp/app/adapters/desk.py \
  brain-mcp/app/adapters/storage_health.py \
  brain-mcp/kernel/boundary/egress.py \
  brain-mcp/app/snapshot.py

bash storage/storage-ops/run-selftests.sh
python3 domain/ops/validate_domains.py
python3 domain/ops/gen-domain-capabilities.py
python3 domain/ops/gen-domain-capabilities.py --check
python3 context/ops/validate_carriers.py --carriers --scheme-registration
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_notebook.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_context_resources.py
PYTHONPATH=brain-mcp python3 brain-mcp/tests/selftest_ref_schemes.py
python3 brain-mcp/app/snapshot.py --selftest
bash brain-mcp/run-selftests.sh
```

不能只接受“除两项外全绿”；最终 Brain suite 必须全绿或对真正外部依赖有仓库已有的显式 SKIP。

### 8.2 Cockpit Panel

Windows 当前 Node 是 `20.18.3`。Panel 已成功：

```text
npm run build
projection smoke: 202 过 · 0 败
```

复跑：

```powershell
Set-Location C:\Users\kexingshi\kexing_work\oc-wt-storage-classification\cockpit\panel
npm ci
npm run build
npm run smoke -- C:\Users\kexingshi\kexing_work\one-creator\brain-mcp\app\fixtures\populated.json
```

注意：fixture 来自主工作树旧样本，只能证明兼容投影；应补新 Memory/Desk/Storage Health shape 的定向 smoke。

### 8.3 Cockpit Web

最近一次 Web `npm ci` 未完成：

```text
Node v20.18.3，Vite/oxlint 要求 ^20.19.0 或 >=22.12.0
内部 packagefeedproxy 获取 nanoid-3.3.18.tgz 返回 404
tsc 因依赖未安装而找不到
```

要求：

- 使用 Node 22.12+ 或至少 20.19+；
- 使用批准可访问的 npm registry/cache；
- 不为绕过 feed 临时手改/提交 lockfile，除非依赖更新本身是有意变更；
- 最终运行：

```text
npm ci
npm run build
npm run lint
```

如 UI/route 有 e2e，至少运行 contract/layout 对应 suite；浏览器可用时验证 Memory/Desk/Storage Health 三态和
按需正文不进 snapshot。

### 8.4 文档与卫生

Windows 运行文档 validator 前设置 UTF-8，或直接在 WSL 跑：

```bash
python3 project/documents/ops/gen-design-index.py docs/design
python3 project/documents/ops/gen-adr-index.py docs/adr
python3 project/documents/ops/validate-adr.py
python3 tools/check_comment_hygiene.py
```

检查：

```bash
git diff --check
find . -type d -name __pycache__ -o -name node_modules
```

不要 stage `node_modules`、`dist`、`.tsbuildinfo`、`__pycache__`、生产 Storage/Vault/receipt/backup。

## 九、提交与合入顺序

建议拆为可解释提交：

1. `fix(storage): decouple health receipts from snapshot probes`
2. `feat(cockpit): project memory desk and storage health`
3. `refactor(notebook): retire notebook manager project`
4. `docs(storage): reconcile authority and cockpit design`

实际拆分可调整，但不要把代码、生成物、文档和 handoff report 全塞进一个不可审查提交。

每次提交前：

```bash
# 用逐命令 --git-dir/--work-tree，禁止全局 export
# 检查 staged 中只有本提交应有文件
git diff --cached --name-status
git diff --cached --check
```

完成并全绿后：

1. 在功能 worktree 提交全部实现；
2. `git fetch origin master`；
3. `git rebase origin/master`，解决冲突后重跑关键 gate；
4. 将功能分支 fast-forward/merge 到本机 `master` 时，不得覆盖主工作树现有未提交内容；若主工作树不干净，
   新建一个干净 integration worktree 完成合入；
5. 最终 `git push origin master`，禁止 force；
6. 写新的不可变 handoff/report，列最终 commit 与验证矩阵；
7. 确认远端 `master` 包含最终提交。

主工作树当前不干净，因此推荐从共享 Git dir 新建临时干净 integration worktree，而不是在现有
`one-creator` 目录中 checkout/reset：

```bash
# 示例名自行选；执行前先确认路径不存在
git -C /mnt/c/Users/kexingshi/kexing_work/one-creator \
  worktree add /mnt/c/Users/kexingshi/kexing_work/oc-wt-storage-integration master
```

若 master 已被现有主工作树占用，可在 integration worktree 使用临时 integration branch，验证后再以安全方式
fast-forward master；绝不通过清理主工作树来“腾位置”。

## 十、完成判据

只有全部满足才能宣告完成：

- Storage Catalog v2 与 activation upgrade 全量自测绿；
- Memory/Desk/Notebook Authority manifests、Resources、fail-closed tests 绿；
- snapshot 请求不运行 Storage Doctor/重型 Git/SQLite/递归 Desk hash；
- Memory/Desk/Notebook 正文不在 snapshot，按需路由有认证、预算和反例；
- Storage Health 是脱敏、可判 stale 的管理员投影；
- Notebook Manager 不再是 active Project/Board/route target；
- Cockpit Panel/Web build、smoke、必要 e2e 绿；
- Brain 全套不靠泄漏 `GIT_DIR` 的假环境全绿；
- Domain/Context/Storage/doc validators 绿；
- 未提前执行或宣称 Context P14；
- 无秘密、生产数据、Vault、backup、receipt、cache 进入 Git；
- 最终代码提交已推送 `origin/master`；
- Git 作者为 `Kexing Shi <kexingshi@microsoft.com>`，无 AI 署名。

## 十一、遇到以下情况立即停并回报

写下一条新 handoff/report，不要修改本文件：

- 需要清理/覆盖主工作树已有未提交内容；
- production P13 状态或人工 confirmation receipt 不明确，却准备删除 Context；
- snapshot 只能靠同步重型 Doctor 才能展示 Storage Health；
- Desk lightweight metadata 无法避免正文/递归 I/O；
- npm 依赖只能通过提交来源不明的 lockfile 变更安装；
- 任一 secret、`.env`、生产绝对路径、DB/Vault 正文已经 staged；
- rebase/merge 需要 force-push；
- backup/restore/strict Doctor 或 Authority fail-closed gate 变红。

回报只贴失败命令、退出码、前后约 20 行和必要状态摘要；token、cookie、密码、authkey、`.env`、
数据库/Vault 正文必须打码。
