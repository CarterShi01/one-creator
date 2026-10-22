---
doc: plan
title: "空间目录收敛、Team Role 树与部署实施计划"
status: complete
owner: architect
created: "2026-10-21"
summary: "按基线、合同、共享目录、Team、Notebook/Architecture、后端瘦身、全量测试和生产发布八个阶段完成空间重构。"
design_ref: space-directory-convergence-detailed-design.md
related:
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - project-tree-core-model-implementation-plan.md
  - cockpit-next-frontend-implementation-standard.md
  - ../runbooks/cockpit-next-system-e2e-review.md
---

# 空间目录收敛、Team Role 树与部署实施计划

## 0. 完成与非完成

“页面长得像目录”不是完成。完成要求领域事实、API、交互、存储与线上运行同时收敛，并且原 Memory、Knowledge
Promotion、Task Context、Team capability、Notebook 功能逐项回归。为兼容而长期保留两套读取投影也不是完成。

本计划不把物理存储统一当作目标；Project Context、Work provider、Team declarations、Notebook Vault 各自保留合适的
authority，通过稳定 contract 组合。

## 1. Wave 与 Gate

| Wave | 交付 | 退出 Gate |
|---|---|---|
| W0 | ADR、详细设计、基线、影响清单 | 最新 master；工作树清洁；相关测试基线与部署入口有记录 |
| W1 | Project/Role tree contracts 与纯 selector | contract/route/selector 单测；无浏览器 join 或权限推断 |
| W2 | 共享目录 UI 与 Project/Work 同树 | Project/Resource CRUD、Work 项目切换、URL 恢复、移动端/a11y 通过 |
| W3 | Team Role 目录与单一 snapshot | 47+ Role 嵌套、Skill/Tool 成员、搜索、详情、Draft 入口通过 |
| W4 | Notebook 单入口、Architecture 复用 | capture/read/search/assistant/Git 无损；Architecture 只读 |
| W5 | 后端/API/存储瘦身 | 重复 Team 投影和 Project 冗余字段按迁移 Gate 删除；恢复演练通过 |
| W6 | 全量测试与发布候选 | Python、TS、Panel、build、Storybook、UI、a11y、system E2E 全绿 |
| W7 | 生产部署与线上验收 | 备份、不可变 release、健康、认证浏览器读写读、日志、回滚锚完整 |

## 2. W0：基线

1. `git fetch origin master --prune`，仅在 clean worktree 上 `--ff-only`。
2. 记录 HEAD、Node/Python 版本、锁文件、部署脚本和当前公开 revision。
3. 运行 Project/Resource/Work/Team/Notebook/Authorization/HTTP/Application root checks。
4. 运行 Panel build/test 与 Cockpit lint、core contract、生产 build、关键 UI contract。
5. 记录当前导航项、Team API、Route、DTO、表和相关代码行数量。
6. 不输出生产正文、token、Cookie、`.env` 或 credential。

## 3. W1：合同和 read model

- 新增纯 `ProjectTree` selector：处理缺父、过滤父、稳定排序、搜索和 breadcrumb。
- 新增共享 Explorer contract/component API，不引入通用写 API。
- 新增 Team tree response，由 compiled Role Map 完整携带 child Role、Skill、Tool、source、uses 与执行元数据。
- 将 `ProfileDescriptor` 仅作为迁移输入；浏览器合同改为 Role snapshot。
- 统一新写入 Role ref；先建立旧 `team/...`、`team://role/...`、`role:...` 的规范化测试。
- route 增加明确的 `project`/`path`/`role_ref` 状态并验证 alias canonicalization。

## 4. W2：Project/Work 目录

