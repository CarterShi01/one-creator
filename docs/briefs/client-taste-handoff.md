# 客户端调性与色调：交接

> 日期：2026-11-24。分支 `feat/client-taste`，从 master `6c12a99a2`（OC 0.5.0）拉出，**未推送、未合入 master**。
> 设计与计划：[设计方案](client-taste-design.md)。逐包记录：[实施日志](client-taste-log.md)。
> 决策：[ADR 0170](../adr/0170-appearance-is-a-device-setting-four-palettes-paper-by-default.md)。
> 现行数值：[视觉系统](../design/30-interfaces/contextoctopus-visual-system.md)「产品 token 的当前数值」。
> 截图：分支 `preview/client-taste` 的 README 顶部「实施结果」。

## 一、结论

设计方案 P0–P14 全部完成。所有者定下的四点都做了：以「精密」为底；吸收「账本」的来源行与原句预览；
暖白是默认色调；冷灰、暖黑、深海可选（系统 › 设置 › 外观、命令面板「色调：…」，可跟随系统明暗）。
页面结构、路由、后端、官网和品牌色都没动。

开发机上的检查全部通过，失败集合不比基线多（见第三节）。没有在真机上看过：Windows 标题栏颜色、Mac 窗口、
微软雅黑与苹方下的实际效果（第四节）。

## 二、与设计方案不同的地方

| # | 方案 | 实际 | 原因 |
|---|---|---|---|
| 1 | `index.html` 引入一个独立的防闪烁小脚本 | 没有加脚本；启动画面按系统明暗显示暖白或暖黑，入口模块第一行应用真正的色调 | 方案已写明的退路：独立脚本要同时进网页版离线缓存清单（`mobile-precache.mjs`、`pwa/policy.js`、Workbox 列表）。选了非默认色调的人会在启动画面上看到一瞬间系统配色 |
| 2 | 顶栏 44px、侧栏 220px | 客户端保持顶栏 40px、侧栏 216px | macOS 窗口按钮的位置按 40px 顶栏计算（`host/lib/mac-chrome.cjs` 的 `HEADER_HEIGHTS`），桌面布局测试也断言这两个值 |
| 3 | Ribbon 放不下时把直接操作收进「更多」 | 先让直接操作只显示图标，再收进该组的「…」，再隐藏分组名，再让 Agent 动作也只显示图标，最后才允许横向滚动；右端的「范围」标签最先收窄 | 1440 宽的项目页只差几十像素时，只显示图标就够了，所有操作仍是一次点击；Agent 动作始终可见 |
| 4 | 正文标题下「谁写的 · 什么时候 · 第几版 · 看历史」 | 只显示「更新于 …」 | 目录接口只给每页的 `updated_at`，没有作者和版本。没有改后端。历史仍在 Ribbon 的「历史」 |
| 5 | 侧栏底部「这台电脑 · 资料存在 ~/OC」 | 没做 | 外壳里拿不到可靠的存储位置，按方案不编 |
| 6 | 徽标「要么有数字，要么不显示」 | 「有你还没看过的改动」的小圆点保留，改成 6px 文字色 | 这是现有功能（与「等你处理」的数字不同义），去掉会丢信息 |
| 7 | Agent 头像用 Agent 图标 | 保留首字母，改成中性图块 | 区分两个 Agent 更直观；颜色已不再随状态变化 |
| 8 | — | 项目树行高：鼠标 32px，触屏 44px，虚拟列表同步 | 原来固定 44px，桌面上太松 |
| 9 | 首次启动第三步「连接你的第一个 Agent」 | 只调样式的是现有的几个画面；仓库里的 `output/first-run/3-first-agent.png` 是旧图，当前流程已没有这一步（ADR 0163） | — |

系统级旅程查出并已修复的两处（开发机上的界面合同用的假数据发现不了）：顶栏同步状态原本是 live region，与页面自己的状态提示同名；
真实服务端的页面时间是纳秒，第一版「更新于」把它变成无效日期并抛错，项目页进了错误边界。E2E 规划器 `e2e/coverage-manifest.json`
新增 `workspace-presentation` 一项，把共享界面层、外壳和桌面宿主映射到 J02、J03、J08、J10（原来没有映射，`check` 会直接拒绝）。

另外顺手做的（方案没写，但属于同一类问题）：删掉 `global.css` 里没人引用的旧探针页样式（含写死颜色）；
十几处「单侧彩色竖条」改成整圈细线；所有选中态从青色底改成中性的 selected 底；
「诊断 › 架构」详情的英文大写标题改中文；DAG 画布按色调取色。

## 三、开发机上的检查

