## 7. 前端：项目 / 工作 / 团队

范围：`frontend/workspace/src/surfaces/{space,work,operations/team-*,actions}`、它们用到的 `query` 层与 `floorplans`，以及手机端 `frontend/web/src/mobile-next` 中对应的页面。全部依据实际读到的代码；没有核实的地方写「未核实」。

**文件缩写**（路径前缀均为 `frontend/workspace/src/`，手机端为 `frontend/web/src/mobile-next/`）

| 缩写 | 文件 | 缩写 | 文件 |
|---|---|---|---|
| SS | `surfaces/space/space-surface.tsx` | TSf | `surfaces/operations/team-surface.tsx` |
| PD | `surfaces/space/project-directory.tsx` | TSh | `surfaces/operations/team-shared.tsx` |
| MA | `surfaces/actions/module-actions.tsx` | TP | `surfaces/operations/team-panorama.tsx` |
| WS | `surfaces/work/work-surface.tsx` | TO | `surfaces/operations/team-object.tsx` |
| LP | `surfaces/work/lease-panel.tsx` | TOp | `surfaces/operations/team-operations.tsx` |
| TD | `surfaces/work/task-dag.tsx` | TV | `surfaces/operations/team-versions.tsx` |
| TB | `surfaces/work/task-board.tsx` | TA | `surfaces/operations/team-acquisition.tsx` |
| FP | `floorplans/floorplans.tsx` | CD | `surfaces/operations/capability-detail.tsx` |
| PT | `ui/patterns/patterns.tsx` | FDR | `ui/patterns/FileDropReview.tsx` |
| QW | `query/views/work.ts` | QS | `query/views/space.ts` |
| QA | `query/views/assemble.ts` | QD | `query/views/dispatch.ts` |
| MW / MT / MP / MR | `MobileWorkSurface.tsx` / `MobileTaskDetail.tsx` / `MobileProjectContext.tsx` / `MobileReviewsSurface.tsx` | | |

**三处复合读取**（下表用【】引用）

- 【空间页】`spaceQueries.page()` → 并行 `GET /v1/projects`、`GET /v1/team/roster`、`GET /v1/team/resources`、`GET /v1/team/drafts`（仅有 `team.govern` 权限时）、`GET /v1/team/ops/overview`（仅有 `team.optimize` 权限时）、`GET /v1/operations/catalog`（QS:33-36，QA:91-105）。
- 【项目对象页】`spaceQueries.resource("project", slug)` → `GET /v1/projects` + `GET /v1/team/roster`；非 `identity` 范围时再读 `GET /v1/project-intent/graph?project=` 和 4 次 `GET /v1/work/board?project=&status={running|blocked|ready|todo}&limit=1`（QS:86-128）。
- 【项目索引】`spaceQueries.index(tag,q)` → `GET /v1/projects`，过滤、排序、分页都在前端做（QS:55-81）。
- 以上三者都先取当前账号 `GET /v1/me`（`query/views/client.ts`）。

**平台规则**：三个页签在桌面客户端和网页都可用；手机（已安装的独立网页应用，`platform/browser.ts:51` 判为 `mobile-web`）只放行 `work.board`、`work.dag`（`frontend-core/src/surface.ts:56-58`），其余显示「请在客户端中使用此功能」（`app/workspace/SurfaceWorkspace.tsx:49-53`）。另有独立的手机应用 `/m`（`frontend/web/src/app/App.tsx:23`），底部四个页签「等你 / 工作 / 审阅 / Agent」（`MobileNextApplication.tsx:23`），其中「工作」「审阅」是这三个页签的手机版。独立网页应用实际打开 `/cockpit` 还是 `/m`：未核实。

**导航模型**（`app/navigation/navigation.model.ts:31-41`）：项目 `children: []`（无二级）；团队四个二级「角色与能力 / 能力建设 / 治理 / 能力优化」；工作两个二级「看板 / 依赖图」。

---

### 一、项目

#### F1 视图表（项目）

| # | 视图（可见标题） | 层级 | 路由参数 | 组件 文件:行 | 版式 | 展示的数据（query → HTTP） | 空状态 / 等待 / 失败文案（原文） | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| P-V1 | 「项目目录」（侧栏；窄屏时是标题为「项目目录」的弹窗） | 抽屉 / 弹窗 | 无（本地状态；桌面存在 `expandedNodeIds`） | PD:112-193（树 PD:36-100） | 无（自定义 `oc-project-workspace`） | 由父级传入的项目列表（【项目索引】或【项目对象页】） | 「当前范围没有匹配的项目。」（PD:97） | ✓/✓/✗ |
| P-V2 | 「选择一个项目」 | 一级 | `v=projects`、`tag`、`q` | SS:138-149，挂载 SS:442-451 | 无（surfaces.yaml 写 F3-list-object，代码没有用版式） | 【项目索引】；显示「项目」数、「顶层项目」数 | 说明文「从项目目录里选择一个项目，查看它的概况和内容。上级项目和子项目都是完整的项目；项目的任务在「工作」里按项目筛选。」；侧栏「怎么新建项目」「让已接入的 Agent 创建：告诉它项目名称和它属于哪个上级项目，创建后会出现在目录里。」；冷启动「正在组合工作面」「等待各权威返回，不提前填入猜测值。」（SS:103）；失败「权威数据没有到达」（SS:96） | ✓/✓/✗ |
| P-V3 | 「概况」→「状态」 | 二级页签 + 三级页签 | `v=projects&obj=project:{slug}` | SS:158-172 | F2ObjectWorkspace | 【项目对象页】：说明、上级、「运行 / 阻塞 / 就绪 / 实例」四个读数、实例列表、「目录信息」（上级项目、任务、可见范围、状态、类型、标签） | 「尚未填写项目说明」「没有更多说明」「普通项目」「无标签」「根项目」「未声明」；读数缺失显示「—」 | ✓/✓/✗ |
| P-V4 | 「概况」→「意图」 | 三级页签 | `…&extension=intent`、`intent={节点ref}` | SS:174-206 | F4HierarchyBrowser | 【项目对象页】里的 `project_intent` 图；工具栏「N 节点 / N 根意图 / N 待裁决」 | 「权威确认这个项目还没有意图节点。」（SS:196）；图不可达时整页为版式的不可用状态「此工作面在当前平台不可用」「保留上下文，并转到受支持的平台继续。」（FP:141，SS:179 传 `state="unavailable"`） | ✓/✓/✗ |
| P-V5 | 节点正文（标题「{类型} · {节点标题}」或「节点正文」） | 抽屉（`detailParam: "intent"`，默认抽屉） | `intent=` | SS:189、SS:208-210 | F4 的 detail 槽 | `spaceQueries.intent(ref)` → `GET /v1/project-intent/read?node_ref=`（QW:283-301） | 「选择一个节点，正文才会按需读取。」「这份材料没有正文。」「正文读取失败」「正文已由权威按预算截断。」 | ✓/✓/✗ |
| P-V6 | 「内容」→「项目资料」 | 二级页签 + 三级页签 | `…&ptab=content`、`path`、`doc`、`q` | SS:258-365 | F3IndexReader（secondary = 目录，primary = 阅读区） | `spaceQueries.resources(slug,path)` → `GET /v1/project-resources/list?subject_ref=project://{slug}&path=&limit=200`；`resourceBody` → `GET /v1/project-resources/read?…&byte_budget=262144`；父目录再读一次 list（用于「回收当前目录」的 etag）；【项目对象页】identity 范围 | 「这个目录还没有资源。」；未选文件「选择项目资料目录或文件」「项目资料只承载 notes 与 resources；任务上下文在“工作”的依赖图里。」；工具栏提示「进入“项目资料”目录后可管理内容」；「正在读取项目目录…」「项目目录读取失败」「正在读取项目内容。」「正文已按读取预算截断，不能直接编辑。」「二进制文件保持原始字节，不在浏览器内编辑。」 | ✓/✓/✗ |
| P-V7 | 「内容」→「长期文档」 | 三级页签 | `…&ptab=content&content_view=documents`、`path`、`doc`、`q` | 同 SS:258-365（`view==="documents"`） | F3IndexReader | 同 P-V6，但根目录只显示六类 `product/design/adr/research/runbook/reference`（SS:269） | 「选择一个长期文档分类」「产品、设计、决策、调研、运行手册与参考资料共享同一内容模型，并按项目策略保存。」；工具栏「长期文档按项目保存规则路由」 | ✓/✓/✗ |
| P-V8 | 「长期文档保存规则」 | 折叠面板（在 P-V7 的目录栏内） | 无 | SS:236-256 | — | `spaceQueries.documentPolicy` → `GET /v1/project-documents/policy?slug=` | 「正在读取保存规则…」「保存规则暂不可达。」 | ✓/✓/✗ |
| P-V9 | 「项目云端语义搜索」「N 条结果」 | P-V6/P-V7 阅读区的替换状态 | `q=` | SS:363 | — | `spaceQueries.resourceSearch` → `GET /v1/project-resources/search?query=&project=&limit=50` | 「正在检索项目内容…」「没有匹配的项目内容。」「项目内容搜索失败」 | ✓/✓/✗ |
| P-V10 | 「项目 Git」（Git 保存的分类说明） | P-V7 阅读区的替换状态 | `path=` 指向保存位置为项目 Git 的分类 | SS:363（`kind==="external-listing"`） | — | list 返回的 `target`：相对路径、工作区、机器 | 「这类长期文档由 Agent 在项目工作区中直接维护。」「尚未确认」 | ✓/✓/✗ |
| P-V11 | 「内容」→「沉淀审核」（版式标签写「项目内容 · 待沉淀」，目录栏标题「待沉淀」） | 三级页签 | `…&content_view=review`、`promotion=` | SS:371-394 | F3IndexReader | `spaceQueries.knowledgePromotions` → `GET /v1/project-knowledge/promotions?project=&limit=50`；`knowledgePromotion` → `GET /v1/project-knowledge/promotion?promotion_id=&include_draft=true` | 「Agent 暂未从 Task 提出长期项目内容。」「从左侧选择一条候选」「Agent 只提交经过筛选的 Task 发现；批准后才会成为项目长期文档。」「正在读取候选…」「这条知识候选暂不可达。」「正文尚未返回。」 | ✓/✓/✗ |
| P-V12 | 「确认导入文件」 | 弹窗 | 无 | FDR:34-40（挂在 SS:345-348） | — | 被拖入的文件名与「目标：{slug} / {目录}」 | 「请一次拖入一个文件。」「请先完成当前文件的导入。」「文件名无效，请使用普通文件名。」「文件超过当前接口的上传限制，请拆分后再上传。」 | ✓/✗/✗（只有桌面客户端派发拖放事件：`frontend/client/src/App.tsx:23`） |
| P-V13 | 切换项目时的等待 / 失败页（标签「项目页面」） | 状态页 | 同对象页 | SS:406-422、SS:453-468 | F2ObjectWorkspace（`state=loading|error`） | 沿用上一次的项目列表 | 「正在读取工作面」「当前位置会保留，数据到达后继续。」「工作面没有载入」「检查连接后重试；当前链接可以安全刷新。」（FP:138-140）；项目不存在「Project {slug} 不存在或当前身份不可见。」（SS:400） | ✓/✓/✗ |
| P-V14 | 手机：「查看项目信息与资料」 | 手机任务详情里的折叠面板 | `/m/work?task=` | MP:6-39 | — | `spaceQueries.resource("project",p,"identity")`、`resources`、`resourceBody`（同上三条路径） | 「没有补充说明。」「没有读取到当前项目的说明。」「这不是可直接阅读的文本资料。」「这份目录未在当前设备读取过，请联网后重试。」 | ✗/✗/✓ |
| P-V15 | 手机：「审阅」→ 类型「资料保存」 | 手机页签下的子视图 | `/m/review?kind=promotion&project=&promotion=` | MR:85-126 | — | 【项目索引】；`knowledgePromotions(project,"pending")`；`knowledgePromotion` | 「没有等待审阅的资料。」「没有提供可预览的正文。」「审阅内容暂时无法读取。」 | ✗/✗/✓ |

#### F2 交互控件表（项目）

反馈一栏里「全局失败提示」指所有写操作共用的 `useOperationMutation`：失败时另把一条中文提示写进连接状态（`query/operation-mutation.ts:47-58,108`），它显示在哪里未核实。

