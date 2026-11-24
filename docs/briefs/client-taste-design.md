# 客户端调性与色调：设计方案与实施计划

> 日期：2026-11-24。基于 master `6c12a99a2`（OC 0.5.0）。状态：**已实施**（分支 `feat/client-taste`；与本文不同之处见[交接](client-taste-handoff.md)第二节）。
> 评审材料与样机：分支 `preview/client-taste`
> （<https://github.com/CarterShi01/one-creator/tree/preview/client-taste>）。
> 样机源码在该分支的 `mock-src/`：`build.mjs` 生成页面，`css/base.css` + `css/a.css` + `css/e.css` 是本方案的样式。
> 本文是给实施者的完整说明。读完本文和样机图即可开工，不需要读之前的对话。

## 一、要做成什么

一句话：**页面结构不动，把视觉做到「沉稳精密」，默认暖白色调，另给三套色调可选。**

所有者已定的决定（2026-11-24）：

1. 以方案 A（精密）为底：中性外壳、细线分隔、一个青色强调、信息紧凑。
2. 吸收方案 D 的两处：
   - 每份内容标出「谁写的、什么时候、第几版」。
   - 给 Agent 的动作，在点击之前就能看到将要复制的原句。
3. 默认色调是暖白纸感。只借 B 的颜色，不借它的药丸按钮、大圆角、软阴影和大字号。
4. 色调像 IDE 一样可选，本次一起做：暖白（默认）、冷灰、暖黑、深海。

我给出、所有者没有反对的默认值（实施时照此做；所有者改口再调）：

5. 右栏的 Review / Activity 和按钮 Accept / Reject 改成中文。Ribbon 的四个分组名 New / Use / Organize / Review **保持英文**（这是所有者 11 月 21 日定的）。
6. 拉丁字体从 Red Hat Display / Text 换成 Inter，只换客户端和网页版，官网不动。
7. Ribbon 一行放不下时，次要的直接操作收进「更多」。
8. 样机里两处超出视觉的改动**不做**：工作页的「在等你回答」提示块、消息页选中后的右侧展开。

## 二、不做什么

- 不改导航结构、路由、URL 参数、页面有哪些区块。
- 不改后端、不改 `/v1` 接口、不改 `frontend/contract/`。
- 不改官网（`official/site`）和品牌色（`--oc-brand-*`）。
- 不改手机网页壳（`/m`）的布局。它共用 token，所以颜色会跟着变，这是预期的；只要不破版即可。
- 不删测试用到的 `data-*` 属性、`aria-label`、`role`。改样式优先改 CSS，不改 DOM 结构；确实要改 DOM 时保留这些属性。
- 不引入 CSS 框架，不引入图标运行时依赖（见第六节）。

## 三、现状事实（已在代码里核实）

实施者不必重新调查这些，但动手前请打开对应文件确认行号没有漂移。

| 事实 | 位置 |
|---|---|
| 产品颜色 token 是 `--oc-color-*`，定义在 `:root`；深色靠 `[data-oc-theme="dark"]` 和 `@media (prefers-color-scheme: dark)` 两处覆写；高对比靠 `[data-oc-theme="high-contrast"]` 和 `@media (forced-colors: active)` | `frontend/workspace/src/design/styles/tokens.css` |
| **没有任何代码往页面上设置 `data-oc-theme`。** 偏好里有 `theme` 字段和 `setTheme`，但没人读、没人调。所以现在只有「跟随系统」一种行为 | `frontend/workspace/src/state/preferences/preferences.store.ts`；全仓 grep `data-oc-theme` 只命中 CSS、测试和 Storybook |
| 偏好按登录身份分开存（`principalScope`）。首次启动页在登录之前，读不到它 | `preferences.store.ts:27`、`frontend/client/src/connection/ConnectionApplication.tsx` |
| 另有一组旧 token（`--oc-canvas`、`--oc-ink`、`--oc-line` 等），在 `:root` 里定义，共约 30 处引用，没有深色覆写 | `frontend/workspace/src/design/styles/global.css:1` |
| token 引用量：`--oc-color-steel` 316 处、`--oc-color-line` 291、`--oc-color-trace` 277、`--oc-color-graphite` 139、`--oc-color-instrument` 131、`--oc-color-workspace` 79、`--oc-color-canvas` 43 | `frontend/workspace/src`、`client/src`、`web/src` 的 CSS |
| 全部 CSS 里有 32 种字号、10 种字重（400、500、550、580、600、620、650、680、700 等） | 同上 |
| Ribbon 图标是 Unicode 字符表 `GLYPHS`，由 `actionGlyph()` 返回字符串 | `frontend/workspace/src/query/views/resource-actions.ts:102` |
| Ribbon 组件和样式 | `frontend/workspace/src/surfaces/resource/ribbon.tsx`、`resource.css:10` |
| 「实时更新暂不可用…」是整行横幅，放在顶栏下面 | `frontend/workspace/src/app/chrome/QueryCacheStatus.tsx:37`、`frontend/client/src/app/shell/DesktopWorkspaceShell.tsx:76` |
| Accept / Reject 按钮 | `frontend/workspace/src/surfaces/resource/review-rail.tsx:63` |
| 「READING AUTHORITY / SOURCE FAILURE」 | `frontend/workspace/src/surfaces/system/system-surface.tsx:48` |
| 侧栏图标是本地手写的 SVG 路径（20px 网格、1.5 线宽），没有图标库依赖 | `frontend/workspace/src/ui/enterprise/NavigationIcon.tsx` |
| 字体通过 Fontsource 本地打包，在一个文件里引入 | `frontend/workspace/src/design/styles/framework.css:1`、`frontend/workspace/package.json` |
| Electron 窗口背景色和 Windows 标题栏按钮区的颜色写死 | `frontend/client/host/main.cjs:570`、`:573` |
| 品牌校验脚本只比较 `--oc-brand-*` 十个值、章鱼图形和品牌文案，不检查 `--oc-color-*` 和字体 | `tools/verify-contextoctopus-visual-contract.mjs` |
| CSS token 检查：`var(--oc-xxx)` 引用的 token 必须在某个 CSS 里定义过 | `frontend/web/scripts/check-css-tokens.mjs` |
| 桌面 UI 合同测试会把截图写进**已纳入版本管理**的 `frontend/client/output/` | `frontend/client/ui-contract/desktop-workspace.spec.ts:14` |
| 命令面板的命令通过 `registerCommands(owner, commands)` 注册 | `frontend/workspace/src/app/commands.ts:34` |
| 客户端和网页版的内容安全策略是 `script-src 'self'`，不允许内联脚本 | `frontend/client/host/lib/app-protocol.cjs:33`、`oc_app/hosts/service/web.py:54` |
| 系统 › 设置现有三个页签：成员与权限、访问地址、版本更新；没有管理权限时只显示一句提示 | `frontend/workspace/src/surfaces/system/system-surface.tsx:53` |

