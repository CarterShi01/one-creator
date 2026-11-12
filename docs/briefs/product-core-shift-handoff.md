# 产品核心转向（资源 + 动作）：交接

> 状态：已合入并推送远端 master（功能提交 `8726a835`，合并提交 `d8eea0a8`）。交部署测试机做真机路测。
> 推送前合并了远端 master 上测试机的 6 个提交（Windows 客户端与发布相关），唯一冲突在
> `frontend/client/host/ui-tests/onboarding.spec.cjs`，按新的三步引导流程解决。
> 决策见 [ADR 0158](../adr/0158-actions-belong-to-the-module-that-owns-the-resource.md)。
> 日期：2026-11-12。

## 这次转向是什么

产品的核心从「所有 Agent 共用一份上下文」改为「看得清、留得住」：让人看清并长期保管自己和 Agent 一起做的事；
资产自己管理、自己保存；不再强调连接和自动化。OC 自己没有模型，也不主动做事：页面上点一个按钮得到一句话，
对自己的 Agent 说这句话，Agent 通过 MCP 完成。

底座没有重做，是在现有能力上加东西、调侧重。普通的编辑、文件和分享仍是普通软件操作；接入 Agent 仍是第一步。

## 现在的样子

### 一、动作架构（后端）

- **五个一级资源**：`agent`、`project`、`team`、`work`、`message`。`agent` 是新增的薄模块，只组合、不持有数据。
- **每个模块自己声明动作**：`oc_app/capabilities/<模块>/actions.py` 是声明，`actions/<名字>.md` 是 Agent 执行的流程。
  动作是该模块 Role 下的 Skill。公共助手在 `oc_app/capabilities/actions.py`，汇总在 `action_catalog.py`。
- **模块独立**：动作的 `uses` 只能绑定本模块的节点（声明时即校验），每个模块仍可单独编译和测试。
- **首批 14 个动作**：

  | 模块 | 动作 |
  |---|---|
  | project | 存入、整理、合并、提炼、新建项目 |
  | work | 规划、等我处理的、讲讲结果、整理 |
  | team | 问问团队、沉淀能力 |
  | message | 审阅 |
  | agent | 盘点、看全部 |

- **客户端接口**：`GET /v1/actions`（可带 `module=`）返回按钮标题和要复制的那一句话，不返回流程正文。
- **每个流程以同一段约定开头**：OC 自己不做事；写入前先把改动列给用户并取得同意；工具不能删除内容；做完说明改了什么。

### 二、动作按钮（网页端与客户端共用的工作区）

- 项目页、工作页（含任务详情）、团队页、消息页、Agent 页的页头多了「交给 Agent」一栏。
- 点按钮只做一件事：复制一句话，并在按钮下方显示这句话。服务器没有提供动作时不显示任何按钮。
- 组件在 `frontend/workspace/src/surfaces/actions/`，句子拼装在 `src/query/views/agent-actions.ts`。

### 三、删除的东西

- **`oc` 命令根**：十条斜杠命令（`/do`、`/next`、`/ask`、`/result`、`/learn`、`/adopt`、`/oc`、`/work`、`/project`、`/team`）
  和同名 MCP Prompt。Runtime 现在不发布任何 Prompt。
- **Project 目录绑定**：MCP 工具 `project/issue-project-binding`、接口 `GET /v1/project-binding` 与
  `POST /v1/project-binding/receipt`、签发逻辑、Adoption 模块、旧命令行的 `oc project` 与 `oc evidence adoption`、
  `distribution/client/project_binding` 与 `project_adoption_probe`。
- **保留**：此前已应用的绑定回执仍由 Workspace 读取和撤销；所有数据表都没有删除。

### 四、客户端首次打开的三步引导

1. **登录**：在浏览器打开官网账户页，并说明数据留在自己的电脑或服务器上。
2. **两个涟漪圆圈**：「本地启动」「远程连接」，二选一，屏幕上没有别的内容。选完后，「确认这是你的 OC」和
   「登录这台电脑」会在浏览器里依次自动打开。
3. **连接第一个 Agent**：所有 Agent 用同一句话，下面列出 11 个支持的 Agent 名称；Claude Code / Codex 的终端命令收在
   折叠项里；有「稍后再连」。检测到第一个 Agent 后收缩进入工作区，落在 Agent › Agent 与连接；账户菜单移到右上角。