| # | 视图 | 控件（原文） | 交互方式 | 触发的行为 | 成功 / 失败反馈 | 类别 |
|---|---|---|---|---|---|---|
| 1 | P-V1 | 「项目目录 ›/‹」（桌面顶栏，`frontend/client/src/app/shell/DesktopWorkspaceShell.tsx:63`） | 点击 | 展开/收起目录（本地状态） | 目录出现/消失 | 导航 |
| 2 | P-V1 | 「项目目录」（网页触发按钮，PD:185） | 点击 | 展开/收起；窄于 767px 时以弹窗出现（PD:144,186） | 同上 | 导航 |
| 3 | P-V1 | 「全部项目」（PD:180） | 点击 | 纯导航 → `/cockpit?v=projects` | 目录收起 | 导航 |
| 4 | P-V1 | 「×」（aria「关闭项目目录」，PD:180）；弹窗形态下 Esc | 点击 / 快捷键 | 关闭目录，焦点回到触发按钮 | — | 导航 |
| 5 | P-V1 | 搜索框「查找项目」，占位「名称、路径、类型或标签」（PD:181） | 输入 | 本地过滤树（标题、slug、说明、类型、标签），不发请求 | 无匹配显示「当前范围没有匹配的项目。」 | 只读浏览 |
| 6 | P-V1 | 项目树的行（标题 + slug；右侧标记「!」、原始状态值、「目标」「领域」，PD:70-72） | 点击 / Enter / 空格 | 纯导航 → `/cockpit?v=projects&obj=project:{slug}`，当前在「内容」时保留 `ptab=content`（PD:102-110） | 目录收起，桌面把焦点移到主区 | 导航 |
| 7 | P-V1 | 树的展开 / 折叠 | 点击箭头，或 ←/→ | 本地展开状态 | — | 只读浏览 |
| 8 | P-V1 | 树的键盘操作：↑ ↓ Home End ← → Enter 空格（`ui/primitives/AccessibleTree.tsx:49-80`） | 快捷键 | 移动焦点 / 选择 | — | 导航 |
| 9 | P-V2 | 「继续加载项目目录」/「正在加载全部项目…」（SS:146） | 点击 | 取下一页（再读一次 `GET /v1/projects`）；页面本身也会自动把所有页读完（SS:439-441） | 计数更新 | 只读浏览 |
| 10 | P-V2 | 「重新读取」（失败页，SS:97） | 点击 | 重新查询 | — | 只读浏览 |
| 11 | P-V3–P-V11 | 返回箭头（aria「返回项目」，FP:204；目标 SS:69-71） | 点击 | 纯导航 → 项目索引（保留 tag/q） | — | 导航 |
| 12 | P-V3–P-V11 页头 | 「提炼」（MA:36-38，渲染于 SS:155） | 点击（复制） | 复制一句话，见 F3 | 浮层「已复制。把这句话发给你的 Agent：」+ 句子 | 交给 Agent |
| 13 | 同上 | 「合并」 | 同上 | 同上 | 同上 | 交给 Agent |
| 14 | 同上 | 「整理」 | 同上 | 同上 | 同上 | 交给 Agent |
| 15 | 同上 | 「存入」 | 同上 | 同上 | 同上 | 交给 Agent |
| 16 | 同上 | 「收起」（MA:43） | 点击 | 关闭复制确认浮层 | — | 交给 Agent |
| 17 | 同上 | 页签「概况」（SS:114-116） | 点击 | 纯导航 | — | 导航 |
| 18 | 同上 | 页签「内容」 | 点击 | 纯导航 → `ptab=content` | — | 导航 |
| 19 | P-V3/P-V4 | 页签「状态」（SS:122-125） | 点击 | 纯导航 | — | 导航 |
| 20 | P-V3/P-V4 | 页签「意图」 | 点击 | 纯导航 → `extension=intent` | — | 导航 |
| 21 | P-V6/7/11 | 页签「项目资料」（SS:131-135） | 点击 | 纯导航 | — | 导航 |
| 22 | 同上 | 页签「长期文档」 | 点击 | 纯导航 → `content_view=documents` | — | 导航 |
| 23 | 同上 | 页签「沉淀审核」 | 点击 | 纯导航 → `content_view=review` | — | 导航 |
| 24 | P-V3 | 「在工作中查看 →」（SS:169） | 点击 | 纯导航 → `/cockpit?v=work&project={slug}` | — | 导航 |
| 25 | P-V3 | 「类型 · {type}」按钮（未发布的类型显示为不可点的「阻断 · 缺少 team/{type}」） | 点击 | 纯导航 → `/cockpit?v=team&obj=role:{type}` | — | 导航 |
| 26 | P-V3 | 「#{tag}」按钮 | 点击 | 纯导航 → `/cockpit?v=projects&tag={tag}` | 索引页显示「当前标签筛选：#tag」 | 导航 |
| 27 | 各视图页脚 | 折叠「数据来源」（PT:128-131；英文标签的条目都收在这里） | 点击 | 展开依据条目 | — | 只读浏览 |
| 28 | P-V4 | 意图节点按钮（序号 + 「{类型} · {状态} · {真伪}」+ 标题 + 「N 条关系」，SS:202-204） | 点击 | 导航加 `intent=`，触发 `GET /v1/project-intent/read` | 抽屉显示正文 | 只读浏览 |
| 29 | P-V4 | 「继续载入 200 个」（SS:205） | 点击 | 本地多显示 200 个节点 | 「已载入 N / M 节点」 | 只读浏览 |
| 30 | P-V5 | 「关闭详情」（FP:58） | 点击 | 从地址里去掉 `intent` | 抽屉关闭 | 导航 |
| 31 | P-V6/7 | 搜索框「搜索项目云端内容」，占位「跨项目资料、长期文档与任务材料搜索」（SS:349） | 输入 | 替换地址里的 `q`，触发 `GET /v1/project-resources/search` | 阅读区换成结果列表 | 只读浏览 |
| 32 | P-V6 | 「新建目录」（仅在 `notes`/`resources` 目录内显示，SS:349） | 点击 | 展开 / 收起建目录表单 | — | 页面手工写入 |
| 33 | P-V6 | 字段「新目录名」（必填，SS:358） | 填表 | — | — | 页面手工写入 |
| 34 | P-V6 | 「创建」 | 提交 | `POST /v1/project-resources/mkdir`（QW:161-165） | 成功：表单收起、目录刷新；失败：目录栏内红字（服务端消息或「内容操作失败」）+ 全局失败提示 | 页面手工写入 |
| 35 | P-V6 | 「上传内容」（文件选择，仅 `resources` 目录内） | 选文件 | `POST /v1/project-resources/upload`（base64，上限 8 MB，QW:145-160） | 成功：刷新目录并打开该文件；失败同 34 | 页面手工写入 |
| 36 | P-V6 | 把文件拖进窗口（仅桌面，仅 `resources` 目录内且没有搜索词，SS:345） | 拖拽 | 打开「确认导入文件」弹窗 | 不合规时显示校验文案 | 页面手工写入 |
| 37 | P-V12 | 「确认导入」/「正在导入…」（FDR:39） | 点击 | 同 35 的上传 | 成功：弹窗关闭；失败：「文件尚未导入，请检查连接、目录权限和文件内容后重试。」 | 页面手工写入 |
| 38 | P-V12 | 「取消」 | 点击 | 关闭弹窗 | — | 页面手工写入 |
| 39 | P-V6 | 「回收当前目录」（SS:355） | 点击 | `POST /v1/project-resources/trash`（带 etag，无二次确认） | 成功：出现「本次会话可撤销 {名称} 恢复」条，回到上级目录 | 页面手工写入 |
| 40 | P-V6/7 | 目录面包屑：「{项目标题}」「/ {目录段}」（SS:356） | 点击 | 纯导航（改 `path`） | — | 导航 |
| 41 | P-V6/7 | 目录条目（「文件 / 目录 / 分类」+ 名称 +「N B」/「项目 Git」/「未启用」，SS:361） | 点击 | 文件：加 `doc=`；目录：改 `path=` | 阅读区显示正文 | 只读浏览 |
| 42 | P-V6 | 每个条目旁的「回收」（aria「回收 {名称}」） | 点击 | `POST /v1/project-resources/trash` | 同 39 | 页面手工写入 |
| 43 | P-V6 | 「恢复」（SS:359） | 点击 | `POST /v1/project-resources/restore` | 成功：撤销条消失、目录刷新 | 页面手工写入 |
| 44 | P-V9 | 搜索结果条目（名称 + 摘要 + 原始 ref） | 点击 | 纯导航到所在目录并打开该文档 | — | 只读浏览 |
| 45 | P-V6 | 「编辑」（仅 `notes/`、`resources/` 下的非二进制、未截断文件，SS:363） | 点击 | 进入编辑态 | 正文变成文本域 | 页面手工写入 |
| 46 | P-V6 | 文本域「内容正文」 | 填表 | — | — | 页面手工写入 |
| 47 | P-V6 | 「保存」 | 点击 | `POST /v1/project-resources/write`（带 etag） | 成功：退出编辑态并刷新，无提示文字；失败同 34 | 页面手工写入 |
| 48 | P-V6 | 「取消」 | 点击 | 放弃草稿 | — | 页面手工写入 |
| 49 | P-V6 | 字段「移动 / 归档到」（占位为当前路径） | 填表 | — | — | 页面手工写入 |
| 50 | P-V6 | 「移动」 | 提交 | `POST /v1/project-resources/move` | 成功：跳到新位置；失败同 34 | 页面手工写入 |
| 51 | P-V8 | 折叠标题「长期文档保存规则」（SS:249） | 点击 | 展开 | — | 只读浏览 |
| 52 | P-V8 | 复选框「启用长期文档分类」（SS:252） | 勾选 | 改本地草稿 | 按钮变「保存规则」 | 页面手工写入 |
| 53 | P-V8 | 六类各一个启用复选框：「产品」「设计」「决策」「调研」「运行手册」「参考」（SS:253） | 勾选 | 改本地草稿 | — | 页面手工写入 |
| 54 | P-V8 | 六类各一个下拉「{类}保存位置」：「项目内置内容」/「项目 Git」 | 选择 | 改本地草稿 | — | 页面手工写入 |
| 55 | P-V8 | 「保存规则」/「正在保存…」/「规则已保存」 | 点击 | `POST /v1/project-documents/policy`（带 `expected_revision`） | 成功：按钮回到「规则已保存」并刷新目录；失败：红字或「保存失败」 | 页面手工写入 |
| 56 | P-V11 | 候选条目（状态 + 标题 +「Task #id · {类}」，SS:391） | 点击 | 导航加 `promotion=`，触发详情读取 | — | 只读浏览 |
| 57 | P-V11 | 「加载更多」/「正在加载…」 | 点击 | 下一页 `GET /v1/project-knowledge/promotions` | — | 只读浏览 |
| 58 | P-V11 | 「批准并沉淀」（SS:392，无二次确认） | 点击 | `POST /v1/project-knowledge/decision`（`decision: approve`） | 成功：状态文字变为「等待写入 Git」或「已沉淀」，并出现「等待 Agent 写入 Git」或「已写入长期文档，来源引用随正文保留。」；失败：红字或「审核操作失败」 | 页面手工写入 |
| 59 | P-V11 | 「拒绝候选」 | 点击 | 同上（`decision: reject`） | 状态变「已拒绝」 | 页面手工写入 |
| 60 | P-V13 | 「重新载入」（FP:148） | 点击 | 重新查询项目对象页 | — | 只读浏览 |
| 61 | P-V13 | 「重新读取」（项目不存在页，SS:400） | 点击 | 纯导航 → `/cockpit?v=projects` | — | 导航 |
| 62 | P-V14 | 折叠标题「查看项目信息与资料」（MP:16） | 点击 | 展开后才发请求 | — | 只读浏览 |
| 63 | P-V14 | 「← 返回上一级资料」 | 点击 | 本地改目录 | — | 只读浏览 |
| 64 | P-V14 | 资料条目按钮（目录名后带「 /」） | 点击 | 进入目录或读取正文 | 引用不属于本项目时「资料引用不属于当前项目，请重新读取。」 | 只读浏览 |
| 65 | P-V14 | 「重新读取」（项目信息、目录、正文各一个） | 点击 | 重新查询 | — | 只读浏览 |
| 66 | 手机「审阅」 | 下拉「审阅类型」：「精确更新」「资料保存」「团队草案」（MR:166-169） | 选择 | 纯导航 `/m/review?kind=` | — | 导航 |
| 67 | P-V15 | 下拉「项目」（首项「选择项目」） | 选择 | 纯导航加 `project=` | — | 导航 |
| 68 | P-V15 | 「更多项目」 | 点击 | 项目索引下一页 | — | 只读浏览 |
| 69 | P-V15 | 「预览资料」 | 点击 | 导航加 `promotion=` | — | 只读浏览 |
| 70 | P-V15 | 「更多资料」 | 点击 | 下一页 | — | 只读浏览 |
| 71 | P-V15 | 「← 返回待保存资料」 | 点击 | 纯导航 | — | 导航 |
| 72 | P-V15 | 「批准保存」（没有正文时禁用） | 点击 | 打开确认区「确认批准当前预览版本？」 | — | 页面手工写入 |
| 73 | P-V15 | 「拒绝保存」 | 点击 | 打开确认区「确认拒绝当前版本？」 | — | 页面手工写入 |
| 74 | P-V15 | 「确认」 | 点击 | `POST /v1/project-knowledge/decision` | 「资料已收到保存回执。」/「这份资料已拒绝。」/「审阅已记录；是否已应用以保存回执为准。」；失败「资料审阅没有保存。」 | 页面手工写入 |
| 75 | P-V15 | 「取消」 | 点击 | 关闭确认区 | — | 页面手工写入 |
| 76 | P-V15 | 折叠「保存回执」（原始 JSON） | 点击 | 展开 | — | 只读浏览 |
| 77 | P-V15 | 「重新读取」（MR:20） | 点击 | 重新查询 | — | 只读浏览 |