## 四、色调机制

### 4.1 分层

```text
品牌色  --oc-brand-*      不动。官网和产品共用，脚本校验。
色调    --oc-color-*      本次改造。每套色调给全套值。
组件    各 surface 的 CSS  只引用 --oc-color-*，不写死颜色。
```

`:root` 里的默认值就是暖白。其余三套用属性选择器覆写：

```css
:root { /* 暖白 */ }
[data-oc-theme="cool"]  { ... }
[data-oc-theme="ink"]   { color-scheme: dark; ... }
[data-oc-theme="abyss"] { color-scheme: dark; ... }
[data-oc-theme="high-contrast"] { /* 保留现有内容 */ }
```

属性设在 `<html>` 上。取值只有五个：`paper`、`cool`、`ink`、`abyss`、`high-contrast`。

**删除** `tokens.css` 里 `@media (prefers-color-scheme: dark)` 那一整块。原因：以后明暗由脚本根据外观设置决定，再留着这块，用户选了浅色而系统是深色时两边会打架。`@media (forced-colors: active)` 那块**保留**。

旧的 `[data-oc-theme="dark"]` 改名为 `[data-oc-theme="abyss"]`（它的值本来就是品牌深色）；`"light"` 不再存在。测试和 Storybook 里用到 `light` / `dark` 的地方一并改：`frontend/client/ui-contract/primitives.spec.ts`、`frontend/web/ui-contract/core.spec.ts`、`frontend/web/ui-contract/mobile-independent.spec.ts`、`frontend/web/.storybook/stories/FloorplanCatalogue.stories.tsx`。`controls.css:89` 的 `:root:not([data-oc-theme="light"])` 选择器也要改成针对两套深色。

### 4.2 token 清单与取值

现有 token 名字**不改**（引用上千处，改名风险大、没有收益）。只调值，并新增少量 token。

含义对照：

| token | 用途 |
|---|---|
| `canvas` | 最外层底色：侧栏、窗口底 |
| `workspace` | 次级面板：项目树、右栏、工具条 |
| `instrument` | 内容面：正文、卡片、输入框 |
| `graphite` | 主文字 |
| `steel` | 次要文字 |
| `muted`（新） | 最弱的文字：时间、计数、占位符。**只能用在 `instrument` 上** |
| `line` / `line-strong` | 细线 / 控件边框 |
| `chip`（新） | 标签、分段控件底、代码块底 |
| `selected`（新） | 列表和导航的选中底色 |
| `trace` / `trace-soft` / `trace-strong` / `on-trace` | 强调色、它的浅底、按下态、其上文字 |
| `attention` / `attention-soft`（新）/ `attention-line`（新） | 「需要你」的文字、底、边 |
| `critical` / `success` | 出错 / 正常 |
| `count` / `on-count`（新） | 数字徽标的底和字 |
| `focus` | 焦点环 |

取值（十六进制）：

| token | 暖白 paper | 冷灰 cool | 暖黑 ink | 深海 abyss |
|---|---|---|---|---|
| canvas | `#f5f3ee` | `#f7f7f8` | `#191816` | `#0b1117` |
| workspace | `#faf8f4` | `#fafafb` | `#1c1b18` | `#0d151c` |
| instrument | `#fffefc` | `#ffffff` | `#1f1e1b` | `#101820` |
| graphite | `#23211d` | `#1a1d21` | `#ece8e0` | `#e7edf2` |
| steel | `#645f55` | `#5c636b` | `#a9a397` | `#93a3b0` |
| muted | `#787266` | `#6f767e` | `#8f897d` | `#7d8e9b` |
| line | `#e8e4da` | `#ebecee` | `#2e2c28` | `#1f2a33` |
| line-strong | `#d9d3c6` | `#dcdee1` | `#43403a` | `#33434f` |
| chip | `#f0ede5` | `#f1f2f3` | `#2a2825` | `#18232c` |
| selected | `#ebe7dc` | `#eef0f1` | `#33302b` | `#1b2a34` |
| trace | `#0a6f7a` | `#087985` | `#5cc6cf` | `#5cc6cf` |
| trace-soft | `#dfeeee` | `#e6f2f3` | `#1c3436` | `#15333a` |
| trace-strong | `#085a63` | `#066672` | `#7fd9e2` | `#7fd9e2` |
| on-trace | `#ffffff` | `#ffffff` | `#06262a` | `#04252a` |
| attention | `#875a08` | `#8f5a08` | `#e2a84b` | `#e2a84b` |
| attention-soft | `#fbf4e3` | `#fdf8ef` | `#2b2416` | `#272214` |
| attention-line | `#eedfbb` | `#f0e2c6` | `#4a3c1e` | `#463a1c` |
| critical | `#b4232d` | `#b4232d` | `#f1747c` | `#f1747c` |
| success | `#2a7a50` | `#247a4b` | `#63c58b` | `#63c58b` |
| count | `#23211d` | `#1a1d21` | `#ece8e0` | `#ff6652` |
| on-count | `#ffffff` | `#ffffff` | `#191816` | `#ffffff` |
| focus | `#006edb` | `#006edb` | `#72d7df` | `#72d7df` |

`warning` 和 `positive` 继续是 `attention` 和 `success` 的别名。

阴影（只给浮层用，见第五节）：

| | 浅色两套 | 深色两套 |
|---|---|---|
| `--oc-elevation-surface` | `none` | `none` |
| `--oc-elevation-detail` | `0 0 0 1px rgb(0 0 0 / 3%), 0 8px 24px rgb(40 30 10 / 13%), 0 2px 6px rgb(40 30 10 / 6%)` | `0 0 0 1px rgb(255 255 255 / 8%), 0 12px 32px rgb(0 0 0 / 50%)` |

