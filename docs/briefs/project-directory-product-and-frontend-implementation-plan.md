---
doc: plan
title: "Project 目录工作台与 Work 收口实施计划"
status: complete
owner: product-architecture
created: "2026-10-21"
summary: "按基线、路由、目录工作台、三页收敛、兼容删除、验证和部署七个阶段实施 Project 目录 IA。"
design_ref: project-directory-product-and-frontend-detailed-design.md
related:
  - ../adr/0144-project-tree-is-the-single-content-model.md
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - project-tree-core-model-implementation-plan.md
  - ../runbooks/cockpit-next-system-e2e-review.md
---

# Project 目录工作台与 Work 收口实施计划

## 0. 完成定义

```text
最新 origin/master 基线
+ 稳定 Project tree
+ Overview / Content / Work 三个固定页面
+ Content 功能等价
+ Work 功能等价
+ 旧 URL 有界迁移
+ desktop/mobile/a11y/system evidence
+ production release + public smoke
```

不以“导航里看不到 Work”作为完成；Resource、Promotion、Intent、Board、DAG、Context、Session 和 Attempt 任一能力丢失都阻断发布。

## 1. 实施纪律

1. 独立 worktree 与分支工作，开始和发布前都 fetch `origin/master`。
2. 先提交设计与路由测试，再移动组件；每波可独立审阅。
3. 先增加 canonical route 与兼容测试，再移除旧导航/Surface。
4. UI 只使用 authority 已返回字段，不用占位数据冒充配置。
5. Project tree 不读取 Content body 或 Task DAG。
6. 写操作继续走现有 API、CAS/ETag、权限和 receipt。
7. 每波运行最小相关测试，发布前运行完整前端 verify 与受影响 system journey。
8. 部署只使用 `tools/release-cockpit.sh --verify`；发布前 worktree 必须干净且提交可追溯。
9. 线上只做只读 smoke 和已授权验收路径，不在生产创建无清理方案的数据。

## 2. Wave 与退出 Gate

| Wave | 交付 | 退出 Gate |
|---|---|---|
| W0 | 最新基线、详细设计、基线证据 | worktree clean；相关测试基线可解释 |
| W1 | Canonical routes 与旧 URL migration | frontend-core route/core tests 全绿 |
| W2 | ProjectDirectory tree 与 Project shell | tree unit/UI contract、键盘、窄屏通过 |
| W3 | Overview / Content / Work 三页 | 固定 Tab 与信息层级 contract 通过 |
| W4 | Content / Work 功能迁移 | Resource、Promotion、Board、DAG、Session/Attempt 等价 |
| W5 | 旧入口退役与文档收口 | 无新 global Work link；compat routes 覆盖 |
| W6 | 完整本地与 system 验证 | lint/test/build/storybook/layout/a11y/system 通过 |
| W7 | 提交、同步、生产部署与 smoke | release receipt；公网 build/health/关键页面成立 |

## 3. W0：基线与文档

- 记录 origin commit、branch、worktree、dirty state；
- 保存上一版未提交原型为可恢复 stash，不混入实施；
- 读取 ADR 0144、Project tree design、Work canon、Cockpit floorplan 与 release runbook；
- 运行 frontend-core core route 测试、当前 UI contract 的 Project/Work 子集和生产 build；
- 用浏览器保存现有 Project index、Project Overview、Resource、Project Task、global Work 和 DAG 基线截图到 `output/playwright/`。

Gate：失败是现有基线还是新改动必须可区分；设计文档包含能力不丢失矩阵。

## 4. W1：路由先行

- Route params 增加 `content_view`、`work_view`、`extension`；
- 新增 Overview/Content/Work/Intent extension surface definitions；
- canonicalizer 迁移 resources、knowledge、intent、global board、global DAG；
- 无 Project 的旧 Work 路由落到 Project index 并保留 `ptab=work` 选择意图；
- 删除新代码生成 global Work href 的能力；
- 更新 route fixture、surface manifest、handbook mapping。

Gate：parse/canonicalize/format/refresh/history 测试覆盖所有迁移表条目。

## 5. W2：Project tree 与 shell