---

### 二、工作

#### F1 视图表（工作）

| # | 视图（可见标题） | 层级 | 路由参数 | 组件 文件:行 | 版式 | 展示的数据（query → HTTP） | 空状态 / 等待 / 失败文案（原文） | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| W-V1 | 「工作」（看板；五列「待办 / 就绪 / 进行中 / 阻塞 / 完成」） | 二级「看板」 | `v=work`、`project`（空 / `none` / slug）、`q`、`task` | WS:198-239，列查询 TB:8-33 | F6BoardTaskObject | 每列 `workApi.column` → `GET /v1/work/board?status=&limit=20&level=root[&project][&query][&cursor]`（QW:53-71）；项目选项【项目索引】（WS:51-58） | 列内「正在读取本列…」「本列暂不可达。」；全部列未返回时为版式等待态；没有「看板为空」的专门文案 | ✓/✓/✓ |
| W-V2 | 「新建完整任务 · {项目名或无项目}」 | 看板主区顶部的内嵌表单 | 无（本地状态） | WS:135-159，自动驾驶选择 WS:106-132 | — | 选「自动驾驶」时：`agentQueries.dispatch` → `GET /v1/work/dispatch`；`agentQueries.autopilotSetup` → `GET /api/setup` | 「正在查看你的机器…」；没有托管中的电脑时「自动驾驶 · 还没有正在托管的电脑」「自动驾驶任务由开启了托管的电脑领取。在跑 Agent 的电脑上打开 OC 应用，到「自动化 → 执行」开启托管 →」「也可以先创建，任务会等有电脑开始托管后被领走。」 | ✓/✓/✓ |
| W-V3 | 「完整任务 · #{id}」 | 详情分栏（`detailPresentation: split`） | `task=` | WS:163-176，挂载 WS:237 | F6 的 detail 槽 | `workQueries.task` → `GET /v1/work/task?task_id=` | 未选「完整任务」「选择一件任务」「看板只展示完整任务；进入依赖图后再处理具体 Task。」；读取失败「这件任务无法读取」「请检查任务是否仍然存在。」；无说明「这件任务还没有补充目标说明。」 | ✓/✓/✓ |
| W-V4 | 任务卡片右键菜单（aria「任务操作」） | 右键菜单 | — | WS:187-189 | — | — | — | ✓/✓/未核实（触屏长按） |
| W-V5 | 「依赖图」 | 二级「依赖图」 | `v=work&work_view=dag`、`task`、`sel`、`project`、`q` | WS:279-299，画布 TD:16-108 | F7GraphObjectDetail | `workQueries.dag` → `GET /v1/work/dag?task_id=&limit=100`（QW:73-77） | 「从看板选择一件工作」「依赖图展示一件完整工作的上下游执行关系，无论它是否属于某个项目。」「正在读取完整依赖图…」「这件工作的依赖图未能完整读取」「请核实 Task 编号。」「图形引擎未载入；下方节点索引仍可操作。」「正在绘制任务依赖关系…」 | ✓/✓/✓ |
| W-V6 | 「执行 TASK #{id}」（根节点加「 · 最终集成」） | 详情分栏（常驻，`detailPersistent`） | `sel=` | WS:264-277 | F7 的 detail 槽 | 来自 dag 的卡片数据 | 未选「执行 TASK」「选择一个执行节点」「这里查看依赖、协作材料，以及 Agent 的领取、进展和问答。」；「没有执行说明。」「没有依赖」「连接上游 Task 后，执行前会自动汇入它的“执行发现”。」 | ✓/✓/✓ |
| W-V7 | 「协作材料」「随执行自动流转」（六份：事项说明、任务约定、上游交接、续做笔记、执行发现、验收证据） | W-V6 内的面板 | — | WS:259-262 | — | `workQueries.context` → `GET /v1/work/context?task_id=&limit=262144` | 「正在读取 Task 协作材料…」「协作材料不可达」「等待产生」「这份材料会在相关执行阶段自动产生。」「内容已按读取预算截断。」 | ✓/✓/✓ |
| W-V8 | 「AGENT 执行」 | W-V6 内的面板 | — | LP:66-127 | — | `workQueries.lease` → `GET /v1/work/lease?task_id=&limit=100`（有人持有时每 10 秒兜底轮询） | 「未被领取」「正在读取执行记录…」「执行记录不可达」「还没有进展汇报」；未领取时「尚未被任何 Agent 领取。」后接四种之一：「Task 就绪后，在线的自动驾驶机器会在几秒内领走并开工。」「Task 就绪后，服务这个项目的 Agent 会来领取。」「Task 就绪后，已接入的 Agent 会来领取。」「在你的 Agent 里说“去做 OC 的 Task #{id}”，它就会领取这个 Task。」 | ✓/✓/✓ |
| W-V9 | 「确认停止」（正文「停止这次执行？」） | 弹窗 | — | LP:58-62 | — | — | 「租约立即结束，Task 会被标记为阻塞；Agent 在下一次调用 OC 时停下。之后可以把 Task 移回待办，让 Agent 重新领取。」 | ✓/✓/✓ |
| W-V10 | 「项目自动化」（正文标题「{项目} 如何持续运行」） | 页内第三个视图页签「自动化」，只在筛选了具体项目时出现（WS:68） | `v=work&work_view=automation&project={slug}` | WS:304-343 | F2ObjectWorkspace | `spaceQueries.resourceBody(slug, project://{slug}/context/resources/automation.md)` → `GET /v1/project-resources/read`；`agentQueries.projectDispatch` → `GET /v1/work/dispatch?project=` | 「正在读取项目定义…」「尚未定义。这里先用普通项目文本描述触发条件、动作、验收与人工介入，不引入新的自动化模型。」 | ✓/✓/✗ |
| W-V11 | 「任务派发」 | W-V10 的详情栏 | 同上 | WS:341 | F2 的 detail 槽 | 同上 dispatch：「等待领取 N 个 Task」「正在进行 N 个 Task」 | 「正在读取派发状态…」「派发状态暂不可达。」；状态「本项目已暂停派发」「正在接受领取」「全局派发已暂停」 | ✓/✓/✗ |
| W-V12 | 手机：「工作」（分组「等你回答」「进行中」） | 手机一级页签 | `/m/work` | MW:30-55 | — | `mobileNextQueries.work` → `GET /v1/work/dispatch` 的 `held`，再按根任务读 `GET /v1/work/dag?task_id=&limit=100`（`query/views/mobile-next.ts:8,62`） | 「Agent 正在做的任务，和它们等你回答的问题。」「正在读取进行中的任务…」「进行中的任务暂时读取不到。」「部分数据暂时读取不到，列表可能不完整。」「现在没有 Agent 在做的任务」/「暂时无法确认进行中的任务」「Agent 领取任务后，它的进展和等你回答的问题会出现在这里。」 | ✗/✗/✓ |
| W-V13 | 手机：任务详情（标题为任务名；分节「执行进展」「材料和证据」；内嵌「停止这次执行？」确认区） | 手机二级 | `/m/work?task={id}` | MT:17-94 | — | `workQueries.task`、`lease`、`context`（同桌面三条路径） | 「正在读取任务…」「任务暂时无法读取。」「没有补充说明。」「当前没有 Agent 持有这项任务。」「还没有进展汇报。」「这项任务由 Agent 提交执行发现并通过验收后完成，不由手机代为确认。」「任务链接无效」 | ✗/✗/✓ |

#### F2 交互控件表（工作）