已配置过的用户仍直接进入工作区。

### 五、官网与文案

- 首屏：「你和 AI 一起做的事，看得清，留得住。」/ "Everything you do with AI. Clear to see. Yours to keep."
- 三项好处的顺序：看清你有什么 → 数据是你自己的文件夹 → 所有 Agent 共用一处。
- 新增一节演示「点按钮 → 对 Agent 说一句话 → 结果出现在 OC」。
- 套餐：免费版是本机形态加完整核心，不再限制「接入一个 Agent」；个人专业版是自有服务器形态和自动驾驶。
- 社交卡片换成新标题。使用手册中关于斜杠命令和目录绑定的章节已改为动作按钮的说明。

## 已安装实例的升级

只删除 Role 或 Skill 不会破坏工具绑定，原来的兼容性检查发现不了，旧命令会一直留在已有实例的图里。
`graph_admin compatibility` 新增 `core_nodes_retired`：已接受的图里还有本次构建不再提供的种子节点时，返回
「不兼容、可迁移」，原生更新流程随即执行现有的 `upgrade-core`（先自动备份）。

开发机上验证过一次：用 master 建图（428 个节点），用本分支执行升级后为 417 个节点（当时只删了命令根），旧图保留为
`store.pre-<版本>`。最终构建的种子图是 431 个节点。

## 开发机上的验证结果

| 范围 | 结果 |
|---|---|
| 后端、存储、分发全部测试（174 项） | 最终代码重跑：162 项通过，12 项失败，失败的全部是 master 上原本就失败的（见下） |
| 新增的动作检查 `check_actions` | 通过：14 个动作、5 个模块 |
| `check_http_api`（含 `/v1/actions` 真实路由） | 通过 |
| 部署、桌面运行时、自动驾驶测试 | 与 master 一致；自动驾驶 25 项通过 |
| 工作区：类型检查、62 项单元测试、lint、架构检查 | 通过 |
| 网页端：构建、lint、样式令牌检查、16 项脚本测试 | 通过 |
| 网页端浏览器测试（含新增 3 项动作按钮测试、无障碍） | 151 项通过 |
| 客户端：类型检查、lint、构建、52 项界面测试、48 项宿主测试 | 通过（合并远端后重跑） |
| 官网：`verify`（合并远端后重跑，40 项）、浏览器测试 12 组、账户类型检查 | 通过 |
| 种子图、角色地图、能力清单的一致性检查 | 通过 |

**master 上本来就失败、本分支也失败的 12 项**（不是这次引入的）：`check_resident_surface`、`check_single_facade_host`、
`check_team_expertcompose_external`、`check_team_expertcompose_governance_external`、`test_graph_http`、
`test_runtime_instruction_reviews_native`、`distribution/tests/check_compiled_boundaries.py`、
`check_windows_claude_wsl_bootstrap.py`、`selftest_native_install.py`、`storage-ops/selftest_oc_owned_preflight.py`、
`selftest_team_usage.py`、`selftest_transactions.py`。

另有几项检查在开发机主目录里失败，是被遗留的 `.claude/worktrees/remove-notebook` 旧工作树触发的
（`check_vertical_ownership`、`product_artifact_gate`），在干净的 master 副本上通过。

## 测试机要做的事

### 最重要：用真实 Agent 跑动作（T1–T4）

开发机没有用真实 Agent 执行过任何一个动作。流程正文写得好不好，只有真跑才知道。

- **T1** 接入 Claude Code 和 Codex 各一个。在项目页点「存入」「整理」「合并」「提炼」，把句子发给 Agent。
  检查：Agent 能凭这一句话找到并打开对应动作；写入前确实先列出改动并等确认；写完的内容在 OC 里能看到。
- **T2** 同样方式跑工作页的四个、团队页的两个、消息页的「审阅」、Agent 页的两个。
- **T3** 用一个不支持斜杠命令的 Agent（如 Cursor）重复 T1 中的一个，确认同一句话同样有效。
- **T4** 记录每个动作里 Agent 走偏的地方，回来改对应的 `actions/<名字>.md`。改正文后要重新生成审阅指纹和种子图
  （见下方「改动动作之后」）。

### 升级（T5–T6）