已算过的对比度（WCAG）：四套里主文字对内容面 13.6–16.9，次要文字对内容面和外壳 5.7–7.3，`muted` 对内容面 4.6–5.3，强调色对内容面 5.1–8.9，按钮文字对强调色 5.1–8.0。`muted` 放到 `canvas` 或 `selected` 上只有 3.8–4.3，**不达标**，所以规定它只用在 `instrument` 上；外壳和选中行里的弱文字用 `steel`。

旧 token（`global.css` 里的 `--oc-canvas`、`--oc-ink` 等）：把它们的值改成指向新 token（例如 `--oc-ink: var(--oc-color-graphite)`、`--oc-canvas: var(--oc-color-canvas)`、`--oc-line: var(--oc-color-line)`、`--oc-passed: var(--oc-color-success)`、`--oc-failed: var(--oc-color-critical)`、`--oc-focus: var(--oc-color-focus)`），这样它们自动跟随色调。不必逐处替换引用。

CSS 里写死的颜色：`grep -rn "#[0-9a-fA-F]\{3,6\}\b\|rgb(" frontend/workspace/src frontend/client/src --include=*.css` 排除 `tokens.css` 后约十几处，逐个换成 token。常见的是 `color: #fff`（换成 `on-trace` 或 `on-count`）。

### 4.3 外观设置存在哪、怎么生效

外观是**这台设备**的设置，不跟登录身份走。原因：首次启动页在登录之前就要显示正确的色调。

新建 `frontend/workspace/src/design/appearance.ts`，对外只有这些：

```ts
export type ThemeId = "paper" | "cool" | "ink" | "abyss";
export interface Appearance {
  readonly followSystem: boolean;   // 默认 true
  readonly theme: ThemeId;          // followSystem 为 false 时用它。默认 "paper"
  readonly light: "paper" | "cool"; // followSystem 为 true、系统浅色时用。默认 "paper"
  readonly dark: "ink" | "abyss";   // followSystem 为 true、系统深色时用。默认 "ink"
}
export const THEMES: readonly { id: ThemeId; label: string; scheme: "light" | "dark" }[];
export function readAppearance(): Appearance;
export function writeAppearance(next: Appearance): void;   // 存储 + 立即生效 + 通知订阅者
export function resolveTheme(a: Appearance, systemDark: boolean): ThemeId;
export function installAppearance(): () => void;           // 启动时调用一次
export function useAppearance(): Appearance;               // useSyncExternalStore
```

规则：

- 存储：`localStorage`，键 `oc.appearance.v1`，值是上面的 JSON。读到不认识的内容一律当作默认值，不抛错。`localStorage` 不可用时只在内存里生效。
- `installAppearance()` 做三件事：按当前设置给 `document.documentElement` 设 `data-oc-theme`；监听 `matchMedia("(prefers-color-scheme: dark)")` 的变化；监听 `storage` 事件（多个窗口同步）。
- **高对比不归这里管。** 系统开了强制颜色时，现有的 `@media (forced-colors: active)` 会盖过一切，不需要脚本参与。`[data-oc-theme="high-contrast"]` 这条 CSS 保留给测试用。
- 调用位置：`frontend/client/src/main.tsx` 和 `frontend/web/src/app/bootstrap/main.tsx` 在渲染 React 之前调用一次。
- 防闪烁：客户端和网页版的内容安全策略都是 `script-src 'self'`（`frontend/client/host/lib/app-protocol.cjs:33`、`oc_app/hosts/service/web.py:54`），**内联脚本会被拦，不要写内联脚本，也不要放宽策略**。做法：加一个很小的独立脚本文件（不经打包、不带依赖，放在两个前端各自的静态目录里，例如 `appearance-boot.js`），在 `index.html` 的 `<head>` 里用普通的 `<script src>`（不加 `defer`、不加 `type="module"`）在样式之前引入。它只做一件事：同步读 `oc.appearance.v1`，算出色调，设到 `<html>` 上；任何异常都吞掉并保持默认。它的解析逻辑要和 `appearance.ts` 的 `resolveTheme` 一致，加一个测试对两者喂同一组输入、比较输出。两个 `index.html` 各有一段启动画面用的内联 `<style>`，把里面写死的颜色改成按 `data-oc-theme` 取值。确认客户端打包（`frontend/client/scripts/check-bundle.mjs`）和 Electron 的 `oc-app://` 协议会带上并能读到这个文件。
- 偏好仓库里已有的 `theme` 字段和 `ThemePreference` 类型**不要动**（它在已持久化的数据结构里，动了要写迁移）。它继续没人用。在 `preferences.migrations.ts` 的类型旁加一行注释说明外观已移到 `design/appearance.ts`。

### 4.4 原生窗口

`frontend/client/host/main.cjs:570` 的 `backgroundColor` 和 `:573` 的 `titleBarOverlay` 写死了旧的浅色值。要做两件事：

1. 把写死的默认值改成暖白的 `canvas`（`#f5f3ee`）和 `graphite`（`#23211d`）。
2. 色调变化时通知主进程更新：渲染进程把 `{ canvas, graphite }` 两个颜色发给主进程，主进程调用 `win.setBackgroundColor(canvas)`，在 Windows 上再调用 `win.setTitleBarOverlay({ color: canvas, symbolColor: graphite })`。

做法照现有桥的写法来：看 `frontend/client/src/native.ts` 和 `platform-bridge.ts` 现在怎么声明一个原生方法、`main.cjs` 和预加载脚本怎么注册它，新增一个 `setWindowColors` 同样处理。主进程里要校验参数是 `#` 加六位十六进制，否则忽略。macOS 用的是 `macos-window.spec.ts` 里测的那套窗口样式，先读那个测试再动。

主进程启动时还不知道用户选了什么色调，会先用默认色，页面加载后再纠正。可以接受；要彻底解决需要主进程自己存一份，本次不做。

**这一步在开发机上只能做静态检查，必须列进交接，由测试机在 Windows 和 Mac 真机上看。**

### 4.5 切换入口

**系统 › 设置 › 外观**（新页签）：