| # | 视图 | 控件（原文） | 交互方式 | 触发的行为 | 成功 / 失败反馈 | 类别 |
|---|---|---|---|---|---|---|
| 1 | W-V1/5/10 页头 | 下拉「项目」：「全部项目」「无项目」+ 每个项目标题（WS:72-84） | 选择 | 纯导航（改 `project`；在自动化视图选回「全部 / 无项目」会回到看板） | 页头副标题变为所选范围 | 导航 |
| 2 | W-V1 页头 | 「＋ 新建任务」（WS:222） | 点击 | 展开 / 收起新建表单 | — | 页面手工写入 |
| 3 | W-V1 | 命令面板里的「新建任务」（`work.new-task`，WS:214-217；面板由顶栏「前往 ⌘K / Ctrl K」打开） | 快捷键 / 命令 | 展开新建表单 | — | 页面手工写入 |
| 4 | W-V1 页头 | 「等我处理的」（MA，渲染于 WS:93） | 点击（复制） | 见 F3 | 浮层 + 句子 | 交给 Agent |
| 5 | W-V1 页头 | 「规划」 | 同上 | 同上 | 同上 | 交给 Agent |
| 6 | W-V1 页头 | 「整理」 | 同上 | 同上 | 同上 | 交给 Agent |
| 7 | W-V1/3/6 | 「收起」（MA:43） | 点击 | 关闭复制确认 | — | 交给 Agent |
| 8 | W-V1/5/10 | 视图页签「看板」（WS:66） | 点击 | 纯导航 | — | 导航 |
| 9 | 同上 | 视图页签「依赖图」（WS:67） | 点击 | 纯导航 → `work_view=dag`（带当前 task） | — | 导航 |
| 10 | 同上 | 视图页签「自动化」（WS:68，仅筛选了具体项目时） | 点击 | 纯导航 → `work_view=automation` | — | 导航 |
| 11 | W-V1 | 搜索框「查找任务」，占位「任务目标」（WS:224） | 输入 | 每敲一个字导航一次（改 `q`），五列重新查询 | — | 只读浏览 |
| 12 | W-V1 | 「刷新」 | 点击 | 五列各自重新查询 | — | 只读浏览 |
| 13 | W-V2 | 字段「标题」（必填，最长 200） | 填表 | — | — | 页面手工写入 |
| 14 | W-V2 | 下拉「所属项目」（首项「无项目」） | 选择 | — | — | 页面手工写入 |
| 15 | W-V2 | 文本域「任务目标」，占位「要完成什么，最终交付什么结果」 | 填表 | — | — | 页面手工写入 |
| 16 | W-V2 | 下拉「推进方式」：「我来推进」「交给 Agent（它来领取）」「自动驾驶（在你的机器上持续执行到通过）」 | 选择 | 决定 `execution_mode` / `unattended` | 选后两项会多出说明区 | 页面手工写入 |
| 17 | W-V2 | 文本域「完成标准」（必填，「每行一条，Agent 会据此提交验收证据」） | 填表 | — | — | 页面手工写入 |
| 18 | W-V2 | 文本域「执行补充」（「可选，写入本 Task 的执行约定」，占位「边界、注意事项或验证方式」） | 填表 | — | — | 页面手工写入 |
| 19 | W-V2 | 下拉「在哪台机器上」（首项「任意在线的机器」，WS:123-126） | 选择 | — | — | 页面手工写入 |
| 20 | W-V2 | 下拉「用哪个 Agent」（首项「任意就绪的 Agent」，WS:127-130） | 选择 | — | — | 页面手工写入 |
| 21 | W-V2 | 链接「到「自动化 → 执行」开启托管 →」（WS:119，普通 `<a href>`） | 点击 | 整页跳转 `/cockpit?v=automation&automation_view=running` | — | 导航 |
| 22 | W-V2 | 「创建 Task」/「正在创建…」（WS:158） | 提交 | `POST /v1/work/tasks`（`query/views/project-tasks.ts:210-222`，带幂等键） | 成功：表单收起、看板刷新，无提示文字；失败：红字（服务端消息或「写入失败」，WS:226）+ 全局失败提示 | 页面手工写入 |
| 23 | W-V2 | 「取消」 | 点击 | 收起表单 | — | 页面手工写入 |
| 24 | W-V1 | 任务卡片（「任务 #id · {项目}」+ 标题 +「N 个执行 Task」，WS:190-194） | 点击 | 导航加 `task=`，读 `GET /v1/work/task` | 右侧分栏出现详情 | 只读浏览 |
| 25 | W-V4 | 右键菜单「打开任务」 | 右键 | 同 24 | — | 只读浏览 |
| 26 | W-V4 | 右键菜单「查看依赖图」 | 右键 | 纯导航 → 依赖图 | — | 导航 |
| 27 | W-V1 | 「加载本列更多」/「正在加载…」（WS:234） | 点击 | 该列下一页 | 列头计数「N / 总数」更新 | 只读浏览 |
| 28 | W-V3 | 「讲讲结果」（行内，WS:171） | 点击（复制） | 见 F3 | 按钮下方一行显示句子 | 交给 Agent |
| 29 | W-V3 | 「进入依赖图 · N 个 Task →」（WS:172） | 点击 | 纯导航 | — | 导航 |
| 30 | W-V3 | 「所属项目」里的项目名按钮（WS:173） | 点击 | 纯导航 → `/cockpit?v=projects&obj=project:{slug}` | — | 导航 |
| 31–34 | W-V3「整件事 / 推进状态」 | 四个按钮「待办」（自动任务且已阻塞时显示「重新执行」）「进行中」「阻塞」「完成」（WS:174；自动任务的「完成」禁用） | 点击 | `POST /v1/work/tasks/move`（带 `expected_revision`） | 成功：看板与空间查询刷新，无提示文字；失败：看板顶部红字 | 页面手工写入 |
| 35 | W-V3 | 「关闭详情」（FP:58） | 点击 | 从地址里去掉 `task` | 分栏关闭 | 导航 |
| 36 | W-V5 | 返回箭头（aria「返回看板」，WS:292） | 点击 | 纯导航 → 看板并选中根任务 | — | 导航 |
| 37 | W-V5 | 字段「任务编号」，占位「例如 305」（WS:295） | 填表 | — | — | 导航 |
| 38 | W-V5 | 「打开依赖图」 | 提交 | 纯导航（改 `task`） | — | 导航 |
| 39 | W-V5 | 图上的节点 | 点击 | 导航加 `sel=` | 右侧显示该 Task | 只读浏览 |
| 40 | W-V5 | 「定位当前」（TD:99） | 点击 | 画布居中到选中节点 | — | 只读浏览 |
| 41 | W-V5 | 「查看全图」（TD:100） | 点击 | 画布缩放到全图 | — | 只读浏览 |
| 42 | W-V5 | 折叠「键盘可用 Task 索引 · N」及其中每个 Task 按钮（TD:104-106） | 点击 | 同 39 | — | 只读浏览 |
| 43 | W-V5 | 画布拖动 / 滚轮缩放（代码只设了缩放上下限，交互用图形库默认值，未核实） | 拖拽 | 本地视图 | — | 只读浏览 |
| 44 | W-V6 | 「讲讲结果」（行内，WS:268） | 点击（复制） | 见 F3 | 同 28 | 交给 Agent |
| 45–48 | W-V6 | 四个状态按钮「待办 / 重新执行」「进行中」「阻塞」「完成」（WS:271） | 点击 | `POST /v1/work/tasks/move` | 成功：看板与依赖图刷新，无提示文字；失败时依赖图页没有显示错误的位置（WS:291 的 mutation 没有渲染 error），只有全局失败提示 | 页面手工写入 |
| 49 | W-V6 | 「归档」（无二次确认） | 点击 | `POST /v1/work/tasks/archive` | 同上 | 页面手工写入 |
| 50 | W-V6「上游协作」 | 每个依赖旁的「×」（aria「移除 Task {id} 依赖」） | 点击 | `POST /v1/work/dependencies/remove` | 同上 | 页面手工写入 |
| 51 | W-V6 | 输入框（aria「上游 Task 编号」，占位「Task 编号」） | 填表 | — | — | 页面手工写入 |
| 52 | W-V6 | 「添加上游」 | 提交 | `POST /v1/work/dependencies/add` | 同上 | 页面手工写入 |
| 53 | W-V7 | 六份材料各一个折叠项 | 点击 | 展开正文 | — | 只读浏览 |
| 54 | W-V8「Agent 在等你回答」 | 问题的选项按钮（LP:36） | 点击 | 把选项填入回答框 | — | 页面手工写入 |
| 55 | W-V8 | 文本域「你的回答」（最长 4000） | 填表 | — | — | 页面手工写入 |
| 56 | W-V8 | 「发送回答」 | 提交 | `POST /v1/work/lease/answer`（QD:70-77） | 成功：面板刷新；失败：红字或「操作未完成」（LP:118） | 页面手工写入 |
| 57 | W-V8 | 「暂停」/「继续」（LP:49-50） | 点击 | `POST /v1/work/lease/control`（`action: pause|resume`，带 `expected_control_revision`） | 成功后显示「已要求暂停」，以及「Agent 已收到最新指令。」/「最新指令会在 Agent 下一次调用 OC 时送达。」/「自动驾驶几秒内会把最新指令交给会话。」 | 页面手工写入 |
| 58 | W-V8 | 「改方向」 | 点击 | 展开方向表单 | — | 页面手工写入 |
| 59 | W-V8 | 文本域「新的方向」（「Agent 下一次调用 OC 时收到，并一直有效到下一次改方向」，最长 1000） | 填表 | — | — | 页面手工写入 |
| 60 | W-V8 | 「发送方向」 | 提交 | `POST /v1/work/lease/control`（`action: steer` + `note`） | 显示「当前方向：…」 | 页面手工写入 |
| 61 | W-V8 | 「取消」（方向表单） | 点击 | 收起 | — | 页面手工写入 |
| 62 | W-V8 | 「停止」 | 点击 | 打开确认弹窗 | — | 页面手工写入 |
| 63 | W-V9 | 「确认停止」 | 点击 | `POST /v1/work/lease/control`（`action: stop`） | 面板回到「未被领取」，时间线多一条「被停止」 | 页面手工写入 |
| 64 | W-V9 | 「取消」 | 点击 | 关闭弹窗 | — | 页面手工写入 |
| 65 | W-V8 | 折叠「进展时间线 · N 条」 | 点击 | 展开 | — | 只读浏览 |
| 66 | W-V8 | 折叠「之前的领取 · N 次」 | 点击 | 展开 | — | 只读浏览 |
| 67 | W-V10 | 「编辑说明」/「创建说明」（WS:333） | 点击 | 进入编辑态 | — | 页面手工写入 |
| 68 | W-V10 | 文本域（aria「自动化说明」） | 填表 | — | — | 页面手工写入 |
| 69 | W-V10 | 「保存项目定义」 | 点击 | `POST /v1/project-resources/write`（写 `resources/automation.md`） | 成功：退出编辑态；失败：红字或「自动化说明保存失败」 | 页面手工写入 |
| 70 | W-V10 | 「取消」 | 点击 | 放弃草稿 | — | 页面手工写入 |
| 71 | W-V11 | 「暂停本项目派发」/「恢复本项目派发」（WS:341） | 点击 | `POST /v1/work/dispatch/pause`（`{paused, project}`） | 状态文字变化；失败：红字或「派发状态未能更新」 | 页面手工写入 |
| 72 | W-V11 | 「查看本项目的执行情况」 | 点击 | 纯导航 → `/cockpit?v=automation&automation_view=running&project=` | — | 导航 |
| 73 | 各视图页脚 | 折叠「数据来源」 | 点击 | 展开 | — | 只读浏览 |
| 74 | 手机 | 底部导航「工作」（与「等你」「审阅」「Agent」并列，`MobileNextApplication.tsx:36`） | 点击 | 纯导航 `/m/work` | — | 导航 |
| 75 | W-V12 | 任务卡上的链接「去回答问题」/「查看任务」（MW:23-26） | 点击 | 纯导航 `/m/work?task=` | — | 导航 |
| 76 | W-V12 | 「重新读取」 | 点击 | 重新查询 | — | 只读浏览 |
| 77 | W-V13 | 「← 返回工作」（MT:40） | 点击 | 纯导航 | — | 导航 |
| 78 | W-V13 | 「标记完成」（仅人工推进且未完成的任务，MT:48） | 点击 | `POST /v1/work/tasks/move`（`status: done`） | 「已收到任务状态回执。」；失败「操作没有保存，请重试。」 | 页面手工写入 |
| 79 | W-V13 | 问题的选项按钮 | 点击 | 填入回答框 | — | 页面手工写入 |
| 80 | W-V13 | 文本域「你的回答」 | 填表 | — | — | 页面手工写入 |
| 81 | W-V13 | 「发送回答」/「正在保存…」 | 提交 | `POST /v1/work/lease/answer` | 「回答已保存，等待 Agent 继续。」 | 页面手工写入 |
| 82 | W-V13 | 「暂停」/「继续」 | 点击 | `POST /v1/work/lease/control` | 「控制指令已保存，执行情况以最新进展为准。」 | 页面手工写入 |
| 83 | W-V13 | 「改方向」 | 点击 | 展开表单 | — | 页面手工写入 |
| 84 | W-V13 | 文本域「新的方向」 | 填表 | — | — | 页面手工写入 |
| 85 | W-V13 | 「发送方向」 | 提交 | `POST /v1/work/lease/control`（steer） | 同 82 | 页面手工写入 |
| 86 | W-V13 | 「取消」（方向表单） | 点击 | 收起 | — | 页面手工写入 |
| 87 | W-V13 | 「停止」 | 点击 | 展开确认区「停止这次执行？」「租约会结束，任务转为阻塞；Agent 按已有控制协议停下。不会删除项目或执行证据。」 | — | 页面手工写入 |
| 88 | W-V13 | 「确认停止」 | 点击 | `POST /v1/work/lease/control`（stop） | 同 82 | 页面手工写入 |
| 89 | W-V13 | 「取消」（确认区） | 点击 | 收起 | — | 页面手工写入 |
| 90 | W-V13 | 材料折叠项（只列已有内容的） | 点击 | 展开 | — | 只读浏览 |
| 91 | W-V13 | 「重新读取」（任务、执行进展、材料各一个） | 点击 | 重新查询 | — | 只读浏览 |
| 92 | W-V13 | 「返回工作」（「任务链接无效」页，MW:40） | 点击 | 纯导航 | — | 导航 |

---

### 三、团队

入口 `surfaces/operations/operations-surface.tsx:7-11` → `team-surface.tsx:15-38` 按 `surfaceId` 分发。整个团队区共用一个未读点，进入即清除（TSf:21，`POST /v1/automation/seen`，仅在有未读时发）。

#### F1 视图表（团队）