- 抽取 `SpaceExplorer`、`ProjectTree`、`ObjectPath`、loading/error/empty 行为。
- Project index 变成可展开树；Project detail、Resource editor 使用同一树和路径栏。
- Resource root 隐藏协议目录，按需打开 collection；保持 write/upload/mkdir/move/trash/restore/search。
- Project home 将 Work、Intent、Promotion 作为摘要/动作，不维持五个同权 Tab。
- Work 左侧使用同一个 ProjectTree；移除项目范围下拉作为主导航，保留“全部项目”聚合入口。
- 使用 URL 和 workspace UI store 保持选择/展开；旧链接继续 canonicalize。
- 更新 fixtures、stories、smoke/layout/a11y 和 J02/J03/J08。

## 5. W3：Team Role 目录

- Panel 暴露 `/api/team/tree`；浏览器停止分别读取 portal resource 与 role-map 后再 join。
- Team 默认从 graph-first 改为 directory-first；图成为可选“关系”视图或 Architecture 能力。
- Role 页面显示 children、skills、tools、connections、instructions、source 与 execution。
- 为 assignable/structural role 明确显示语义；Work selector 只接受 assignable Role。
- 编辑按钮创建带 base digest 的 typed Draft；批准仍明确“不等于已应用”，沿用现有治理链。
- 压力测试 500+ Role、深层 nesting、同名 member、多 source、缺 portal metadata、Role Map unavailable。
- 更新 J07、Team UI contract、键盘树与移动 drill-in。

## 6. W4：Notebook / Architecture

- 将 Notebook 作为 Space 子入口；导航不再有独立双子项。
- 合并 source/agent 页面：目录和正文常驻，助手按当前 note 打开；旧 agent URL 规范化并恢复相同 note/session。
- capture、search、trash、Git sync 和错误状态不变。
- Architecture 使用只读 Project/Role tree contract；删除任何重复 Team join 和可写暗示。
- 更新 Notebook、Architecture、导航、handbook、public release 和移动回归。

## 7. W5：后端与存储瘦身

按风险拆成独立可回滚提交：

1. 删除 `Project.board`：先让 decoder 忽略 legacy，所有 Work consumer 使用派生 board；迁移/fixture/文档对账。
2. 审计 `components` 实际关闭实例；生产 6/6 Project 均为同一套全开启默认值，已删除字段、写口、MCP Tool、
   领域类型与旧样式，decoder 仅吞掉旧行字段并在下一次写入清除。
3. 明确 Project runtime DB 为 current truth，declaration YAML 降为 bootstrap/template。
4. Team roster/resources/role-map consumer 全部切到 tree 后删除旧 public API/DTO/projection。
5. 将同构 `oc_team_*` 数据在备份副本上迁到 `oc_team_record`，验证每 kind count、ordered payload digest、revision 与幂等；
   只有恢复演练通过才切生产。
6. `area/goal/focus` 物理 drop 作为最后维护迁移；没有备份、零 runtime read 证明和恢复演练时不执行。

## 8. W6：验证矩阵

### Python / storage

- Project domain/repository/tree-cutover/resources/knowledge promotion/work/task context。
- Team declaration/catalog/tree/draft/ops/acquisition/learning/migration。
- Authorization、HTTP、application root、routing surface、schema migration、backup/restore。
- 新旧 ref 正负例、archived、cross-project、traversal、CAS、幂等和故障恢复。

### TypeScript / UI

- frontend-core route/surface tests；Panel build/test。
- Web Next `lint`、`test`、`build`、`build:storybook`、`test:ui-contract`、`audit:a11y`、bundle report。
- Chromium + Firefox；1440×900 与 390×844；keyboard tree、focus restore、reduced motion、long labels。
- 不以 fixture-only UI green 代替 system E2E。

### 系统 E2E

- J02 Project hierarchy/home/resource/memory/promotion。
- J03 Work uses same Project selection、Task/DAG/Context。
- J07 Team Role tree/member detail/draft governance。
- J08 Resource CRUD/recovery。
- J06 Knowledge promotion + Notebook；J10 Architecture/role map health。
- 所有写入必须刷新后回读；隔离环境清理失败即失败。