- 在 `system-surface.tsx` 的设置页签里加第四个 `appearance`，标签「外观」，地址 `?v=system&system=settings&settings_view=appearance`。
- 这个页签**不需要任何权限**。现在没有管理权限的人进设置只看到一句「成员与权限需要账户管理权限」；改成：没有管理权限时默认落在「外观」。有权限的人默认页签不变（仍是成员与权限）。
- 导航登记：检查 `frontend/web/surfaces.yaml` 和 `frontend/workspace/src/app/navigation/navigation.model.ts` 是否枚举了设置的子视图；若枚举了就补上，并跑相应的检查。
- 页面内容照样机 `img/e-paper/appearance.png`：
  - 「色调」：四张卡片，每张是一个小预览（用该色调的颜色画侧栏、内容、右栏三块）加名字，单选。用 `radiogroup` / `radio` 语义，方向键可切换。暖白后面标「默认」。
  - 「跟随系统明暗」：一个开关。开着时显示两个下拉：「白天」（暖白 / 冷灰）和「夜间」（暖黑 / 深海），此时四张卡片表示的是当前实际生效的色调，点卡片等于改对应的白天或夜间选项。关着时卡片直接决定色调。
  - 页面顶部一句说明：「只影响这台设备上的显示」。
  - 改动即时生效，不需要保存按钮。
- 小预览卡片的颜色：在卡片元素上设 `data-oc-theme="<id>"`，卡片内部用 `var(--oc-color-*)`，这样预览自动用对应色调的值，不必另写一份颜色。

**命令面板**：注册四条命令，`group` 用应用级那一组（看 `app/workspace/commands.ts:67` 现有命令用什么），`id` 为 `appearance.theme.paper` 等，`label` 为「色调：暖白」等；再加一条「色调：跟随系统」。执行即调用 `writeAppearance`。

**密度**：样机的外观页里画了「密度」。现有偏好里有 `density` 字段和 `[data-oc-density="compact"]` 样式，同样没有任何代码设置它。**本次不接**，页面上不要出现密度选项。

## 五、视觉规格（A 的结构）

数值以样机的 `mock-src/css/a.css` 和 `base.css` 为准，下面是要点。样机里的变量名和产品 token 的对应：`--surface` = instrument，`--bg` / `--nav-bg` = canvas，`--tree-bg` / `--rail-bg` / `--bar-bg` = workspace，`--ink` = graphite，`--ink2` = steel，`--ink3` = muted，`--sel-bg` = selected，`--accent` = trace。

### 5.1 字体与字号

- 拉丁字体：`Inter Variable`。正文和标题用同一个家族，不再区分 display / body。
  - `--oc-font-body` 和 `--oc-font-display` 都改成 `"Inter Variable", "PingFang SC", "Microsoft YaHei UI", "Noto Sans CJK SC", system-ui, sans-serif`。token 名保留，值相同。
  - 等宽字体不动（Red Hat Mono）。
  - 依赖：`frontend/workspace/package.json` 加 `@fontsource-variable/inter`（写死版本号，和现有依赖一样不带 `^`），删 `@fontsource-variable/red-hat-display` 和 `-text`；`framework.css` 的引入相应改。`workspace`、`client`、`web` 三个目录的 `package-lock.json` 都要更新（顺序：workspace → client / web）。
  - Inter 的许可是 OFL-1.1。看仓库里有没有第三方许可清单（grep `Red Hat` 和 `OFL`），有就同步改。
- 字号只留六档，在 `tokens.css` 里定义，组件 CSS 引用 token，不再写散的 rem 值：

  | token | 值 | 用在 |
  |---|---|---|
  | `--oc-font-size-utility` | 11px | 徽标数字、Ribbon 分组名、键盘提示 |
  | `--oc-font-size-meta`（新） | 12px | 时间、计数、字段名、次要说明 |
  | `--oc-font-size-body` | 13px | 界面正文、导航、按钮、列表 |
  | `--oc-font-size-reading`（新） | 14px，行高 1.75 | Markdown 阅读区正文 |
  | `--oc-font-size-title` | 18px | 页面和对象标题 |
  | `--oc-font-size-display`（新） | 24px | 首次启动页标题 |

  阅读区内的二级标题 20px、三级标题用正文字号加粗，这两处是阅读器内部样式，可以直接写。
- 字重只用两档：400 和 600。**不要用 500、550、650 等中间值**——Windows 的微软雅黑只有常规和粗体，中间值在中文上不生效，中英文还会不一致。中文层级靠字号和颜色（主文字 / 次要 / 弱）区分。
  - 做法：全局把 `font-weight` 的 500、550、580 改为 400 或 600（凡是标题、选中项、按钮文字、字段值强调的取 600，其余取 400）；620、650、680、700 一律改 600。
- 字距：去掉所有 `letter-spacing`（共 11 处），只有 Ribbon 分组名保留 `.02em`。标题用 `-0.015em`。
- 数字：`body` 上加 `font-feature-settings: "tnum" 1`，让列表里的数字等宽对齐。

### 5.2 间距、圆角、控件

- 间距基数仍是 4px，沿用现有 `--oc-space-*`。
- 圆角三级：`--oc-radius-small` 4px（标签、键盘提示）、`--oc-radius-medium` 6px（按钮、输入框、列表行、导航项）、`--oc-radius-large` 8px（卡片、浮层；原来是 10px）。不用药丸形（`999px`）做按钮或状态；只有数字徽标和头像是圆的。现有 4 处 `999px` 和几处写死的 `12px`、`14px`、`9px` 逐个归到三级里。
- 控件高度：`--oc-control-size` 从 34px 改为 28px；列表行、导航行 28px；`--oc-shell-topbar-height` 44px。窄屏（`max-width: 767px`）仍是 44px，不动。
- 分隔：**只用 1px 细线**（`line`）。内容区里的卡片、面板不加阴影（`--oc-elevation-surface: none`）。阴影只给浮层：菜单、悬停卡片、对话框、命令面板（`--oc-elevation-detail`）。「细线加大片软阴影」的卡片不要出现。
- 焦点环：`outline: 2px solid var(--oc-color-focus); outline-offset: 2px`，全局一致。现有的 3px 改为 2px。
- 动效：沿用 `--oc-motion-trace`（120ms）和 `--oc-motion-standard`（180ms）。导航、列表选中、Ribbon 点击这类高频操作不加过渡以外的动画。不新增入场动画。