| # | 视图（可见标题） | 层级 | 路由参数 | 组件 文件:行 | 版式 | 展示的数据（query → HTTP） | 空状态 / 等待 / 失败文案（原文） | 桌面/网页/手机 |
|---|---|---|---|---|---|---|---|---|
| T-V1 | 「团队能力系统」— 角色与能力（选中团队根：五格读数「Role / Skill / MCP / Tool / 待处理」+ 团队概况） | 二级「角色与能力」 | `v=team`、`q`、`team_node` | TP:140-195，读数 TP:15-26，概况 TP:123-138 | F4HierarchyBrowser（secondary = Role 目录树） | 【空间页】；`operationsQueries.teamTree` → `GET /v1/team/tree`（`query/views/team-tree.ts:65-73`） | 「正在读取 Team Role 目录」「Team Role 目录不可达」「当前授权目录中没有 Team 子树」「不会用其他运行根或静态目录伪造成团队关系。」「所选引用不属于当前授权 generation」「旧 pin 不会被名称或静态 ref 替换；请明确选择当前版本。」「未声明路由描述。」 | ✓/✓/✗ |
| T-V2 | Role 概况（页签「概况」） | 三级页签（选中某个 Role 后出现） | `team_node={id}` | TP:123-138 | 同上 | 同上 | 「未声明路由描述。」 | ✓/✓/✗ |
| T-V3 | Role 的「Skills N」 | 三级页签 | `team_view=skills`、`team_item` | TP:102-121、成员详情 TP:90-100 | 同上 | 同上（成员来自 team tree） | 「当前范围没有声明 Skill。」「没有可显示的详情」「切换 Role 或其他分区继续浏览。」「未声明能力说明。」「当前目录仅披露 metadata，未签收流程正文；不会回退静态说明。」「Role Map 未携带流程正文。」 | ✓/✓/✗ |
| T-V4 | Role 的「MCP N」 | 三级页签 | `team_view=mcp` | 同上 | 同上 | 同上 | 「当前范围没有声明 MCP。」 | ✓/✓/✗ |
| T-V5 | Role 的「Tools N」 | 三级页签 | `team_view=tools` | 同上，参数表 CD:126-139 | 同上 | 同上 | 「当前范围没有声明 Tool。」「无需参数。调用时传入空对象即可。」「未声明额外参数说明。」 | ✓/✓/✗ |
| T-V6 | 能力建设（标题「告诉团队，你希望它接下来会什么」+ 三列「需要你处理 / 进行中 / 已结束」+「来源与工具」） | 二级「能力建设」 | `v=team&team_area=build` | TOp:40-232 外壳，TA:151-183 | F5DenseOperations（经 `OperationShell`，TSh:37-41） | 【空间页】；`acquisitionApi.sources` → `GET /v1/team/ops/acquisition-sources`；`list` → `GET /v1/team/ops/acquisitions` | 「当前没有记录」「正在保存目标并准备下一步…」 | ✓/✓/✗ |
| T-V7 | 建设记录（标题为记录标题；进度条「检查现状 / 准备方案 / 验证效果 / 审核 / 生效确认」） | 三级（同一路由加参数） | `team_task={id}` | TA:126-144 | 同上 | `acquisitionApi.get` → `GET /v1/team/ops/acquisition?task_id=`（助手在排队或运行时每 2 秒兜底轮询）；内嵌 `ProviderSurface`（`surfaces/agent/provider-surface.tsx:7-31`）→ `GET /v1/resident/providers`、`GET /v1/resident/connections?limit=500` | 「正在读取能力建设…」「正在检查现有能力与历史记录」「结果会直接出现在这里；无需先选择 Provider 或填写接入参数。」「准备工作已经开始」「团队助手正在读取 TeamOps。你可以继续补充要求，离开页面不会停止本次执行。」「等待在目标 Hand 完成代表任务验证。」「没有匹配的 Skill。」「尚未连接外部 Agent」 | ✓/✓/✗ |
| T-V8 | 「确认建设审核」 | 弹窗 | — | TA:115-120 | — | — | 「确认批准这份明确改动？」/「说明需要怎样修订」 | ✓/✓/✗ |
| T-V9 | 「已有能力优化 · SkillOpt」（内含「能力构建流水线」「01 · 导入评测证据」「02 · 发起受限优化」「证据账本」） | 折叠面板（在 T-V6 页面底部，默认收起） | 同 T-V6 | TOp:105-229 | — | 【空间页】里的 `team.portal.ops`（来自 `GET /v1/team/ops/overview`） | 「当前身份没有 Team Operations 投影；能力目录仍可正常浏览。」 | ✓/✓/✗ |
| T-V10 | 治理（标题「从候选判断到声明治理」；四栏「机器候选」「人工审核」「结构体检」「版本与回滚」） | 二级「治理」 | `v=team&team_area=governance` | TOp:283-467 | F5DenseOperations | 【空间页】（drafts、ops.runs、health） | 「没有待送审候选。」「没有待审核 Draft。」「体检无异常。」 | ✓/✓/✗ |
| T-V11 | 「确认团队治理动作」 | 弹窗 | — | TOp:338-362 | — | 批准时显示四个摘要值（精确 Graph 审查、业务对象、发布请求、变更摘要） | — | ✓/✓/✗ |
| T-V12 | 「版本与回滚」（治理第四栏） | 治理页内的分区 | 同 T-V10 | TV:46-113 | — | `graphStatus` → `GET /v1/graph/status`（每 5 秒兜底轮询，404 视为未启用）；`graphHistory` → `GET /v1/graph/history?limit=50`；`graphDiff` → `GET /v1/graph/diff?from=&to=` | 「正在读取 Team 版本…」「当前为静态 Team（未启用 managed graph），版本由代码发布管理。」「正在读取版本记录…」「还没有版本记录。」「r{a} → r{b} 没有定义变化。」 | ✓/✓/✗ |
| T-V13 | 「确认回滚 Team 图」 | 弹窗 | — | TV:76-88 | — | — | 「回滚是一次新的受治理提交：锁定区与屏障照常生效；Founder 确认后自动发布，Agent 只会得到提案。」 | ✓/✓/✗ |
| T-V14 | 能力优化（标题「能力优化任务」；折叠「固定已审证据优化 · SkillOpt」含「学习任务 · N」「创建固定证据每日优化」「运行记录」） | 二级「能力优化」 | `v=team&team_area=learning` | TOp:486-682 | F5DenseOperations | 【空间页】里的 `ops.routines / runs / tasksets / providers` | 「当前身份没有 Team Operations 投影。」「还没有后台学习任务。」「当前部署环境没有可用的系统 cron，不能创建或恢复任务。」 | ✓/✓/✗ |
| T-V15 | 「确认团队任务动作」 | 弹窗 | — | TOp:543-554 | — | — | — | ✓/✓/✗ |
| T-V16 | 团队对象 · Role（标题为角色名） | 对象页（离开二级页面的独立路由） | `v=team&obj=role:{name}` | TO:30-34、外壳 TO:92-109 | F2ObjectWorkspace（detail =「声明事实」） | `spaceQueries.resource("role", id)` → `GET /v1/projects`、`/v1/team/roster`、`/v1/team/resources`、`/v1/team/drafts`、`/v1/team/ops/overview`（QA:73-80） | 「对象不存在或不可见」「当前 Team 门户与 Runtime Role Map 都没有这个对象。」「对象尚未声明用于路由的 description。」「当前没有已知缺口」「没有绑定」 | ✓/✓/✗ |
| T-V17 | 团队对象 · Resource | 对象页 | `v=team&obj=team-resource:{name}` | TO:36-41 | F2ObjectWorkspace | 同上 | 「没有消费者」「没有声明支撑后端」「没有任何 Role 使用这项资源。」 | ✓/✓/✗ |
| T-V18 | 团队对象 · Skill / Tool（`CapabilityObject`） | 对象页（**不可达**，见 F5-3） | `v=team&obj=skill:{name}` 或 `tool:{name}` | TO:62-90 | — | 需要的 `roleMap` 从未传入 | 实际显示的是「旧名称链接不选择 managed 节点」「请从当前授权 Team 目录选择准确 node / generation ref；不会回退静态 Role Map。」（TSf:32） | — |
| T-V19 | 团队区等待 / 失败页 | 状态页 | — | TSf:29-31、TSh:33-35 | 无（`oc-m8-state`） | — | 「正在组合团队工作面」「团队工作面没有载入」「团队声明没有到达」「不会用 Role 计数伪造资源门户。」 | ✓/✓/✗ |
| T-V20 | 手机：「审阅」→ 类型「团队草案」 | 手机子视图 | `/m/review?kind=team` | MR:128-158 | — | `operationsApi.drafts` → `GET /v1/team/drafts`（需 `team.govern`） | 「当前账号没有团队草案审核权限。」「正在读取团队草案…」「没有等待审阅的团队草案。」「当前草案已处理。」 | ✗/✗/✓ |

#### F2 交互控件表（团队）

团队区的写操作大多走 `useTeamAction`（TSh:70-84）：成功后在页面底部显示一行回执文字（TSh:43-68 拼出，如「批准已记录 · {回执号} · 精确 Graph 已提交；发布已进入 desired」「驳回已记录 · {id} · Team 声明未变更」，或「{动作标签} · {id}」），并在后台刷新【空间页】；失败显示红字，取不到消息时为「Authority 没有完成这次操作。」（TSh:23）。