## 9. W7：生产发布

1. 再次 fetch；处理其他机器提交；禁止覆盖 dirty worktree。
2. 记录上一 release symlink/revision、数据库与 content/Notebook/Team state 备份及恢复命令。
3. 在备份副本运行 schema plan、digest 和恢复 rehearsal；无差异才进入维护窗。
4. 后端先部署并验证兼容合同；再构建 immutable Cockpit release，最后原子切换 `current`。
5. 本地和公网健康：Gateway、Panel、登录门、静态压缩、handbook、build revision。
6. 使用 Founder 正常会话完成：Project 树、Memory 页面、Resource 新建/编辑/刷新、Work 同 Project、Team Role/Skill/Tool、
   Notebook capture/read/assistant、Architecture 只读。
7. 检查浏览器网络无旧 Team/Memory/Goal 写入口；检查服务日志无 5xx、权限绕过、迁移兼容异常。
8. 记录 release revision、tree digest、迁移 receipt、E2E run id、公开 URL 与回滚锚。

回滚：先原子切回上一 Web release；Panel/OC App 回退到兼容版本；schema 只做 authority marker 回退或从已验证备份恢复，
不对生产根执行宽泛删除。

## 10. 进度

- W0：2026-10-21 开始。远端 `master` 已 fetch 并快进到 `9c2674bb7b240a2198a23cad4fa2e782a70acbee`；开始时工作树清洁。
- W1：完成。新增纯 Project tree selector、Team tree snapshot contract 与 Panel 组合边界；Project 缺父/循环/过滤祖先、
  breadcrumb 和 Role snapshot digest 均有自动化合同。
- W2：完成。Project index/detail/Resource 与 Work 共用 ProjectDirectory 和展开状态；Resource read/write/upload/mkdir/
  move/trash/restore/search 保留，Work 不再用项目下拉模拟目录。
- W3：完成。Team 默认入口改为可搜索、可键盘操作的 Role 树；Skill、Tool/MCP 作为 Role 成员，普通 Team 页面不加载图引擎；
  520 Role/520 Skill 和 Architecture 1100 Role 压力合同通过。
- W4：完成。Notebook 移入 Space 且只保留一个导航入口，source/agent 旧 URL 仍可恢复；capture、原文按需读取、Notebook
  Hermes、Git/回收等后端合同不变；Architecture 继续作为只读组合视图。
- W5：完成本次安全删除。`Project.board` 与无差异的 `components` 从领域/API/声明删除，旧 DB 字段可读并在下一次
  写入清除；旧 Goal/Area Portfolio 传感器改为只陈述 Project/Work 事实的轻量快照；PC 端未引用业务样式与空 barrel
  一并移除。十张同构
  `oc_team_*` 表事务迁移为 `oc_team_record(kind,id,revision,position,payload)`。全部十种 kind 的 identity、revision、
  position、payload 与重复升级均已验证；Area/Goal/Focus 的物理表删除仍按既定观察期留给独立维护迁移。
- W6：完成。Panel 29/29；Web 脚本 10/10、核心浏览器 16/16、UI contract 单次 72/72（26.4m）、axe 52/52、
  lint/build/Storybook/bundle budget 全绿；system E2E 两次 13/13，最近完整运行
  `e2e-20261021082535-c22ea783`（24.1m，cleanup resources=0）；J04 接管/归还另有三次真实通过。
- W7：完成。仓库正式 `release-cockpit.sh --verify` 通过；offline gate 68/68，system E2E 13/13，
  receipt 为 `.oc/verification/20261022T002457Z-offline/receipt.json`，E2E run 为
  `e2e-20261022002458-8ee1b21a`，清理后残留资源为 0。实施 revision `1efb2e9a` 与 Web release
  `20261022T010206Z` 已上线；公网健康、登录门、静态资源、MCP 权限负例、Handbook 与真实
  Playwright Firefox PC 浏览器检查全部通过。