### 5.3 外壳

- 侧栏：宽 220px（`--oc-shell-navigation-width`），底色 `canvas`，右侧一条细线。导航行高 28px、圆角 6px、图标 16px。当前项：底色 `selected`、文字 `graphite`、600。二级项缩进并在左侧有一条细竖线（现有结构）。
- 侧栏底部新增一小块「这台电脑 · 资料存在 ~/OC」之类的存储位置说明（样机里有）。**只在能拿到真实位置信息时显示**：看 `/v1/server-info` 或现有的连接状态里有没有本地 / 远程和路径；拿不到就不做这一块，不要编。
- 顶栏：高 44px，底色 `instrument`，下方细线。从左到右：折叠按钮、面包屑、空白、同步状态、搜索框（现在的「前往 Ctrl K」）、铃铛、账户。
- 面板撑满：内容区的三栏（列表 / 对象 / 右栏）都要一直延伸到窗口底部。现状是内容短时在半页处截断，露出 `canvas`。排查 `floorplans.css`、`desktop-workspace-shell.css`、`resource.css:2` 这条高度链，哪一层没有把高度传下去就补哪一层（通常是某个 grid 容器缺 `grid-template-rows: auto minmax(0, 1fr)` 或某层缺 `height: 100%` / `min-height: 0`）。验收：项目、Agent、团队、工作四页在 1440×900 下，右栏的左边线一直画到窗口底。
- 底色分配：侧栏 `canvas`；顶栏和正文 `instrument`；Ribbon、项目树、右栏 `workspace`。暖色只出现在外壳上，正文接近纯白。

### 5.4 Ribbon

保持「四个分组、每个动作一个按钮、悬停看说明、点击复制或执行」不变，改呈现：

- 一行，高 44px，底色 `workspace`，下方细线。
- 每组：先是 11px 的分组名（New / Use / Organize / Review，`muted` 色），后面是该组的按钮，横排。组与组之间一条 1px 竖线。
- 按钮：高 28px，左右内边距 7px，圆角 6px，16px 图标在左、文字在右，间距 5px。悬停和按下（`aria-pressed="true"`）底色 `chip`。
- 两类动作的区分（替代现在图标右上角的小青点和右上角的图例）：
  - 给 Agent 的（`data-kind="agent"`）：图标用 `trace` 色，文字 `graphite`。
  - 直接执行的（`data-kind="direct"`）：图标和文字都用 `steel`。
  - 图例删掉。给读屏的隐藏文字「（复制给 Agent）」保留。
- 「待决定」的数量：数字徽标放在文字**后面**（不是压在图标上），底色 `chip`、文字 `graphite`。
- 右上角的「范围」标签保留，改成一个 `chip` 底的小标签，放在 Ribbon 行的最右端。
- **放不下时的折叠规则**：用一个 `ResizeObserver` 量 Ribbon 宽度。放不下时，从最长的那一组开始，把它末尾的 `direct` 动作逐个收进该组的「更多」菜单，直到放得下；`agent` 动作永远不收。还放不下再处理下一组。「更多」用 `ui/primitives` 里现有的菜单组件，菜单项和按钮一样执行 `onRun`。实现时先渲染全部、量宽度、再决定收几个，避免闪动可以先隐藏（`visibility: hidden`）再显示。
  - 如果这个自适应逻辑做起来不稳，退一步的做法：每组最多直接显示 4 个，其余进「更多」，且 `agent` 动作排在前面。把采用了哪种写进交接。
- **句子预览条**（来自 D）：鼠标悬停或键盘聚焦在一个 `agent` 动作上时，Ribbon 正下方浮出一条 34px 高的横条，内容是「〈动作名〉· 点击会复制这句话」加上 `ribbonSentence(action, target)` 的原句（等宽字体）加右侧「粘贴到你的任意 Agent 里发送」。
  - 它是**浮层**（绝对定位，盖在内容上面），不能把页面往下推。
  - 点击复制成功后，横条内容变成「已复制 · 〈原句〉」，停留约 4 秒或直到鼠标移开。
  - 它替代现在悬停卡片里的句子部分。悬停卡片保留标题和提示（`action.hint`），但不再重复那句话。`direct` 动作没有横条。
  - 触屏和窄屏（`max-width: 767px`）不显示横条，保持现有悬停卡片行为。
- 现有的 `registerCommands("resource-actions", …)`、`data-action`、`data-kind`、`aria-pressed`、`role="group"`、`aria-label="功能区"` 全部保留。

### 5.5 状态、徽标、标签

- 状态（进行中、托管中、等你回答、已有内容…）：**小圆点加文字**，不用带底色的药丸。圆点 6px；文字 12px、`steel`。圆点颜色只有三种含义：`success`（正常 / 进行中 / 已有）、`attention`（需要你；此时文字也用 `attention`）、`muted`（未开始 / 空闲 / 已处理）。出错用 `critical`。现有 `ui/patterns` 里的状态组件改样式即可，调用处不动。
- 数字徽标：全应用**一种画法**——圆角矩形小徽标，`count` 底、`on-count` 字、11px、600。侧栏「项目」旁的小青点、「系统」旁的红数字、铃铛上的红数字、Ribbon 上的珊瑚色数字，统一成这一种（Ribbon 里按 5.4 用 `chip` 底的弱化版本）。没有数量、只表示「有新东西」的地方，也用同一个徽标但不写数字的做法不要采用——要么有数字，要么不显示。
- 标签（如 `knowledge`）：`chip` 底、`steel` 字、4px 圆角、12px。不带 `#`。
- Agent 头像：不用随机色块加首字母。统一用 `chip` 底、`steel` 色的 Agent 图标（`NavigationIcon` 的 `agent`），34px、6px 圆角。
- 提示条（需要你决定的卡片、警告）：`attention-soft` 底、`attention-line` 边、8px 圆角。不要用「左侧一条色边」的画法。

### 5.6 右栏