| # | 视图 | 控件（原文） | 交互方式 | 触发的行为 | 成功 / 失败反馈 | 类别 |
|---|---|---|---|---|---|---|
| 1 | T-V1–T-V15 页头 | 「问问团队」（MA，渲染于 TSh:30） | 点击（复制） | 见 F3 | 浮层 + 句子 | 交给 Agent |
| 2 | 同上 | 「沉淀能力」 | 同上 | 同上 | 同上 | 交给 Agent |
| 3 | 同上 | 「收起」 | 点击 | 关闭复制确认 | — | 交给 Agent |
| 4–7 | 侧栏 | 二级导航「角色与能力」「能力建设」「治理」「能力优化」（`navigation.model.ts:33-36`） | 点击 | 纯导航 | — | 导航 |
| 8 | T-V1–5 | 搜索框「搜索 Role 或成员能力」，占位「Role、Skill、MCP、Tool…」（TP:182） | 输入 | 替换地址里的 `q`，本地过滤目录 | 右侧显示「N / M Roles」 | 只读浏览 |
| 9 | T-V1–5 | Role 路径面包屑按钮（TP:85） | 点击 | 纯导航（改 `team_node`） | — | 导航 |
| 10 | T-V1–5 | Role 目录树的行（标题 + ref +「N Role · nS · nM · nT」，TP:67-79） | 点击 / Enter | 纯导航（改 `team_node`，清 `team_item`） | — | 导航 |
| 11 | T-V1–5 | 树的展开 / 折叠与方向键 | 点击 / 快捷键 | 本地状态 | — | 只读浏览 |
| 12–15 | T-V2–5 | 分区页签「概况」「Skills N」「MCP N」「Tools N」（TP:173-178） | 点击 | 纯导航（改 `team_view`） | — | 导航 |
| 16 | T-V1/2 | 「子 Role · N」里的按钮（TP:132） | 点击 | 纯导航到子 Role | — | 导航 |
| 17 | T-V2 | 折叠「边界与完整说明」（TP:134） | 点击 | 展开说明正文 | — | 只读浏览 |
| 18 | T-V3–5 | 成员条目按钮（类型 + 名称 + 说明，TP:114-116） | 点击 | 导航加 `team_item=` | 右侧显示成员详情 | 只读浏览 |
| 19 | T-V3–5 | 折叠「事实来源与引用 · N」（TP:98） | 点击 | 展开原始 ref | — | 只读浏览 |
| 20 | T-V5 | 折叠「查看原始 JSON Schema」（CD:137） | 点击 | 展开 | — | 只读浏览 |
| 21 | 各视图页脚 | 折叠「数据来源」 | 点击 | 展开 | — | 只读浏览 |
| 22 | T-V1 | 「重试」（「Team Role 目录不可达」页，TP:166） | 点击 | 重新查询 | — | 只读浏览 |
| 23 | T-V1 | 「读取当前授权目录」（TP:168） | 点击 | 纯导航（清除选择参数） | — | 导航 |
| 24 | T-V19 | 「重新读取」（「团队工作面没有载入」，TSf:30） | 点击 | 重新查询 | — | 只读浏览 |
| 25 | T-V19 | 「重新读取」（「团队声明没有到达」，TSh:34） | 点击 | 重新查询 | — | 只读浏览 |
| 26 | T-V18 实际页面 | 「打开当前 Team」（TSf:32） | 点击 | 纯导航 → `/cockpit?v=team` | — | 导航 |
| 27 | T-V16/17 | 返回箭头（aria「返回 Role 目录」，TO:108） | 点击 | 纯导航（去掉 `obj`） | — | 导航 |
| 28 | T-V16 | 「在 Agent 中查看 →」（TO:33） | 点击 | 纯导航 → `/cockpit?v=agent&agent_view=connections&agent=hand:{hand}` | — | 导航 |
| 29 | T-V16 | 「打开所属项目 →」 | 点击 | 纯导航 → 项目对象页 | — | 导航 |
| 30 | T-V16 | 能力装备按钮「{名称} 打开 Skill 流程 →」/「{名称} 打开资源 →」 | 点击 | 纯导航（`obj=skill:{名称}` 或 `team-resource:{名称}`）；前者落到 T-V18 的报错页 | — | 导航 |
| 31 | T-V17 | 「使用它的 Role」按钮「{名称} 打开 Role →」（TO:40） | 点击 | 纯导航 `obj=role:` | — | 导航 |
| 32 | T-V17 | 「基础设施后端」按钮「{标题} {health} · {layer} →」 | 点击 | 纯导航 → `/cockpit?v=onboarding&system=infra&obj=infra:{name}` | — | 导航 |
| 33 | T-V16/17 | 「返回 Role 目录」（对象不存在页，TO:101） | 点击 | 纯导航 | — | 导航 |
| 34 | T-V18 | 「持有这个 Skill/Tool 的 Role」按钮（TO:78） | — | 不可达，不计入统计 | — | — |
| 35 | T-V6 | 文本域「建设目标」（必填，最长 4000，占位「例如：帮 Researcher 补上资料核验能力，优先使用已有工具。也可以直接粘贴一个仓库链接。」，TA:178） | 填表 | — | — | 页面手工写入 |
| 36 | T-V6 | 下拉「影响对象」（首项「团队通用或由助手判断」+ 各角色） | 选择 | — | — | 页面手工写入 |
| 37 | T-V6 | 「开始准备 →」 | 提交 | `POST /v1/team/ops/acquisitions`（`{brief, target_role, goal:"introduce", title}`） | 成功：绿字「建设目标已保存；可交给已授权 Agent 继续」并跳到记录页；失败红字 | 页面手工写入 |
| 38 | T-V6 | 三列里的记录按钮（标题 +「{阶段} · {待办动作}」，TA:148） | 点击 | 纯导航加 `team_task=` | — | 只读浏览 |
| 39 | T-V6 | 折叠「来源与工具」（TA:180） | 点击 | 展开来源、检查器、执行器的可用状态 | — | 只读浏览 |
| 40 | T-V6/7 | 「重新读取」（错误条，TA:175） | 点击 | 让全部建设查询失效重读 | — | 只读浏览 |
| 41 | T-V7 | 「← 能力建设」（TA:132） | 点击 | 纯导航（去掉 `team_task`） | — | 导航 |
| 42 | T-V7 | 「暂停推进」/「继续推进」 | 点击 | `POST /v1/team/ops/acquisition/control`（带 revision 与 controller_generation） | 「已暂停自动推进」/「已从最新结果继续」 | 页面手工写入 |
| 43 | T-V7 | 输入框（aria 与占位均为「查找包内 Skill」，组件多于 8 个时出现，TA:61） | 输入 | 本地过滤 | — | 只读浏览 |
| 44 | T-V7 | 「选择并固定」（每个组件一行，TA:49） | 点击 | `POST /v1/team/ops/acquisition/stage`（带 component_id） | 「{名称} 已固定」 | 页面手工写入 |
| 45 | T-V7 | 折叠「查看其余 N 个组件」 | 点击 | 展开 | — | 只读浏览 |
| 46 | T-V7 | 「运行适用检查」（TA:78） | 点击 | `POST /v1/team/ops/acquisition/check` | 「检查结果已保存」 | 页面手工写入 |
| 47 | T-V7 | 折叠「查看固定的来源文件」及每个文件「{path} · N bytes」 | 点击 | 展开预览 | — | 只读浏览 |
| 48 | T-V7 | 「读取并固定来源」/「重新读取来源」/「打开已有收集」（最后一种为禁用态，TA:80） | 点击 | `POST /v1/team/ops/acquisition/stage` | 「候选版本已固定」 | 页面手工写入 |
| 49 | T-V7 | 链接「查看原始来源 ↗」（仅 https） | 点击 | 新窗口打开外部地址 | — | 导航 |
| 50 | T-V7 | 折叠「搜索记录 · N」 | 点击 | 展开 | — | 只读浏览 |
| 51 | T-V7 | 折叠「继续查找或指定来源」 | 点击 | 展开两张表单 | — | 只读浏览 |
| 52 | T-V7 | 字段「搜索目标」（占位「描述要查找的能力」） | 填表 | — | — | 页面手工写入 |
| 53 | T-V7 | 「来源」复选框组（每个可搜索来源一个；未连接的加「 · 未连接」并禁用） | 勾选 | — | — | 页面手工写入 |
| 54 | T-V7 | 「继续搜索」 | 提交 | `POST /v1/team/ops/acquisition/search` | 「搜索记录已保存」 | 页面手工写入 |
| 55 | T-V7 | 字段「指定 HTTPS 链接」（占位「GitHub 仓库、SKILL.md 或公开资料」） | 填表 | — | — | 页面手工写入 |
| 56 | T-V7 | 「加入这条来源」 | 提交 | `POST /v1/team/ops/acquisition/import` | 「来源链接已保存」 | 页面手工写入 |
| 57 | T-V7「同一份审核」 | 「批准进入实施」（TA:115） | 点击 | 打开确认弹窗 | — | 页面手工写入 |
| 58 | T-V7 | 「退回修订」 | 点击 | 打开确认弹窗 | — | 页面手工写入 |
| 59 | T-V8 | 文本域（占位「可选：留下实施说明」/「必填：说明需要修改的目标、约束或证据」） | 填表 | — | — | 页面手工写入 |
| 60 | T-V8 | 「确认批准」/「确认退回」 | 点击 | `POST /v1/team/draft-decision`（`decision: approve|revise`，不带审查摘要） | 弹窗关闭，状态变「已批准，等待实施」/「已退回修订」；失败红字 | 页面手工写入 |
| 61 | T-V8 | 「取消」 | 点击 | 关闭 | — | 页面手工写入 |
| 62 | T-V7 协作栏 | 「重新读取」（`provider-surface.tsx:19`） | 点击 | 重新查询 | — | 只读浏览 |
| 63 | T-V7 协作栏 | 链接「查看 Agent 接入」（`provider-surface.tsx:29`，普通 `<a href>`） | 点击 | 整页跳转 `/cockpit?v=agent` | — | 导航 |
| 64 | T-V9 | 折叠标题「已有能力优化 · SkillOpt」 | 点击 | 展开 | — | 只读浏览 |
| 65 | T-V9 | 下拉「归属 Skill」（TOp:121-136） | 选择 | — | — | 页面手工写入 |
| 66 | T-V9 | 文件选择「任务集 JSON」 | 选文件 | 本地解析 | 「已读取 N 条任务；确认内容与敏感信息后才能入库。」/「无法读取任务集：…」 | 页面手工写入 |
| 67 | T-V9 | 复选框「我已检查任务内容与敏感信息，允许进入 Team 评测证据库」 | 勾选 | — | — | 页面手工写入 |
| 68 | T-V9 | 「保存任务集 · N」 | 提交 | `POST /v1/team/ops/tasksets` | 回执行「taskset recorded · {id}」 | 页面手工写入 |
| 69 | T-V9 | 下拉「目标 Skill」 | 选择 | — | — | 页面手工写入 |
| 70 | T-V9 | 下拉「已审核 Taskset」（首项「选择 Taskset」） | 选择 | — | — | 页面手工写入 |
| 71 | T-V9 | 下拉「Backend」：「mock · 链路预演」「codex · 真实评测」 | 选择 | — | — | 页面手工写入 |
| 72 | T-V9 | 字段「Model」（占位「Provider 默认」） | 填表 | — | — | 页面手工写入 |
| 73 | T-V9 | 「先预演」 | 点击 | `POST /v1/team/ops/runs`（`dry_run: true`） | 回执行「evolution rehearsal · {id}」 | 页面手工写入 |
| 74 | T-V9 | 「开始优化」 | 点击 | `POST /v1/team/ops/runs` | 回执行「evolution started · {id}」 | 页面手工写入 |
| 75 | T-V10 | 链接「知识同步」（TOp:328-336） | 点击 | 纯导航 → `/cockpit?v=agent&agent_view=knowledge` | — | 导航 |
| 76 | T-V10「机器候选」 | 「送入审核」（TOp:391-403） | 点击 | 打开确认弹窗；确认后 `POST /v1/team/ops/run/promote` | 回执行 | 页面手工写入 |
| 77 | T-V10「人工审核」 | Draft 卡上的「{role} →」（TOp:253-255） | 点击 | 纯导航 `obj=role:` | — | 导航 |
| 78 | T-V10 | Draft 卡上的「{project} →」 | 点击 | 纯导航 → 项目对象页 | — | 导航 |
| 79 | T-V10 | 折叠「目标与证据 · N」 | 点击 | 展开 | — | 只读浏览 |
| 80 | T-V10 | 「批准晋级」（建议类草案禁用，悬停提示「治理建议需要先展开成具体 Draft」） | 点击 | 先 `POST /v1/team/draft-graph/review`，拿到审查摘要后打开确认弹窗 | 审查失败红字「Authority 没有返回可批准的精确 Graph 审查。」 | 页面手工写入 |
| 81 | T-V10 | 「驳回」 | 点击 | 打开确认弹窗 | — | 页面手工写入 |
| 82 | T-V11 | 「确认写入」 | 点击 | 批准：`POST /v1/team/draft-decision`（带 `reviewed_digest`）；驳回：同路径 `decision: dismiss`；送审：`POST /v1/team/ops/run/promote` | 回执行；失败红字 | 页面手工写入 |
| 83 | T-V11 | 「取消」 | 点击 | 关闭 | — | 页面手工写入 |
| 84 | T-V10「结构体检」 | 体检行按钮（「{kind} · {severity}」+ 名称 + 说明 +「打开对象 →」；对象不可见时禁用并显示「门户对象不可见」，TOp:434-441） | 点击 | 纯导航 `obj=` | — | 导航 |
| 85 | T-V12 | 「与上一版比较」/「收起差异」（TV:98-100） | 点击 | 读 `GET /v1/graph/diff` | 展开差异 | 只读浏览 |
| 86 | T-V12 | 「回滚到此版本」 | 点击 | 打开确认弹窗 | — | 页面手工写入 |
| 87 | T-V13 | 「确认回滚」 | 点击 | `POST /v1/graph/revert`（`{target_revision, reason: "Cockpit revert to r{n}"}`） | 弹窗关闭，版本列表刷新，无回执文字；失败红字 | 页面手工写入 |
| 88 | T-V13 | 「取消」 | 点击 | 关闭 | — | 页面手工写入 |
| 89 | T-V14 | 链接「知识同步」（TOp:532-540） | 点击 | 纯导航 | — | 导航 |
| 90 | T-V14 | 折叠标题「固定已审证据优化 · SkillOpt」（默认展开） | 点击 | 收起 / 展开 | — | 只读浏览 |
| 91 | T-V14 | 「立即运行」（每个学习任务，TOp:581-593） | 点击 | 打开确认弹窗（「这会触发一次真实的隔离运行并留下学习记录。」） | — | 页面手工写入 |
| 92 | T-V14 | 「暂停任务」/「恢复任务」 | 点击 | 打开确认弹窗 | — | 页面手工写入 |
| 93 | T-V14 | 字段「任务名称」（占位「例如：夜间优化 coding-style」） | 填表 | — | — | 页面手工写入 |
| 94 | T-V14 | 时间字段「每日时间」 | 填表 | — | — | 页面手工写入 |
| 95 | T-V14 | 下拉「目标 Skill」 | 选择 | — | — | 页面手工写入 |
| 96 | T-V14 | 下拉「已审核 Taskset」 | 选择 | — | — | 页面手工写入 |
| 97 | T-V14 | 下拉「Backend」：「mock · 链路验证」「codex · 真实评测」 | 选择 | — | — | 页面手工写入 |
| 98 | T-V14 | 「创建任务」 | 提交 | 打开确认弹窗 | — | 页面手工写入 |
| 99 | T-V15 | 「确认执行」 | 点击 | 创建：`POST /v1/team/ops/routines`；立即运行：`POST /v1/team/ops/routine/run`；暂停 / 恢复：`POST /v1/team/ops/routine/disable` / `restore` | 回执行；失败红字 | 页面手工写入 |
| 100 | T-V15 | 「取消」 | 点击 | 关闭 | — | 页面手工写入 |
| 101 | T-V20 | 「批准进入实施」（MR:146） | 点击 | 打开确认区 | — | 页面手工写入 |
| 102 | T-V20 | 「驳回草案」 | 点击 | 打开确认区 | — | 页面手工写入 |
| 103 | T-V20 | 文本域「审核说明」 | 填表 | — | — | 页面手工写入 |
| 104 | T-V20 | 「确认」 | 点击 | `POST /v1/team/draft-decision`（不带审查摘要） | 「审核已记录。批准只授权后续实施，不表示改动已经生效。」；失败「审核没有保存。」 | 页面手工写入 |
| 105 | T-V20 | 「取消」 | 点击 | 关闭 | — | 页面手工写入 |
| 106 | T-V20 | 折叠「查看改动预览」（原始 JSON） | 点击 | 展开 | — | 只读浏览 |
| 107 | T-V20 | 「重新读取」 | 点击 | 重新查询 | — | 只读浏览 |

