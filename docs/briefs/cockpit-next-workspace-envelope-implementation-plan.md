# Cockpit Next Workspace Envelope 实施计划

状态：实现与本地验证完成；按 Founder 最新指示，先推送 `master` 保存代码，再发布供 review。

## 目标

所有可路由页面共享同一套内容主体语言：操作/搜索/筛选栏位于 Envelope 之前；连续内容工作面位于统一主容器；右侧详情按需并列。不同页面只改变内容结构和必要的交互行为，不改变外层背景、边框、圆角、阴影、留白和响应式切换规则。

Provider 全幅工作台不再是视觉特例。它复用同一 Envelope，只保留嵌入高度、焦点边界、滚动所有权和独立打开等行为差异。

## 分层契约

1. `F0 Context Shell` 只拥有 0 级顶栏、1/2 级导航和 workspace 滚动。
2. `FloorplanFrame` 独占 Identity、3 级导航、Toolbar、Workspace Envelope、Evidence 的排列。
3. `WorkspaceEnvelope` 独占 `secondary / primary / detail` 的尺寸、表面和响应式关系。
4. Surface 只向 slot 提供业务内容，不得从业务 CSS 反向选择或覆盖 `.oc-floorplan`。
5. URL 中的详情参数和 `selectionActive` 共同驱动手机端单面切换，Surface 不再维护另一套 CSS 选择状态。

## 实施顺序

- [x] 建立隔离 feature worktree，保护当前工作区和 `master`。
- [x] 将 Envelope 应用于 F1—F10，移除 floorplan 白名单和 F9 视觉旁路。
- [x] 把对话、自动化、能力、记忆、笔记、文件、健康页迁移到标准 slot。
- [x] 为可深链详情补充显式 selection contract；能力详情增加独立 URL 参数。
- [x] 将 loading/error/unavailable 放入同一 Envelope，不再替换整个页面骨架。
- [x] 建立架构门禁：Surface CSS 不得覆盖 Floorplan 外壳。
- [x] 完成本地 build、lint、unit、E2E、a11y 和 Storybook 检查。
- [x] 生成桌面/移动端视觉证据，确认各页面比例与单面切换。
- [ ] 提交 feature branch，发布 review 候选并验证线上深链。

## 验收标准

- 目标、项目、任务、团队、对话、知识、系统、运行中心和 Provider 在相同 viewport 下具有一致的主体外边距和表面样式。
- 有索引的页面由 shared secondary slot 分栏；有详情的页面由 shared detail slot 分栏；业务 CSS 不参与外层列定义。
- 详情深链可刷新、前进/后退；手机只显示当前任务面，不把索引和详情压成窄列。
- F9 与其他页面的外框一致，且 iframe 不出现双滚动或额外卡片套卡片。
- interrupted state 保留 Identity/L3/Toolbar 上下文，并在主容器中显示标准状态。
- 质量门禁和发布检查全部通过；容器镜像重建若导致环境暂时不可用，等待环境稳定后重试，不篡改镜像工作。