- **T5** 拿一个 master 版本、**做过团队改动**的实例升级到本分支。确认：升级前自动备份；升级后 `oc` 命令根消失、
  新的 `agent` 模块和 14 个动作出现；团队改动还在。开发机只验证了没有团队改动的图。
- **T6** 升级后已连接的 Agent 不需要重新接入就能看到新动作。

### 客户端（T7–T10）

- **T7** 全新安装走完三步引导：真实登录、浏览器里的两次确认是否顺畅衔接、接入真实 Agent 后是否自动进入工作区。
- **T8** Electron 流程测试（`frontend/client/host` 的 `npm run test:ui`）已按新流程改写，但开发机没有 Electron，
  **没有跑过**。预计需要调整个别选择器。
- **T9** Windows：工作区页头给窗口控制按钮预留了 148px 右边距，是估计值，需要真机看账户菜单是否被遮挡。
- **T10** macOS：两个圆圈和页头的实际渲染。

### 官网（T11）

- **T11** 重新构建并部署官网，在真实设备上看中英文、明暗两种模式。`official/identity` 的测试开发机没有跑。

## 需要负责人决定的事

- **D1 服务器形态没有收费门槛**：官网把「OC 装在自己的服务器上」放在个人专业版下，但任何人仍然可以安装。
  要么加上校验，要么改写套餐文案。
- **D2 分享给其他人、高级插件**：这两项都还没做，按「不写即将推出」的规则没有列进套餐。
- **D3 页脚承诺语**：仍是「工作留下，AI 随你换」。视觉契约要求官网和产品里这句话完全一致，改它要同时改契约和产品入口。
- **D4 真正的一次登录**需要后端配合三件事：客户端能观察到官网登录结果（本机回调）；用这个结果自动接受新建本机 OC 的归属；
  同一台机器发起的设备登录自动批准。现在是界面把两步串起来，用户输入一次密码、点两次同意。
- **D5 Agent 品牌标志**：仓库里没有获得授权的 Agent 标志，目前是名称加首字母徽标。
- **D6 套餐目录**：`official/identity/src/home/catalog.ts` 里仍有 `agent.single` 等条目和「更深的自动化」文案。
  没有任何代码依据它限制 Agent 数量，但改它要升 `CATALOG_VERSION`（随激活令牌下发，部署侧会校验）。
- **D7 「消息」是否改名为「变更」或「审阅」**：这次没有改名，只加了「审阅」动作。

## 没做完的和已知的限制

- **Agent 的技能和工具连接没有保存位置**：`agent/inventory` 目前只登记 Agent 身份和定时任务，技能只在回答里列出。
- **Workspace 处于半停用状态**：`oc workspace observe` 仍可登记目录，但没有新的绑定回执，目录不能再被确认。
  相关的三个 MCP 工具和几条接口还在。要不要连同旧命令行客户端一起清掉，是下一个独立任务。
- **Adoption 的数据表**（`project_adoption_run` 等）和 `project_binding_ticket` 表保留，代码已删。
- **`distribution/client/state/layout.py`** 里还有 `binding_transactions` 目录项，供卸载清理使用。
- **动作不能被用户增改**：声明在代码里。让用户在空间文件夹里自己加动作是以后的事。团队模块的两个动作挂在
  可编辑的 `team` 根下，它们在托管图里是否可被改动没有验证过。
- **客户端第一步不能强制**：客户端看不到用户是否真的在官网登录了，官网打不开时也允许继续。
- **`host/lifecycle-tests/common.cjs`** 本来就已过时（调用了不存在的接口），这次只加了一步容错登录。

## 改动动作之后

新增、改名或修改任何动作（包括只改正文）都要：

1. 更新 `oc_app/bootstrap/runtime_instruction_reviews.py` 里 `_PINS` 的指纹（正文的 SHA-256）。
2. `tools/architecture/generate_graph_seed.py --write`
3. `tools/architecture/generate_mcp_role_map.py`
4. `tools/distribution/compile_capability_manifest.py`
5. 新增或删除节点时，更新 `test_runtime_instruction_reviews.py`、`test_graph_managed.py`、`check_routing_surface.py`
   里的计数，以及前者的 `NEW_FIXTURE_IDS`。
6. 跑 `python -m oc_app.tests.check_actions`。