---

### F3 「交给 Agent」现状表

**组件机制**（MA:17-49）

- 数据：`actionsQueries.all()` → `GET /v1/actions`，缓存 10 分钟（`query/actions.api.ts:6-17`）。
- 过滤（`query/views/agent-actions.ts:18-22`）：只留 `action.module === module` 的；传了 `target` 时只留 `action.target === target.kind` 的，没传时只留 `action.target === ""` 的。两类不会同时出现。
- 句子（同文件 :25-29）：把 `{target}` 换成「标题（标识）」；标题为空或等于标识时只用标识。
- 没有可显示的动作时整个组件不渲染（MA:26）。按钮顺序取决于服务端返回顺序（未核实）。
- 点击流程：按钮 `title` 悬停即可看到完整句子 → 点击调用 `getPlatformBridge().copyText`（浏览器是 `navigator.clipboard.writeText`，`platform/browser.ts:83`）→ 成功显示「已复制。把这句话发给你的 Agent：」，失败显示「没能自动复制，请手动复制这句话，发给你的 Agent：」→ 下方 `<code>` 显示完整句子（可整段选中）→「收起」关闭。被点的按钮保持按下态。
- 两种布局：页头用浮层（点浮层外也会关闭），窄栏用 `inline`（句子在按钮下方另起一行）。
- 标签文字固定为「交给 Agent」（MA:35）。

| 位置（视图 + 文件:行） | module / target | 实际显示的按钮 | 点击后的反馈 | Agent 执行完成后页面有无回执或刷新 |
|---|---|---|---|---|
| 项目对象页页头，P-V3 至 P-V11 及 P-V13 都有（SS:155，经 `ProjectIdentity`） | `project` / `{kind:"project", id: slug, title}` | 「提炼」「合并」「整理」「存入」（4 个）。句子如「请用 OC 的 project/organize 整理项目「{标题}（{slug}）」的资料。」 | 浮层 | 无专门回执。若 Agent 的写入经过 OC，变更流会让相关查询失效重读（`query/resource-changes.ts:7-18,64`），导航上的「项目」会出现未读点，打开该项目即清除（SS:399） |
| 看板页头，仅 W-V1（WS:93，`view === "board"` 才渲染） | `work` / 无 | 「等我处理的」「规划」「整理」（3 个） | 浮层 | 同上（资源类型为 work） |
| 完整任务详情 W-V3（WS:171） | `work` / `{kind:"task", id, title}` | 「讲讲结果」（1 个）：「请用 OC 的 work/explain 给我讲讲任务「{标题}（{id}）」的结果。」 | 行内 | 无。`work/explain` 的结果在 Agent 的对话里，页面不变 |
| 执行 Task 详情 W-V6（WS:268） | 同上 | 「讲讲结果」（1 个） | 行内 | 无 |
| 团队页头，T-V1 至 T-V15（TSh:30，经 `TeamIdentity`） | `team` / 无 | 「沉淀能力」「问问团队」（2 个） | 浮层 | 同第一行（资源类型为 team）；团队区未读点进入即清（TSf:21） |
| （范围外，仅作对照）Agent 页头 `surfaces/agent/agent-connections.tsx:117`；自动化消息页头 `surfaces/automation/messages-surface.tsx:107` | `agent` / 无；`automation` / 无 | 「盘点」「看全部」；「审阅」 | 浮层 | 未核实 |

**没有任何位置显示的动作**：`project/create`「新建项目」。它的 `target` 为空，而项目页签里唯一的 `ModuleActions` 带了 `target`，所以被过滤掉；项目索引页只有一段说明文字（SS:147）。14 个动作里实际能点到 13 个。

**没有「交给 Agent」的页面**：项目索引 P-V2、依赖图页头和项目自动化页头（WS:93 限定看板）、团队对象页 T-V16/17（TO:108 的页头没有 actions）、所有手机页面。

**其他「让用户对 Agent 说一句话」但不能点复制的文字**

| 位置 | 原文 | 文件:行 |
|---|---|---|
| 执行面板，人工推进且未领取的 Task | 「在你的 Agent 里说“去做 OC 的 Task #{id}”，它就会领取这个 Task。」 | LP:117 |
| 项目索引 | 「让已接入的 Agent 创建：告诉它项目名称和它属于哪个上级项目，创建后会出现在目录里。」 | SS:147 |
| 项目自动化 | 「改定时请在那台机器上用 `oc-autopilot schedule`。」 | WS:339 |
| 建设记录协作栏 | 「任何获准 Agent 都可通过共同 MCP 读取、更新此记录并提交审核」 | TA:43 |

---

### F4 英文 / 内部术语外露表

说明：`EvidenceFooter` 把标签不含中文的条目收进默认折叠的「数据来源」（PT:122-135），所以下表标「页脚」的条目要点开才看得到。`IdentityBand` 的 `eyebrow`（「Project · {slug}」「Work」「Team / …」）不渲染（PT:86-104），不算外露。

| 视图 | 原文 | 文件:行 |
|---|---|---|
| 项目 等待 / 失败 | 「正在组合工作面」「等待各权威返回，不提前填入猜测值。」「权威数据没有到达」 | SS:103、SS:96 |
| P-V3 | 「阻断 · 缺少 team/{type}」 | SS:169 |
| P-V3 页脚 | `Object` = `project:{slug}`；`Truth` = `Authority composition` | SS:171 |
| P-V4 页脚 | `Source` = `Project Intent authority · unreachable`；`Index` = 指纹或 `confirmed empty`；`Body` = `on-demand authority read` | SS:182、SS:190 |
| P-V4 | 「权威确认这个项目还没有意图节点。」「图自检：{error}」「正文已由权威按预算截断。」 | SS:196、SS:201、SS:209 |
| P-V1 | 树行副标题为项目 slug；状态标记直接显示原始值（如 `archived`、`paused`） | PD:70-71 |
| P-V6/7 | 文档眉题 `LONG-LIVED DOCUMENT` / `PROJECT MATERIAL`；标题下的原始 ref `project://{slug}/context/…`；二进制正文前缀 `[binary base64]`；大小「N B」 | SS:363、SS:361 |
| P-V6 | 「项目资料只承载 notes 与 resources；任务上下文在“工作”的依赖图里。」 | SS:363 |
| P-V9 | 每条结果下的原始 ref | SS:363 |
| P-V10 | 原始相对路径、`workspace_ref`、`machine_ref` | SS:363 |
| P-V6/7 页脚 | `Tree` = `project://{slug}/context`；`Selected` = ref 或 `root`；`Search` = `semantic` / `not requested` | SS:364 |
| P-V11 | 「Task 产出」「Task #{id}」；原始 `target_ref`；「策略 Founder 确认 · v{n}」；来源 ref 列表；「Agent 按批准清单写入并提交后，通过 MCP 回传 commit 回执。」 | SS:391-392 |
| P-V11 页脚 | `Candidate` = id 或 `not selected`；`Draft authority` = ref 或 `Task Context`；`Target authority` = `project-resource` / `project-git` / `Project policy` | SS:393 |
| P-V13 | 「Project {slug} 不存在或当前身份不可见。」 | SS:400 |
| P-V15（手机） | 原始 `target_ref`、来源 ref、回执 JSON | MR:111-119 |
| W-V1 页脚 | `Filter`；`Card` = `one Root Task per affair`；`State` = `partial` / `authority confirmed` | WS:238 |
| W-V2 | 「AGENT 领取」；「创建 Task」 | WS:157-158 |
| W-V3 | 「进入依赖图 · N 个 Task →」「N 个执行 Task」 | WS:172、WS:193 |
| W-V5 | 「键盘可用 Task 索引 · N」；aria「任务 DAG，根 Task {id}，共 N 个节点」 | TD:104、TD:97 |
| W-V5 页脚 | `Project`；`Contract` = `one Root Task dependency closure`；`Limit` = `100, explicit overflow` | WS:298 |
| W-V6 | 「执行 TASK #{id}」；「兼容执行身份」后跟原始 assignee；「协作上下文」；「自动驾驶 · {机器 ref} · {agent id}」 | WS:267、WS:269、WS:243-248 |
| W-V8 | 「AGENT 执行」；「租约到期」「租约立即结束」；时间线里的原始 `actor`；未识别的事件类型直接显示原值 | LP:91、LP:99、LP:60、LP:120 |
| W-V10 | `resources/automation.md`；`oc-autopilot schedule` | WS:333、WS:339 |
| W-V10 页脚 | `Definition` = 原始 ref；`Dispatch` = `paused` / `accepting` / `unknown` | WS:342 |
| 团队 通用 | 「Authority 没有完成这次操作。」 | TSh:23 |
| 团队 页头副标题 | 「N Role · N 成员实例 · N 职能 · accepted metadata」 | TSh:28 |
| T-V6/10/14 页脚 | `Authority` = `Team declarations + operations`；`Writes` = `receipt-bound` | TSh:40 |
| 团队 回执行 | `Authority confirmed`；「精确 Graph 已提交；发布已进入 desired」；「精确 Graph 已批准，等待 Authority 发布」+ 摘要；`taskset recorded`、`evolution rehearsal`、`evolution started` | TSh:56-67、TOp:76、TOp:88 |
| T-V1 读数 | `Role` `Skill` `MCP` `Tool`；树行「nS · nM · nT」；「N Roles」「N / M Roles」 | TP:19-22、TP:77、TP:84、TP:182 |
| T-V1/2 | 类型眉题原值 `team` / `role`；「Profile · …」「Hand · …」；「Uses 依赖」；「Contexture 地址」+ 原始 ref；「Accepted Profile version」「Node · … · Revision · …」+ generation UUID | TP:129-136 |
| T-V3–5 | `SKILLS` / `MCP` / `TOOLS`；`SKILL` / `TOOL`；「当前目录仅披露 metadata，未签收流程正文；不会回退静态说明。」「Role Map 未携带流程正文。」「来源：Role Tool · 只读目录；未签收执行合同」「MCP server/connection」「Uses」 | TP:92-98、TP:113 |
| T-V5 | `ROUTE / description`、`FILL / input_schema`、`CALL / Contexture`（Skill 为 `OPEN / instructions`、`DO / model`）；「查看原始 JSON Schema」 | CD:141-145、CD:137 |
| T-V1 失败页 | 「所选引用不属于当前授权 generation」「旧 pin 不会被名称或静态 ref 替换；请明确选择当前版本。」「旧名称链接不选择 managed 节点」「请从当前授权 Team 目录选择准确 node / generation ref；不会回退静态 Role Map。」 | TP:168、TSf:32 |
| T-V1 页脚 | `Authority` = `Accepted Graph · 当前授权 metadata · 只读候选接线`；`Generation`；`Revision / permission`；`Readiness` = `metadata only · 非生产激活 / 非执行权限`；`Authorized view digest`；`Capability bindings` | TP:185-193 |
| T-V16/17 | `ROLE` / `TEAM RESOURCE`；「ROUTING DESCRIPTION · 路由说明」；「当前 Gap」；「Division」「执行 Hand」；「N consumers」；「Team profiles」/「Team catalog」；「详情页展示 Team 门户已经 resolve 的业务对象」 | TO:27、TO:33、TO:40、TO:105-107 |
| T-V16/17 页脚 | `Object`；`Truth` = `resolved Team declarations`；`Health` = `N findings` | TO:108 |
| T-V7 | 记录号 `task_id`；「记录版本 N」；候选的「类型」「来源」原值（如 `team-curated`、`github`）；「已固定内容 · {摘要前 12 位}」；「N bytes」；「改动版本」摘要；「目标 Hand」；`target_hand · provider_run_ref`；回执「{type} · {outcome}」原值与回执号；「团队助手正在读取 TeamOps」；「无需先选择 Provider」；「共同 MCP」「外部 Provider」 | TA:43、TA:73-79、TA:132-139 |
| T-V7 协作栏 | 「此处只展示 Provider 上报事实」；「{state} · {control_mode} · freshness: {state}」；原始 provider ref | `surfaces/agent/provider-surface.tsx:17-24` |
| T-V9/14 | 「{kind} · PROVIDER」；provider 行「{status} · {capabilities}」「{authority_ceiling} · scheduler unavailable · adopt exposed / no direct adopt」 | TOp:26-33 |
| T-V9 | 「已有能力优化 · SkillOpt」；`EVIDENCE → CANDIDATE`；「Team Operations 投影」；「已审核 Taskset」；`Backend`；「mock · 链路预演」「codex · 真实评测」；`Model`；「Provider 默认」；「Authority ceiling 不由浏览器提升。」；「N reviewed」「N tasks · N sessions」「reviewed by …」/「not reviewed」 | TOp:106-222 |
| T-V10 | 栏目眉题 `01 · PROVIDER CANDIDATES`、`02 · TEAM DRAFTS`、`03 · STRUCTURAL HEALTH`、`04 · GRAPH VERSIONS`；「{provider} · {gate_action}」/`accepted`；`run_id`；「{kind} · {source}」/`draft`；`draft_id`；`unspecified`；体检行「{kind} · {severity}」原值；「没有待审核 Draft。」；「managed Team」 | TOp:240-242、TOp:267、TOp:368-455 |
| T-V11 | 「精确 Graph 审查」「业务对象」「发布请求」三个摘要值；「变更摘要」为原始 JSON | TOp:344-351 |
| T-V12 | 「当前为静态 Team（未启用 managed graph）」；「已提交 r{n}」；「发布 epoch」；「r{n} · {type}」+ 定义摘要；差异按组名原值显示，每条为截断的 JSON | TV:62、TV:69-73、TV:92-93、TV:32-36 |
| T-V13 | 「Founder 确认后自动发布」 | TV:79 |
| T-V14 | 「固定已审证据优化 · SkillOpt」；「Provider 自带 cron」「系统 cron」；学习任务行原始 `status`、「{backend} / {model} · N tasks · edit N · {authority_ceiling}」；运行记录行 `cron` / `manual`、原始 `status`、「N tasks」；「N runs」 | TOp:474-480、TOp:511、TOp:556-578、TOp:667 |
| T-V20（手机） | 目标原始 ref；改动预览 JSON | MR:143-144 |
| 写进服务端记录、用户在页面上看不到的旧产品名 | `Cockpit revert to r{n}`；`Cockpit Next exact Graph review`；`Cockpit Next review`；`Cockpit 人工送审`；`Cockpit import: {文件名}` | TV:54、TOp:301、TOp:313、TOp:398、TOp:82 |

