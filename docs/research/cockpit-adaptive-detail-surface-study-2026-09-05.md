# Cockpit 可选详情工作面研究与落地判定

> ⚠️ 历史调研档：本文保留当时的界面观察与落地判断，不作为当前 Cockpit 合同。

日期：2026-09-05  
状态：已完成调研，基础骨架第一阶段已落地到 `codex/adaptive-detail-surface`

## 问题

当前 `WorkspaceEnvelope` 只要收到 `detail` slot，就在桌面端永久切出 `360px` 详情列。业务页即使没有真实选择，仍会显示空详情或默认第一项详情，主工作面因此长期损失宽度。实现也没有表达“临时检查”和“持续主从工作”是两种不同任务。

问题不是 360px 是否合适，而是骨架把“组件存在”误写成了“用户现在需要它”。

## 实看与官方模式

### 腾讯云控制台（Windows 登录态实看）

本次复用同日 Windows 登录态观察：轻量应用服务器列表、实例概览、防火墙、快照、监控、执行命令，以及 DNSPod 域名记录和批量操作页面。

- 资源列表不会常驻一个空白右栏；资源本身拥有可分享、可继续操作的材料时，进入完整对象页。
- 对象页将身份固定在内容顶部，以页内导航切概览、监控、防火墙等材料；对象事实不另占一条恒定“详情列”。
- 批量添加、短表单和临时确认使用独立任务层，不让辅助内容永久压缩表格。

这一观察与仓库既有校准记录 [`cockpit-next-tencent-console-ue-study.md`](../briefs/cockpit-next-tencent-console-ue-study.md) 一致。

### 腾讯 TDesign

[TDesign Drawer](https://tdesign.tencent.com/react/components/drawer) 将抽屉定义为由临近控件触发、从屏幕边缘进入的半屏浮层，并提供 overlay、无蒙层、挂载到父容器、关闭销毁和可拖拽尺寸等变体。实际运行示例确认默认抽屉不会提前占位，打开后有明确关闭入口。

可借鉴：可选详情由选择动作触发；drawer 是状态，不是页面永久列。

### PatternFly

[Primary-detail](https://www.patternfly.org/patterns/primary-detail/design-guidelines/) 将详情通常放在可滑出的 drawer 中，适合从大列表连续检查多项、又不丢失列表上下文；[Drawer](https://www.patternfly.org/components/drawer/) 同时支持 overlay、inline、静态、断点和 resize。其组件选择指南还指出：很少的信息用全宽/全高 drawer 可能浪费空间，应考虑 popover；多对象比较则更适合展开行。

可借鉴：drawer 不是唯一答案；是否遮盖、是否挤压、是否可 resize 应由任务语义决定。

### Ant Design

[Ant Design Drawer](https://ant.design/components/drawer/) 建议在不离开当前上下文的前提下处理子任务、编辑表单或复用表单。它不是独立对象导航的替代品。

可借鉴：轻量预览和子任务进入 drawer；拥有独立生命周期的对象进入 route。

### SAP Fiori

[Flexible Column Layout](https://experience.sap.com/fiori-design-web/flexible-column-layout-web-component/) 只用于真正的 list-detail 或 list-detail-detail drill-down；官方明确不建议用它承载少量辅助信息。[Side Panel](https://experience.sap.com/fiori-design-web/side-panel/) 可展开/收起，主要承载评论、附件、历史等与主页面有关但非关键的上下文。

可借鉴：持续主从关系与可选辅助信息必须分成两种骨架合同。

## OC 页面需求判定

| 页面/内容 | 详情性质 | 判定 |
|---|---|---|
| 今日待处理消息 | 临时证据与下一步，选择前不需要 | 容器内 drawer；可关闭 |
| 助理能力声明 | 少量纵向事实 | drawer；未来字段极少时可降为 popover |
| 系统健康收据 | 高频逐行巡检，不是独立对象页 | 无蒙层 drawer；保持列表宽度 |
| Runtime 资源 | 巡检后会触发主工作面的写入确认 | selection split；未选择时不占位 |
| 基础设施节点 | 图/轴上的上下文检查器 | drawer；不重排底层画布 |
| Team Role 图节点 | 高频连续切换并依赖邻接关系 | persistent split；完整 Role 继续进入对象 route |
| Architecture Role/Skill/Tool | 高频连续切换并依赖树路径 | persistent split；保留树位置 |
| Project Intent 节点正文 | 树节点按需正文 | drawer；完整材料仍留在 Project route |
| Project/Space Task | 状态推进、依赖、执行链，是持续工作 | split；未选择时不占位，选中后保留看板上下文 |
| Desk 文件正文 | 与 Notebook 相同的索引→阅读器 | F3 secondary→primary；288px 索引，其余给正文，手机单面 |
| Knowledge / Notebook / Automation / Chat | 已经由 secondary→primary 表达主任务 | 不再叠加全局 detail drawer |
| Direction trace、Area/Goal/Project facts、Team provenance | 非选择详情，是页面补充事实 | 暂保留 split；第二阶段并入主内容 disclosure 或 evidence |

## 骨架合同

1. `detailParam` 表示可路由选择，但不再自动意味着永久列。
2. `selectionActive=false` 时，route-backed detail 不挂载、不占宽度，也不显示伪空态。
   列表、图和树也不再暗中把第一项标成已选择；只有 Team 与 Architecture 的 persistent split 保留默认上下文节点。
3. route-backed detail 默认使用 `drawer`；业务页只有在持续主从工作确有必要时显式声明 `detailPresentation: "split"`。
4. Team 与 Architecture 是明确例外：`detailPersistent: true` 保留当前常驻主从体验，并由同一个骨架合同表达。
5. drawer 附着在当前 Workspace Envelope 内，保持 Shell、对象身份、工具栏与主内容上下文可见；不是全屏模态。
6. drawer 有明确关闭按钮；关闭只删除当前 detail 参数，保留视图、筛选和其它 route 上下文。
7. 手机继续使用单工作面：打开详情后显示详情，关闭后回到列表/图/树；不把两面压成窄列。
8. reduced-motion 下取消进入动画，关闭后恢复主工作面焦点。

## 这次落地范围

- `FloorplanRouteContract` 新增 `detailPresentation: "drawer" | "split"` 与 `detailPersistent`。
- 所有 route-backed detail 在未选择时不再渲染。
- route-backed detail 默认变为容器内右侧 drawer，并提供关闭入口。
- Task 与 Runtime 资源显式选择 split；但 split 也只有选择后才占位。
- Desk 改为与 Notebook 相同的 F3 index-reader 比例，不再使用 detail slot。
- Team 与 Architecture 显式选择 persistent split，保留现有体验。
- 新增布局回归：验证系统健康页未选择时没有详情面，选中后 drawer 不改变主面宽度，关闭后保留当前列表与其它 URL 条件。

## 后续边界

第一阶段不把静态事实面强行改造成 drawer，因为它们没有“选择/关闭”的 route 语义。第二阶段应逐页删除这些伪详情 slot：方向来源并入 evidence，Area/Goal/Project facts 并入对象正文的 disclosure，Team provenance 并入对象来源段。完成后，`detail` slot 将只表达真实选择关系。