- 两段：「等你决定 N」和「改动记录」。标题 13px、600。
- 决定卡片：`instrument` 底、细线边、8px 圆角。第一行是种类（`attention` 色、12px），然后正文，然后「谁 · 多久前」（`muted`），然后三个按钮：「同意」（主按钮）、「拒绝」、「看改动 / 看方案」（文字按钮）。
- 改动记录：时间线。每条左侧一个 7px 空心圆点，圆点之间一条细竖线；右侧是「**谁** 做了什么」，下一行是时间（`muted`）。数据和现在的 `ActivityRows` 一样，只改样式。

### 5.7 对象页头和阅读区

- 标题行：标题（18px、600）后面跟状态圆点。
- 标题下一行是用途说明（`steel`）。
- 字段区：横排，字段名 12px `muted` 在上，值在下。不显示「类型 goal」这类原始字段（见第七节第 9 条）。
- **来源行**（来自 D）：阅读区里，页面标题下面一行，12px `muted`：Agent 图标 +「〈谁〉写于〈时间〉 · 第 N 版 · 看历史」。
  - **只显示接口里真实有的信息。** 先看项目页面数据（`frontend/contract/project-documents.ts`、`project-page.tsx`）里一页内容带不带作者、修改时间、版本号。有哪项显示哪项；一项都没有就只显示「看历史」这个现有入口。**不要为了这一行改后端，也不要编数据。** 把实际能显示到什么程度写进交接。
- 空状态：内容区没有选中页面时，居中显示一个 `muted` 色的文件图标、一句「从左侧目录打开一页」和一句说明这里会显示什么。不再是一行灰字悬在角落。

### 5.8 首次启动与连接页

`frontend/client/src/connection/` 的页面用同一套 token 和控件规格，跟着色调走。布局照样机 `img/e-paper/firstrun.png`，但**文案和流程不改**，测试（`first-run.spec.ts`）断言了很多具体文字：

- 只改样式：步骤条、标题字号、卡片（细线、8px 圆角、无阴影）、分段选择、代码块（`chip` 底，命令完整显示不截断）、主按钮。
- 样机把说明文字改写成了「1 · 2 · 3」三步和底部三条承诺。这属于文案改动，**本次不做**。
- 两个波纹圆（本地启动 / 远程连接）保留，颜色跟 token。

## 六、图标

Ribbon 图标从 Unicode 字符换成 SVG，和侧栏图标同一种做法：**本地路径数据，不加运行时依赖**。

- 新建 `frontend/workspace/src/ui/enterprise/ActionIcon.tsx`，仿照 `NavigationIcon.tsx`：一个名字到路径的表，一个组件。`viewBox="0 0 24 24"`、`fill="none"`、`stroke="currentColor"`、`stroke-width="1.5"`、圆头圆角、`aria-hidden`。
- 路径取自 Lucide（ISC 许可）。取法：在草稿目录里 `npm pack lucide-static` 解包，从 `icons/<name>.svg` 复制 `<svg>` 里面的元素，改写成 JSX。不要把 `lucide-static` 加进任何 `package.json`。
- 在文件头注释里写明来源和许可；如果仓库有第三方许可清单，加一条 Lucide（ISC）。
- `resource-actions.ts` 里的 `GLYPHS` 改成「动作 → 图标名」的表，`actionGlyph()` 改名为 `actionIcon()`，返回图标名（字符串联合类型），找不到时返回 `"dot"`。`ribbon.tsx` 里用 `<ActionIcon name={…} />` 渲染。`workspace/tests/views/resource-actions.test.mjs` 里断言字符的地方相应改。
- 映射（左边是现有 `GLYPHS` 的键，右边是 Lucide 图标名）：

  | 动作 | 图标 |
  |---|---|
  | `project/save`、`work.add-note` | `message-square-plus`、`message-square-text` |
  | `project/create`、`project/create-sub`、`team/hire`、`team/capture`、`agent.connect`、`work.new-task` | `folder-plus`（项目类）、`user-plus`（团队类）、`plus`（其余） |
  | `project.new-page` | `file-plus` |
  | `project.upload` | `upload` |
  | `project/use`、`team/assign` | `send` |
  | `work/take`、`work/take-task` | `hand` |
  | `project/plan`、`work/plan`、`work/split` | `list-tree` |
  | `project/organize`、`project/organize-all`、`work/tidy`、`agent/inventory`、`agent/organize-sessions`、`team/organize` | `layers` |
  | `project/merge` | `merge` |
  | `project/distill`、`team/capture-member` | `funnel` |
  | `project.edit`、`team.edit`、`agent.rename` | `pencil` |
  | `project.move` | `folder-input` |
  | `project.trash` | `trash-2` |
  | `project.pause`、`work.pause` | `pause` |
  | `project.resume`、`agent/resume` | `play` |
  | `work.stop` | `square` |
  | `project.archive`、`work.archive`、`agent/archive-session` | `archive` |
  | `project.history`、`team.history`、改动记录 | `history` |
  | 待决定、`automation/review` | `circle-check` |
  | `work/explain`、`team/consult`、`team/gaps` | `message-circle-question-mark` |
  | `work.change-status` | `circle-dot` |
  | `work.upgrade-profiles` | `circle-arrow-up` |
  | `agent.disconnect` | `unplug` |
  | `team/discuss` | `messages-square` |
  | `project/review-portfolio` | `search` |
  | 更多 | `ellipsis` |
  | 复制（预览条里） | `copy` |
  | 找不到映射 | 一个小圆点 |

  图标名以解包出来的文件为准；某个名字不存在就选意思最近的，并在交接里列出。
- 侧栏图标（`NavigationIcon`）不换，它们已经是 1.5 线宽，风格一致。

## 七、九条通用修正

这些与色调无关，每条都要做。

1. **Ribbon 图标**：见第六节。
2. **同步状态**：`QueryCacheStatus` 拆成两部分。
   - 新增顶栏里的小状态指示（放在搜索框左边）：一个 6px 圆点加一句短话，12px `muted`。正常时「已同步」（绿点）；`live === "degraded"` 时「定时同步中」（灰点）；`stale` 时「部分内容未刷新」（黄点）；离线时「离线」（黄点）。悬停显示原来那句完整的话。保留 `role="status"`。
   - 整行横幅只留给**需要用户知道或处理**的情况：`actionError`、`cacheError`、`compatibilityError`、离线、正在核对账号、正在确认服务端版本。这些继续用 `role="alert"` 或 `role="status"` 的横幅，文字不变。
   - 也就是说：只有「实时更新暂不可用，正在定时检查变化。」和「部分信息暂时无法刷新…」这两条从横幅降级到顶栏指示。
   - 网页版外壳（`frontend/web/src/app/shell/CockpitNextApplication.tsx`）同样处理。测试里断言这两句横幅文字的地方（先 grep）改成断言顶栏指示。
