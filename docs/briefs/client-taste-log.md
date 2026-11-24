# 客户端调性与色调：实施日志

> 分支 `feat/client-taste`，从 master `6c12a99a2` 拉出。设计：[设计方案](client-taste-design.md)；交接：[交接](client-taste-handoff.md)。
> 每个工作包一个提交，提交说明都带 `[skip ci]`。

## 基线（P0）

在未改动的代码上跑设计第九节的检查：workspace 类型检查、lint、单元测试，client lint 与构建，web lint（含 CSS token 与品牌校验），
品牌校验，客户端界面合同（112 项），网页版 `npm test`（16 项）。

- 唯一失败：`resource-stream.spec.ts` 的「a real MCP owner write …」——它要启动 Python 夹具，开发机默认解释器里没有 `contexture`
  （环境原因；设 `OC_STREAM_FIXTURE_EXEC` 指向主仓 venv 可跑）。
- 宿主 `npm --prefix frontend/client/host test`：11 个失败，全部与本次无关（在基线 worktree 上同样失败）。
- 网页版 `actions.spec.ts` 的项目集合清单在基线上就过期：fixture 11-23 加了「组合审查」，测试 11-22 后没更新。

## 各包

| 包 | 提交 | 改了什么 | 检查 |
|---|---|---|---|
| P1 | `df94abb5e` | `tokens.css` 四套色调与新 token；`global.css` 旧 token 改为别名；删 `prefers-color-scheme` 覆写；各页写死的颜色换成 token | CSS token、品牌校验通过 |
| P2 | `60fb615fa` | `design/appearance.ts`；两个入口渲染前安装；启动画面按系统明暗；DAG 按色调取色；测试与 Storybook 的 `light`/`dark` 改名 | 新单元测试 5 项；截图确认四套生效 |
| P3 | `ab54b378e` | 系统 › 设置 › 外观；`settings_view=appearance` 进路由白名单；命令面板五条「色调：…」 | 新界面合同测试 1 项；路由单元测试加两条 |
| P4 | `b49319181` | `host/lib/window-colors.cjs`、`oc:window-colors`、`windowState.setColors`；平台台账加一条 | 宿主测试：失败集合与基线相同；新测试 2 项 |
| P5 | `5866fa1ba` | Inter；字号六档、字重两档、控件 28px、大圆角 8px、焦点环 2px；删 `global.css` 里无人引用的旧探针页样式 | 构建通过 |
| P6 | `67501f357` | 修复面板半截：资源页网格少算了两个可选条，正文落在 auto 行；外壳底色分配；导航行 | 桌面界面合同 41 项通过 |
| P7 | `7d7be83a0` | 顶栏 `SyncStatus`；横幅只留需要知道或处理的情况；网页版顶栏的在线指示并入 | 相关 54 项通过 |
| P8 | `1076b43f3` | `ActionIcon`（Lucide 路径，31 个）；`actionIcon()` 取代字符表 | 架构检查：查询层只留图标名 |
| P9+P10 | `487b1929e` | 一行 Ribbon、逐级收窄、原句预览条；状态圆点、标签、徽标、选中色、去掉单侧色条；右栏中文与时间线；Agent 中性图块 | 客户端 109 项、网页版 144 项（见下） |
| P11 | `1bfcb82b0` | 项目树去掉重复 id、线条图标、32px 行；类型中文、标签去 #；页面更新时间；空状态；系统加载状态与能力路径去英文 | axe 39 项通过 |
| P12 | `1b204890a` | 首次启动与连接页样式 | first-run、hosting、entry 通过 |
| P13 | `16c3c3f5b` | 四套色调逐页截图；粗分区线改细线；架构详情去英文标题 | — |

## 改动过的测试

- `client/ui-contract/primitives.spec.ts`、`web/ui-contract/mobile-independent.spec.ts`：主题循环改为四套色调。
- `client/ui-contract/desktop-workspace.spec.ts`：新增外观测试；Accept → 同意。
- `web/ui-contract/actions.spec.ts`：完整清单在 1920 宽窗口下读；悬停看预览条而不是悬停卡片里的句子；复制后提示是「已复制」；集合清单补「组合审查」（基线过期）。
- `web/ui-contract/layout.spec.ts`：「图例在窄屏折行」改为「窄屏一行放下、Agent 动作带名字、操作进『更多』」。
- `web/ui-contract/smoke.spec.ts`：Accept → 同意；离线恢复后读状态行而不是整个横幅；项目树按标题找节点，slug 在提示里。
- `workspace/tests`：`appearance.test.mjs` 新增；`resource-actions.test.mjs` 改为断言图标名；`navigation.test.mjs` 加外观路由。

| 收尾 | `5146bb771`、本提交之后 | 系统级旅程：同步状态去掉 live region；E2E 的 Ribbon 辅助函数会展开「…」；标签名去 #；文案里剩下的 Review 改「等你决定」；E2E 规划器加映射。页面时间按纳秒读取、不再抛错 | E2E 7/8（J09 为既有缺陷） |

## 收尾检查

见交接第三节。