| 检查 | 结果 |
|---|---|
| workspace 类型检查、lint（含架构边界）、单元测试 | 通过（123 项） |
| client lint、构建（含包内容检查） | 通过 |
| web lint（CSS token、品牌校验） | 通过 |
| `tools/verify-contextoctopus-visual-contract.mjs` | 通过 |
| 客户端界面合同 | 全部通过。`resource-stream` 一项需要 `OC_STREAM_FIXTURE_EXEC='["/home/kexing/one-creator/.venv/bin/python"]'`，不设时因缺 `contexture` 失败（基线同样） |
| 网页版 `npm test`、界面合同（smoke、layout、actions、a11y、agent-adapters、human-wait-message、managed-team、files、core、mobile-independent） | 通过 |
| axe：桌面与手机各页（暖白）；对话框与手机任务页在四套色调下 | 通过 |
| 宿主 `frontend/client/host` 测试 | 失败 11 项，与基线 worktree 上完全相同；新加的 2 项通过 |
| 网页版 `npm run verify`（lint、测试、构建、Storybook、界面合同、a11y、包体报告） | 通过 |
| `bash e2e/run.sh check`（系统级旅程，按改动选出 8 条） | 7 条通过：J01、J02、J03、J08、J10、J14、J16。J09 失败，是既有缺陷：页面撤销程序钥匙调用 `/v1/account/hands/hand/<label>`（`frontend/workspace/src/query/agent.api.ts:36`，本分支没改），旅程等的是 `/v1/account/credentials/hand/<label>` |
| `node --test e2e/inventory.test.mjs` | 1 项失败（用例总数 48≠54），基线同样失败 |
| 文档：ADR 严格校验（148 份）、当前系统文档检查（68 篇）、生命周期自测 | 通过 |

色调对比度（WCAG，四套都算过）：主文字 13.6–16.9，次要文字 5.7–7.3，`muted` 在内容面上 4.6–5.3，强调色 5.1–8.9。

## 四、测试机要在真机上看的

1. **Windows**：右上角窗口按钮那一条的底色和图标色随色调变（四套都切一遍）；新开窗口用的是上次的色调；窗口拖动区域仍正常。
2. **macOS**：窗口底色随色调；红绿灯位置不变（顶栏仍 40px）；全屏进出正常。
3. **字体**：微软雅黑与苹方下，标题与正文的层级是否清楚（只用 400/600 两档）；Inter 与中文混排的基线和行高。
4. **四套色调**各看一遍：Agent、项目（打开一页）、工作（依赖图）、自动化四页、系统三页、命令面板、账户菜单、对话框、首次启动。
5. **跟随系统**：系统切深色时自动变暖黑（或所选夜间色调），切回变暖白。
6. **多窗口**：一个窗口改色调，另一个窗口跟着变。
7. **首次启动**在登录之前就是正确的色调；选了非默认色调的人看启动画面是否有明显闪烁（见第二节第 1 条）。
8. **窄窗口**：把窗口拖到 900px 左右，项目页 Ribbon 一行放下，「…」里的操作能用；键盘 Tab 能走到「…」。
9. **手机网页**（`/m`）：颜色跟随色调，布局没变。

## 五、没做的

- 外观页里的「密度」选项（方案明确本次不接；`[data-oc-density]` 样式在，但没有任何代码设置它）。
- 方案第一节第 8 条的两项（工作页「在等你回答」提示块、消息页右侧展开）。
- 首次启动页的文案改写（只改了样式）。

## 六、以后改这块要注意

- 新页面只引用 `--oc-color-*` 和 `--oc-font-size-*`；`muted` 只放在内容面上；字重只用 400/600；状态用 `.oc-status` 式的圆点加文字。
- 加一套色调：`tokens.css` 加一段 `[data-oc-theme="…"]`，`design/appearance.ts` 的 `THEMES` 加一行，外观页自动出现，算一遍对比度。
- Ribbon 的收窄逻辑在 `surfaces/resource/ribbon.tsx` 的 `Fit`；测试 `web/ui-contract/layout.spec.ts`「at 1000px / 760px …」守着它。
- 新增 Ribbon 图标：在 `ui/enterprise/ActionIcon.tsx` 加路径（Lucide，ISC），在 `query/views/resource-actions.ts` 的 `ActionIconName` 和 `ICONS` 加名字。
- 跑桌面界面合同测试会改写已提交的 `frontend/client/output/` 截图；只在需要更新截图时提交它们。
- 宿主里加 Windows 或 macOS 专属分支时，同时更新 `frontend/client/host/tests/platform-ledger.json`。