- 复用最新基线 `frontend-core/project-tree.ts`：建树、循环检测、搜索祖先保留、稳定排序，不建立第二套树模型；
- 扩展共享 `ProjectDirectory.tsx/css`：tree semantics、键盘、展开、搜索、状态；
- 新建 `ProjectWorkspace`：桌面 rail、折叠、移动抽屉、focus restore；
- Project index 与所有 Project detail 共用同一目录组件；
- Project 切换保留 Overview/Content/Work 视图并清理旧 detail params；
- 本地状态只保存当前页面的展开/折叠，不保存业务选择或写入 authority。

Gate：叶子、非叶子、不可见 parent、循环、搜索、键盘、390px/768px/1440px 截图与 a11y 通过。

## 6. W3：三个固定页面

- MaterialNav 收敛为概览、内容、工作；
- Overview 删除把 Intent 当固定材料的入口，增加基本字段、配置事实与可选扩展区；
- 空 Intent 且无 tag 时不显示；legacy non-empty graph 保留入口；
- Content 增加内容库/待沉淀内部切换；
- Work 增加看板/执行 DAG 内部切换；
- 所有用户文案统一：Project=项目，Resource 用户面=内容，Promotion=待沉淀，Task board=工作看板。

Gate：固定 Tab 恰好三个；可选扩展不占固定 Tab；unknown/empty/error 文案准确。

## 7. W4：功能迁移

### Content

- 复用并重组 Resource CRUD/search/policy/target；
- 复用 Promotion list/detail/decision；
- 保证 Task Context ref 可由 Work 进入 Content reader；
- 保证旧 Memory/Document/Knowledge URL 恢复到正确子视图。

### Work

- Project board 保留五列、分页、搜索、create/mutate；
- 将 DAG surface 移入 Project Work route；
- DAG detail 保留 Context、Session、Attempt、takeover/return；
- 返回链恢复当前 Project board、query 与 Root；
- 移除跨 Project 新建与 Project 下拉，不保留第二套 Board UI。

Gate：UI contract 对每项能力至少有一条成功路径和一条关键失败/空态路径。

## 8. W5：退役与文档

- Space navigation 删除 Work；
- 删除 `SpaceTasksSurface`、global BoardView、global TaskTabs 与死 CSS；
- `space.tasks` manifest 标记/删除前确认所有 legacy route 已 canonicalize；
- 更新 Cockpit/Work 当前态文档与 handbook；
- `rg` Gate 禁止新的 `kind=tasks` href、固定 Intent/Knowledge Tab 和“项目资源”用户文案；
- 保留 API `/tasks/*`，因为它是 Project Work 的读接口，不因前端路由更名而改 authority。

Gate：净 Surface/入口/组件数量下降；无功能仅靠旧 surface 存活。

## 9. W6：验证矩阵

### 静态与单元

```bash
npm run lint
npm run test
npm run build
npm run build:storybook
npm run check:architecture
npm run check:css-tokens
```

### UI contract

```bash
npm run test:ui-contract
npm run audit:a11y
```

重点覆盖：

- Space 只有 Project/Team/Notebook/Architecture，不再有独立 Work；
- tree 层级、选择、搜索、键盘、移动抽屉；
- Overview/Content/Work 三 Tab；
- Resource CRUD 与 Promotion；
- Project board → DAG → Context/Session/Attempt → 返回；
- 所有兼容深链刷新与 history；
- 320/390/768/1024/1440 宽度无横向溢出、遮挡或不可达动作；
- reduced motion、focus visible、axe critical/serious 为 0。

### System E2E

```bash
bash e2e/run.sh check --feature project-resources
bash e2e/run.sh check --feature manual-work
bash e2e/run.sh check --feature automation-control
bash e2e/run.sh check --plan
```

若 planner 使用不同 feature 名，以 coverage manifest 返回为准，不猜测命令。

Gate：所有受影响 journey 自动证据全绿，失败 trace 与截图已人工复核。

## 10. W7：提交与部署

1. 凭据扫描、`git diff --check`、状态检查；
2. fetch `origin/master`，解决并重跑受影响 Gate；
3. 形成可追溯 commit，推送分支；
4. 在远端 master 仍为已验证祖先时 fast-forward 发布提交；
5. 从干净 worktree 执行：

```bash
bash tools/release-cockpit.sh --verify
```

6. 检查核心服务、北京 immutable Web revision、Panel/Gateway health、gzip 与 handbook smoke；
7. 公网浏览器只读验收 Project tree、三 Tab、旧 Work URL redirect、mobile drawer；
8. 保存脱敏 release evidence，不记录 Cookie、token 或生产正文。