3. **面板撑满高度**：见 5.3。
4. **字号字重收敛**：见 5.1。
5. **徽标统一**：见 5.5。
6. **颜色角色收敛**：见 5.5。
7. **界面文字**：
   - `review-rail.tsx:63`：Accept → 「同意」，Reject → 「拒绝」。
   - 右栏标题：`Review` → 「等你决定」，`Activity` → 「改动记录」（现在是英文标题加中文副标题，合成一个中文标题，数量照旧跟在后面）。
   - `team-page.tsx:218`：「你在 Review 里 Accept 后才生效」→「你在右侧「等你决定」里同意后才生效」。
   - `system-surface.tsx:48`：去掉 `READING AUTHORITY` / `SOURCE FAILURE` 这行大写英文；标题改「正在读取…」/「没有读到」，说明改成平常的话（出错时仍显示 `textError(error)`）。
   - 全仓再 grep 一遍界面上的大写英文眉标（`text-transform: uppercase` 和 TSX 里连续大写的英文字符串），同样处理。
   - **Ribbon 的 New / Use / Organize / Review 不改。**
   - 改文字前先 grep 测试（`frontend/client/ui-contract`、`frontend/web/ui-contract`、`frontend/workspace/tests`、`e2e/`）里对旧文字的断言，一起改。已知会命中：`desktop-workspace.spec.ts`、`first-run.spec.ts`、`web/ui-contract/agent-adapters.spec.ts`、`smoke.spec.ts`、`workspace/tests/views/resource-rails.test.mjs`、`resource-actions.test.mjs`、`e2e/founder-review.mjs`、`e2e/system/stack.mjs`。
8. **来源行**：见 5.7。
9. **原始字段**：
   - 项目树每项下面重复的英文 id 那一行去掉；id 和名字不同的时候，把 id 放进该行的 `title` 提示里。
   - 项目详情里的「类型 goal」：把 `goal` / `domain` 等显示成中文（树里已经有「目标」「领域」的叫法，用同一套），或者当它和树里显示的重复时不显示。
   - 标签不带 `#`。

## 八、实施顺序

在新分支 `feat/client-taste` 上做，从最新 master 拉出。**不推送，不合并 master，不触发 CI**，除非所有者明说。每个工作包一个提交，提交说明带 `[skip ci]`。

每个包做完都跑第九节的检查；失败集合不能比基线多。开工前先在 master 上跑一遍，记下基线。

| 包 | 内容 | 主要文件 | 完成标准 |
|---|---|---|---|
| P0 | 记录基线：跑全部检查，保存当前五页截图 | — | 基线失败清单写进实施日志 |
| P1 | token 重构：四套色调的值、新增 token、旧 token 改为别名、删 `prefers-color-scheme` 块、`dark` 改名 `abyss`、清写死的颜色 | `tokens.css`、`global.css`、`controls.css`、各处写死颜色 | `check:css-tokens` 通过；品牌校验脚本通过；手动给 `<html>` 设四个属性值，页面都能正常显示 |
| P2 | 外观模块与生效：`appearance.ts`、入口安装、防闪烁的独立小脚本、测试和 Storybook 里的 `light`/`dark` 改名 | `design/appearance.ts`、`client/src/main.tsx`、`web/src/app/bootstrap/main.tsx`、两个 `index.html` | 新增单元测试：默认值、非法存储值回落、`resolveTheme` 的四种组合；改系统明暗时属性跟着变 |
| P3 | 外观设置页和命令面板命令 | `system-surface.tsx`、新的外观组件及其 CSS、`app/workspace/commands.ts` | 新增 UI 合同测试：点卡片后 `<html>` 属性变、刷新后保持；无管理权限的人能进外观；命令面板能切换 |
| P4 | 原生窗口颜色 | `client/host/main.cjs`、预加载脚本、`native.ts`、`platform-bridge.ts` | `native-features.spec.ts`、`macos-window.spec.ts` 通过；真机检查列入交接 |
| P5 | 字体、字号、字重、圆角、控件高度、焦点环、阴影规则 | `framework.css`、`tokens.css`、`controls.css`、各 surface CSS、三个 `package.json` 与锁文件 | 全部 CSS 里 `font-weight` 只剩 400 和 600；没有 `999px` 的按钮；构建通过 |
| P6 | 外壳：侧栏、顶栏、面板撑满、底色分配 | `desktop-workspace-shell.css`、`floorplans.css`、导航组件 CSS、网页版外壳 CSS | 5.3 的验收；900px 宽的现有布局测试通过 |
| P7 | 同步状态指示（第七节第 2 条） | `QueryCacheStatus.tsx` 及 CSS、两个外壳 | 降级时没有整行横幅；出错和离线时横幅仍在 |
| P8 | 图标 | `ActionIcon.tsx`、`resource-actions.ts`、`ribbon.tsx` | `GLYPHS` 里每个键都有图标；单元测试更新 |
| P9 | Ribbon 新样式、折叠进「更多」、句子预览条 | `ribbon.tsx`、`resource.css`、`resource-page.tsx` | 项目页在 1440 和 900 宽下 Ribbon 都是一行、不溢出；`agent` 动作始终可见；预览条不推动页面；键盘能走到「更多」里的每一项 |
| P10 | 状态、徽标、标签、头像、提示条、右栏 | `ui/patterns/patterns.css`、`resource.css`、`agent-page.css`、导航徽标 | 5.5、5.6 |
| P11 | 文字与原始字段（第七节第 7、9 条）、来源行、空状态 | 见第七节 | 相关测试断言同步更新 |
| P12 | 首次启动与连接页样式 | `client/src/connection/connection.css` | `first-run.spec.ts`、`hosting.spec.ts` 不改断言即通过 |
| P13 | 其余页面过一遍：团队、自动化四页、系统三页、命令面板、账户菜单、对话框、手机壳 | 各 surface CSS | 四套色调下逐页截图，没有看不清的文字、没有残留的旧颜色 |
| P14 | 文档与交接 | 见第十节 | 文档检查通过 |

