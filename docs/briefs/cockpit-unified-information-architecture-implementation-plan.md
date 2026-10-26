---
doc: plan
title: "Cockpit 统一信息架构实施、测试与发布计划"
status: active
owner: architect
created: "2026-10-22"
summary: "以递归 A0、共享树 primitive、Team Role 工作区和语义路由为主线，完成全站信息层级统一并经过完整测试与生产发布。"
design_ref: cockpit-unified-information-architecture-detailed-design.md
related:
  - ../adr/0145-space-is-three-trees-and-two-lenses.md
  - space-directory-convergence-implementation-plan.md
  - ../runbooks/cockpit-next-system-e2e-review.md
---

# Cockpit 统一信息架构实施、测试与发布计划

## 1. 波次与退出条件

| Wave | 交付 | 退出 Gate |
|---|---|---|
| W0 | 最新 master、设计、基线与影响清单 | clean baseline；lint/test 通过；发布链路已核对 |
| W1 | 语义 route 与递归 A0 | 旧 URL canonicalize；当前祖先自动展开；桌面/移动同模型 |
| W2 | 共享树与导航 patterns | 键盘/ARIA/搜索/展开/选择 contract 通过；无领域万能 Node |
| W3 | Team 角色与能力 workspace | Team 根仅团队概况；具体 Role 才有 A2；Skill/MCP/Tool 原位详情；跨 Role 功能移出页面 Tabs |
| W4 | Project/Notebook/Architecture 对齐 | 三棵树共享交互；Project A2/A3 不回归；简单页自动折叠层级 |
| W5 | 全量测试与真实浏览器验收 | lint/test/build/UI/a11y/system + desktop/mobile browser 全绿 |
| W6 | 不可变生产发布 | release revision、健康、登录门、关键旅程、回滚锚有证据 |

## 2. 兼容与提交策略

- 每一 Wave 独立可回滚；route compatibility 先于 UI 切换，旧 `lens/obj` 不会变死链。
- 不改后端 authority，不引入数据库迁移；本轮只组合现有 Team tree/portal facts。
- 新 URL 只生成语义参数；legacy 参数只读迁移并进入计数观察期。
- 发布脚本要求 clean tree，故全部 gate 通过后形成单一可审计提交，再执行 `tools/release-cockpit.sh --verify`。

## 3. 自动化验证矩阵

- frontend-core：route canonicalization、surface manifest、history policy。
- Web：architecture lint、CSS token、TypeScript production build、core contracts。
- UI contract：导航活动态、Team tree 键盘、A2/A3 恢复、成员 detail、legacy deep link。
- a11y：tree/treeitem、nested navigation、focus return、390px drawer、reduced motion。
- system E2E：Team read journey、draft governance 无回归、Project work/content、Notebook、Architecture。
- 真实浏览器：1440×900 与 390×844；截图和 snapshot 放在 `output/playwright/unified-ia/`。

## 4. 发布和回滚

1. 全部本地门禁通过并记录 revision；确认无意外文件或凭证。
2. 提交并推送 `master`，再由正式脚本拉取同一 revision；禁止同步 dirty workspace。
3. `tools/release-cockpit.sh --verify` 完成 offline gate、system E2E、不可变 Web release 与公网 smoke。
4. 公网验证导航、Team Role/Skills/MCP/Tools、Project tabs、Notebook、Architecture、Back/refresh 和 390px。
5. 若失败，先切回上一 Web release symlink；本轮无 schema/data migration，无需数据库回滚。

## 5. 进度

- W0：完成。初始基线 `96996c04` 通过 lint 与 core test；实现完成后又合并远端 `master@8ecc817f`（resident Host 绑定 owner-enrolled Machine），其运行时 HTTP 检查及合并后的前端核心测试、production build 均通过；正式发布脚本和不可变 release/回滚机制已核对。
- W1：完成。新增 `team_area/team_view/team_item`，旧 `lens` 及 Skill/Tool `obj` 可规范化；A0 改为递归模型并自动展开当前祖先，移动端 More 复用相同导航。
- W2：完成。新增 `ui/primitives/AccessibleTree` 与 A2/A3 的 `SectionNavigation/ViewNavigation`；Project、Team、Notebook、Architecture 共用树的选择、独立展开按钮和键盘语义，领域数据仍由各 surface adapter 负责。
- W3：完成。Team 左侧仅 Team/Role，行计数明确为 child Role、S/M/T；Team 根只承载团队聚合概况，选择具体 Role 后才披露“概况/Skills/MCP/Tools”，能力详情留在同一 Role 工作区。能力建设、治理、学习任务已移入 A0。
- W4：完成。Project 保留每节点 A2/A3 并改用语义 wrappers；Notebook 从首层分组升级为完整 Markdown path tree；Architecture 使用只读共享树。
- W5：门禁基线已建立。统一架构首发通过 core 16/16、UI contract 80/80、axe 52/52、system 13/13 与 bundle budget；2026-10-26 的 Role-scope 修正再次通过 lint、core、production build、UI contract 80/80、axe 52/52 和真实 Team J07。最终全量 system/public 证据由 W6 正式发布回执记录。
- W6：唯一发布路径为 `tools/release-cockpit.sh --verify`；每次发布前必须 fetch/merge 远端 `master`、保持 clean tree，并以脚本输出的不可变 revision、offline receipt、生产 smoke 和回滚锚为准，不在本文手写“当前生产”指针。