部署失败时停止，不重复覆盖；使用 release 脚本保留的 immutable revision 与现有 rollback 机制恢复上一版本。

## 11. 最终回报

- commit / remote master / deployed revision；
- 设计与实施文档链接；
- 改动的 IA、路由与能力映射；
- 所有测试命令及结果；
- 部署与公网 smoke 结果；
- 仍存在但明确不属于本轮的后续项。

## 12. 实施回执（2026-10-22）

### 已完成

- 基于 `origin/master@cd1b4cc3` 的独立 worktree/branch 实施；发布前再次 fetch，远端基线未移动；
- Space 二级入口删除 Work，保留 Project / Team / Notebook / Architecture；
- Project index 与 detail 共用稳定 Project tree，父节点与叶子节点使用同一种 Project 交互；
- Project 固定页收敛为 Overview / Content / Work；Content 内含内容库/待沉淀，Work 内含看板/执行 DAG；
- Intent 退出固定 Tab，成为 Overview 的可选扩展；Goal/Area 继续只由 tag 与普通 Content 表达；
- 旧 Resource/Knowledge/Intent/global Work/DAG 深链有界 canonicalize，新链接不再生成 global Work route；
- Project Work/Content 使用 identity 读取，Overview/Intent 使用 summary 读取；概览计数与 Intent 事实未删除；
- 手机 Project Session 创建后先进入对话，再异步刷新运行中心，避免后台刷新阻断用户跳转；
- E2E coverage manifest 已覆盖 Project 聚合、query key/query options 与移动现场变更；系统栈支持显式复用已验证产物，
  以及有边界的 Prefect/服务冷启动预算，默认 CI 行为不变。

### 验证回执

- Panel：29/29 tests 通过；
- Project 关键 UI contract：4/4 通过；更早的完整 UI contract 为 72/73，唯一失败是 Architecture 1000-node 的共享机器瞬时性能阈值，隔离复跑通过；
- a11y：Project Overview/Content/Work/DAG desktop/mobile 均为 0 serious/critical；完整批次 51/52，唯一失败是共享机器上的移动连接 ready 超时，隔离复跑通过；
- system E2E：J01、J09、J02、J14、J03、J08 全部在真实隔离 Cockpit Next → Panel → OC App → authority 链路通过；
- system E2E 未使用 browser API interception；临时 Project Resource 由 Journey 清理；
- production build 与 Storybook build 已通过；最终 release gate 与部署回执由发布步骤生成。

### 非本轮

- 删除 Space、提升 Project/Team、把 Architecture 迁入 System；
- 改写 Project/Task authority 或增加通用 tag rule engine；
- 将全局 Automation 退役。Automation 继续作为跨 Project 镜头，真实执行落点仍是 Project Work。

### 第二阶段完成度回执（2026-10-22）

- 独立 worktree 已快进到双方合流后的 `origin/master@9d836db9`；历史为线性祖先关系，没有覆盖另一 session 的提交；
- 使用真实 system E2E 截图复核后，修正 Project Overview 窄主栏与空白详情栏，形成全宽 Project dossier；
- 删除 Project index 的装饰渐变，继续只用目录 rail 表达 Project 树这一视觉签名；
- Work 五列在常见桌面宽度内完整呈现，并保留窄屏有界滚动；
- 新增桌面与 390px 布局合同，验证工作区宽度、目录事实阅读顺序、响应式换列和横向溢出；
- 当前提交前本地 Gate：Panel 31/31、Web scripts 10/10、core 16/16、UI contract 77/77、a11y 52/52、
  release-quality 4/4、生产 build、Storybook、bundle（450086 gzip bytes，无违规）、供应链 evidence 与 rollback rehearsal 全绿；
- 正式 `release-cockpit.sh --verify` 已针对 `a5985e60` 重新执行：system E2E 13/13 通过（16.0m，
  `e2e-20261022021057-6ed6294d`，清理后临时资源为 0），离线总门禁回执为
  `.oc/verification/20261022T021056Z-offline/receipt.json`；
- 北京 Web immutable revision `20261022T023648Z` 已发布，构建 3866 modules 与 18 个 handbook 页面；公网根页 200、
  Gateway health 正常、匿名 MCP 401、缺失 handbook 页面 404、JavaScript gzip 正常；发布脚本最终确认
  `released cockpit with one-creator=a5985e60`。