顺序上的依赖：P1 → P2 → P3；P5 在 P6 之前；P8 在 P9 之前。P4、P7、P12 相互独立。

一个提醒：P1 之后页面就会整体变成暖白，但间距、字号还是旧的，中间状态看起来会不协调，这是正常的，到 P10 才收齐。

## 九、检查与截图

开发机没有系统 Node 和浏览器，做法见记忆里的「Dev box browser testing」。本次用过的现成环境（在 `/tmp` 下，重启后可能消失，消失了就按那份记忆重建）：

```bash
source /tmp/claude-1001/-home-kexing-one-creator/4e6e12a5-e759-483e-bbbf-ca1d6e88c5fb/scratchpad/env.sh
export PLAYWRIGHT_BROWSERS_PATH=/tmp/claude-1001/-home-kexing-one-creator/fca809cb-760c-4f2c-8d7a-42b2e47b30a4/scratchpad/browsers
```

（`env.sh` 自带的浏览器目录版本不对，要用第二行覆盖；需要的是 `chromium_headless_shell-1234`。）

每个包之后跑：

```bash
npm --prefix frontend/workspace run typecheck
npm --prefix frontend/workspace run lint
npm --prefix frontend/workspace test
npm --prefix frontend/client run lint
npm --prefix frontend/client run build
(cd frontend/client && node node_modules/@playwright/test/cli.js test --config playwright.ui-contract.config.ts)
npm --prefix frontend/web run lint      # 含 check:css-tokens 和品牌校验脚本
npm --prefix frontend/web test
node tools/verify-contextoctopus-visual-contract.mjs
```

收尾时再跑 `npm --prefix frontend/web run verify`、`bash e2e/run.sh check` 和仓库的文档检查（命令照上一轮交接 `docs/briefs/module-consolidation-handoff.md` 里列的）。Python 侧不受影响，不必跑。

注意事项：

- 桌面 UI 合同测试会重写 `frontend/client/output/` 下**已提交**的截图。P0–P13 期间每次跑完用 `git checkout -- frontend/client/output && git clean -fdq frontend/client/output` 还原，避免每个提交都带一堆图片；**只在 P14 提交一次**重新生成的截图。
- 截图比对：把 P0 的五页截图和每个包之后的截图放在草稿目录里对照，重点看有没有破版。四套色调的截图用一个临时 Playwright 配置加 `addInitScript` 预先写好 `localStorage` 的 `oc.appearance.v1` 来出，临时配置不要提交。
- 给所有者看图：他打不开 claude.ai 的 artifact，开发机也看不了图。做法是把截图放进 `preview/client-taste` 分支的 README（在最上面加一节「实施结果」），推这个孤立分支（它没有工作流，不会触发 CI），把链接发给他。
- 不要用 `git stash`；要对比 master 就在草稿目录里开一个 worktree。
- 测试机会独立往 master 推版本。分支做久了，合并前先 `git fetch`。

可访问性：现有的 axe 检查（`desktop-workspace.spec.ts` 最后一个用例、`web` 的 `audit:a11y`）必须在暖白下通过。另外三套色调至少对项目页和 Agent 页各跑一次 axe，把结果写进交接。

## 十、文档

- 新增 ADR 0170：「客户端外观是设备级设置，四套色调，默认暖白」。记下：色调是产品层、品牌色不动；外观存设备不存身份及其原因；删掉 `prefers-color-scheme` 覆写的原因；字体换成 Inter、字重只用两档的原因（中文字体只有两档）。
- 更新 `docs/design/30-interfaces/contextoctopus-visual-system.md`：「产品 token 的当前数值」一节整体重写（四套色调、新 token、字体、尺寸）；「导航与内容呈现」里提到主导航是「消息、Agent…」的旧说法顺手改成现行的六项；把 `last_reconciled` 改成实施日期。
- 发布说明：照 `docs/releases/` 现有格式加一条。
- 交接文档 `docs/briefs/client-taste-handoff.md`：做了什么、和本文不同的地方及原因、没做的、测试机要在真机上看的清单（至少：Windows 标题栏颜色随色调变；Mac 窗口；微软雅黑和苹方下的实际字重与行高；四套色调各看一遍主要页面；首次启动页在登录前就是正确色调；多窗口同步）。
- 实施日志 `docs/briefs/client-taste-log.md`：每个包一段，记基线、改了哪些文件、检查结果。

## 十一、风险与拿不准的地方

| 风险 | 应对 |
|---|---|
| 控件从 34px 降到 28px 后，某些页面的固定高度布局被挤破 | P5 之后逐页截图；900px 布局测试是底线 |
| 改字重后中文标题层级变弱 | 层级改靠字号和颜色；P13 逐页看，必要时把某级标题字号提一档，不要加回中间字重 |
| Ribbon 自适应折叠在窗口缩放时闪动 | 用 5.4 里的退路（每组固定上限） |
| 防闪烁的独立小脚本在打包后的客户端里加载不到 | 退到入口模块第一行执行，接受短暂闪烁，写进交接 |
| 来源行所需的数据接口里没有 | 有什么显示什么，不改后端，写进交接 |
| 侧栏存储位置说明拿不到真实数据 | 不做这一块 |
| 原生窗口颜色在开发机上验证不了 | 静态检查加测试机真机 |
| 样机里的中文是 Noto Sans CJK，真机上是微软雅黑 / 苹方，行高和字宽会有差别 | 列入真机检查 |
| 大量测试断言了具体文字和类名 | 改之前先 grep；优先改 CSS 不改 DOM |

样机和本文不一致时，**以本文为准**；本文没写到的细节以样机为准；两边都没有的，照 5.1–5.5 的规则类推，并把自己的决定写进交接。

遇到下面的情况停下来问所有者，不要自己定：要改后端或接口才能做到；要改导航结构或页面区块；要改 Ribbon 四个分组名；要动官网或品牌色；检查出现基线之外的失败而且修不掉。