---

### F5 发现

**1. 「项目资料」里 `notes` 目录下的建目录、回收、移动、恢复，按前端自己的校验必然失败。**
页面把 `notes` 和 `resources` 都当成可写（SS:272），所以在 `notes/` 下也显示「新建目录」「回收」「回收当前目录」「移动」「恢复」。但前端查询层在发请求之前就要求路径以 `resources/` 开头，否则抛 400：`mkdir`（QW:161-164）、`move`（QW:166-173）、`trash`（QW:177-182）、`restore` 只接受 `collection === "resources"`（QW:186-190），而页面会传 `"notes"`（SS:328）。服务端本身接受 `notes`（`oc_app/modules/project/application/service.py:301-306`）。在 `notes/` 下只有「编辑 → 保存」能成功，上传按钮本来就只在 `resources/` 下显示。这是读代码得出的结论，没有实际运行验证。

**2. 「新建项目」这个动作没有任何入口。** 见 F3。`project/create` 被 `actionsFor` 过滤掉；项目索引页（SS:138-149）没有渲染 `ModuleActions`，只有一段说明文字。

**3. 团队对象页的 Skill / Tool 分支是死代码，且页面上有按钮通向它的报错页。**
`TeamObject` 的 `CapabilityObject`、`CapabilityProvenance`（TO:62-90）依赖 `roleMap` 属性，而唯一的调用处不传它（TSf:33）。更早一行，只要地址是 `obj=skill:…` 或 `obj=tool:…` 就直接返回「旧名称链接不选择 managed 节点」报错页（TSf:22、TSf:32）。Role 对象页里 Skill 的按钮「打开 Skill 流程 →」正好生成 `obj=skill:{名称}`（TO:33），点下去落在这个报错页。

**4. 其他不可达或没人用的代码。**
- `ProjectDirectory` 的 `resources`、`includeAll`、`showContext` 三个分支（PD:19-28、PD:58-93，含「空间」面包屑和「全部项目 / 项目索引」行）：唯一调用处传 `showContext={false}` 且不传另两个（PD:182）。
- `spaceQueries.documents` / `document`（`query/space.queries.ts:19-24`）、`spaceApi.documents` / `document` / `documentTarget`（`query/space.api.ts:28-33`）：全仓库没有调用。
- `acquisitionApi.promote`（`query/acquisition.api.ts:26`）：没有调用。
- `operationsApi.drafts` 只有手机端用（MR:131）。

**5. 同一件事有多套实现，文案和校验强度不一致。**
- 团队草案审批有三处：治理页先做精确图审查再带摘要批准（TOp:290-309，「批准晋级 / 驳回」）；建设记录里直接批准或退回，不带摘要（TA:99-100，「批准进入实施 / 退回修订」）；手机直接批准或驳回，不带摘要（MR:134-135，「批准进入实施 / 驳回草案」）。三处调的都是 `POST /v1/team/draft-decision`。
- 沉淀审核：桌面一点即提交，没有确认（SS:392，「批准并沉淀 / 拒绝候选」）；手机有确认步骤（MR:116-122，「批准保存 / 拒绝保存」）。
- 执行控制（回答、暂停、改方向、停止）：桌面 LP:27-64 和手机 MT:58-78 各写了一遍，停止确认的说明文字不同；桌面用弹窗，手机用页内区块。
- 任务状态按钮：完整任务详情（WS:174）和执行 Task 详情（WS:271）各一组，后者多一个「归档」；手机只有「标记完成」（MT:48）。
- `resources/automation.md` 有两个编辑入口：工作 → 自动化（WS:334）和项目 → 内容 → 项目资料（当普通文件编辑）。
- SkillOpt 的「Skill / Taskset / Backend」表单在能力建设（TOp:150-190）和能力优化（TOp:625-658）各出现一次。

**6. 服务端路由核对：这三个页签调用的路径全部存在。** 对照 `http-generic-routes.md` 与 `oc_app/http_api/*.py`：不在通用表里的几条由专门的处理器提供——`GET /v1/projects`（`oc_app/http_api/project.py:14`）、`GET /v1/work/{board,dag,task,context}`（`oc_app/http_api/work.py:26-27`）、`GET /v1/team/{roster,resources}`（`oc_app/http_api/team.py:19-20`）、`GET /v1/team/tree`（`oc_app/bootstrap/graph_http.py:99`）、`/v1/graph/{status,history,diff,revert}`（`oc_app/bootstrap/graph_managed.py:857-868`，仅 managed 模式；前端把 `status` 的 404 当作未启用，`query/operations.queries.ts:52`）、`GET /api/setup`（`oc_app/http_api/distribution.py:95`）。没有发现调用不存在路由的控件。

**7. `frontend/web/surfaces.yaml` 与代码不符的地方。**
- `projects.index` 写 `floorplan: F3-list-object`、`reads: [space, create.options]`；代码是自定义的 `ProjectWorkspace`，不用版式，只读 `/v1/projects`（SS:442-451）。
- `projects.intent-extension` 写 `actions: [intent.submit]`；页面上没有任何提交控件（SS:174-206）。
- `team.roles` 写 `reads: [space, system.role-map]`；代码读的是 `/v1/team/tree`（`query/operations.api.ts:105-111`）。
- `projects.content` 的 `reads` 里有 `task.context`；代码没有读。

**8. 三个页签对同一类东西的布局不一致。**
- 子导航：项目没有侧栏二级，用页内两排页签（SS:164）；工作的「看板 / 依赖图」在侧栏和页内各出现一次，第三个视图「自动化」只在页内、且只在筛选了具体项目时出现（WS:66-68）；团队的四个分区只在侧栏，页内没有页签（TSh:40），但选中 Role 后又有页内页签（TP:181）。
- 详情呈现：项目意图节点是抽屉（SS:184）；项目文档直接替换主区；工作是可拖宽的分栏（WS:221、WS:292）；团队对象是另一个页面（TO:108）。
- 「交给 Agent」的位置：项目在页头且带目标；工作看板在页头、与筛选和「＋ 新建任务」挤在一起（WS:93），详情里是行内；团队只在页头，对象页没有。
- 写操作的成功反馈：项目和工作成功后只是刷新，没有文字；团队在页面底部显示一行回执，部分是英文（TSh:43-68）；手机每次都有一句中文结果。
- 危险操作的确认：停止执行、团队治理用弹窗；回收文件不确认但可恢复；批准沉淀、归档任务、移除依赖不确认也不能在原处撤销。
- 等待 / 失败页有三套：项目 `oc-m5-state`（SS:95-104）、团队 `oc-m8-state`（TSf:29-31）、版式自带的 `StatePanel`（FP:136-151）。
- 叫法不一致：团队第四个分区在侧栏叫「能力优化」，版式标签拼成「团队学习任务」（TSh:39），页内标题是「能力优化任务」（TOp:530），小节又叫「学习任务」（TOp:566）。任务状态在看板叫「就绪 / 阻塞 / 完成」（WS:24），在依赖图节点上叫「可开始 / 受阻 / 已完成」（TD:6）。「沉淀审核」页签对应的版式标签和栏目标题是「待沉淀」（SS:387、SS:391）。「自动驾驶」和「托管」在同一段里混用（WS:118-119）。

**9. 指向不存在位置的文案。** 新建任务表单写「可在“工作 / 任务派发”里看到它的进展」（WS:157），导航里没有「任务派发」这一项（它只是项目自动化视图里的一个栏目标题，WS:341）。

**10. 两个链接用普通 `<a href>`，不走应用内导航。** 「到「自动化 → 执行」开启托管 →」（WS:119）和建设记录协作栏的「查看 Agent 接入」（`provider-surface.tsx:29`，TA:44 调用时没有传 `onNavigate`）会整页加载。在桌面客户端里的表现未核实。

**11. 项目索引的「分页」是假的。** 每取一页都重新读完整的 `GET /v1/projects` 再在前端切片（QS:65-75）；页面还会自动把所有页取完（SS:439-441），工作页的项目下拉也一样（WS:54-56）。「继续加载项目目录」按钮（SS:146）因此基本没有出场机会。

**12. 概况页的「就绪」读数是「就绪 + 待办」之和**（QS:115），和看板里「就绪」一列的数对不上。

**13. 依赖图页的写操作失败没有就地提示。** `WorkDag` 的 mutation（WS:291）没有渲染 `isError`，状态按钮、归档、增删依赖失败时页面上看不到原因，只有全局失败提示（其显示位置未核实）。看板页有（WS:226）。

**14. 手机端覆盖面。** 项目和团队在手机上没有浏览页，只有审阅（资料保存、团队草案）和任务详情里的只读项目资料。手机上不能新建任务、不能改依赖、不能归档，也没有任何「交给 Agent」按钮。

---

### 计数汇总

计数规则：F2 每个编号算一个控件；循环渲染的同类控件（每行一个「回收」、六类各一个复选框）算一个；同一个按钮切换文字（暂停 / 继续）算一个；「收起」每个页签算一个；不可达的团队 #34 不计。手机端控件计入所属页签（「审阅类型」下拉计入项目）。

| 页签 | 视图数 | 页面手工写入 | 只读浏览 | 交给 Agent | 导航 | 控件合计 |
|---|---|---|---|---|---|---|
| 项目 | 15（含手机 2） | 26 | 23 | 5 | 23 | 77 |
| 工作 | 13（含手机 2） | 52 | 17 | 6 | 17 | 92 |
| 团队 | 20（含手机 1、不可达 1） | 50 | 25 | 3 | 28 | 106 |
| 合计 | 48 | 128 | 65 | 14 | 68 | 275 |

「交给 Agent」一栏含每个页签的「收起」按钮；去掉它，真正复制句子的按钮是项目 4、工作 5（看板 3 + 两处详情各 1 个「讲讲结果」）、团队 2，共 11 个按钮，对应 10 个不同的动作（「讲讲结果」出现两次）。

---
