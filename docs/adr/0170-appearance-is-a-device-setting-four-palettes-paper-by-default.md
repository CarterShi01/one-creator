---
id: "0170"
title: "客户端外观是设备设置：四套色调，默认暖白；一个字族、六档字号、两档字重"
status: accepted
date: 2026-11-24
decision: "产品色调成为品牌色之下的一层：--oc-color-* 在 :root 取暖白（paper）的值，另有冷灰（cool）、暖黑（ink）、深海（abyss）三套，由 <html> 上的 data-oc-theme 覆写；--oc-brand-* 不变，官网不受影响。外观（色调、是否跟随系统、白天与夜间各用哪一套）存在这台设备的 localStorage（oc.appearance.v1），不随登录身份走；design/appearance.ts 决定生效的色调并写到 <html>，原来按 prefers-color-scheme 覆写的 CSS 删除，强制颜色（高对比）仍由 CSS 处理。入口在 系统 › 设置 › 外观 和命令面板「色调：…」。拉丁字体换成 Inter（代码仍用 Red Hat Mono），字号收成 11/12/13/14/18/24 六档，字重只用 400 与 600。"
why: "所有者 2026-11-24 认为客户端「不够专业和可靠」，选定以「精密」方案为底、吸收「账本」方案的来源行与原句预览，并要求暖白纸感作为默认、色调像 IDE 一样可选。代码里已有的 theme 偏好从未被应用；外观若跟身份走，登录前的首次启动页拿不到；中文系统字体（微软雅黑）只有常规和粗体两档，细分字重在中文上无效，层级只能靠字号和颜色。"
deciders: [founder, architect]
tags: [frontend, design, appearance, theme, typography]
project: "one-creator"
depends_on: []
related_to: ["0167"]
design_refs: ["30-interfaces/contextoctopus-visual-system"]
supersedes: null
superseded_by: null
---

# 0170. 客户端外观是设备设置

设计与实施计划：[`docs/briefs/client-taste-design.md`](../briefs/client-taste-design.md)；交接：
[`docs/briefs/client-taste-handoff.md`](../briefs/client-taste-handoff.md)。现行数值见
[`docs/design/30-interfaces/contextoctopus-visual-system.md`](../design/30-interfaces/contextoctopus-visual-system.md)。

## 决策

1. **分层**：品牌色 `--oc-brand-*`（官网与产品共用，脚本校验）不动；产品色调 `--oc-color-*` 是其下一层，组件只引用它。
2. **四套色调**：`paper`（暖白，默认，也是 `:root` 的值）、`cool`（冷灰）、`ink`（暖黑）、`abyss`（深海，品牌深色底）。
   每套给出全部颜色 token；`data-oc-theme` 也可以设在任意元素上（外观页的预览卡片即如此）。
3. **外观存设备**：`localStorage` 键 `oc.appearance.v1`，字段 `followSystem`、`theme`、`light`、`dark`；读不懂的内容按默认处理。
   默认跟随系统：白天暖白，夜间暖黑。偏好仓库里旧的 `theme` 字段保留但不再使用（它已被持久化，改动需要迁移）。
4. **生效方式**：两个入口在渲染前调用 `installAppearance()`；系统明暗变化、其他窗口改了外观都会同步。
   启动画面（`index.html` 内联样式）按系统明暗显示暖白或暖黑：内容安全策略不允许内联脚本，单独的启动脚本又要进网页版的离线缓存清单。
5. **原生窗口**：页面把底色、顶栏色和文字色交给宿主（`windowState.setColors` → `oc:window-colors`），宿主只接受 `#rrggbb`，
   设窗口底色，Windows 上同时设标题栏按钮区。
6. **字体与尺寸**：Inter 取代 Red Hat Display / Text；六档字号 token；字重 400 / 600；控件 28px；圆角 4 / 6 / 8；
   内容区不用阴影，只有浮层有；`muted` 文字只放在内容面上（其他底色上对比度不足 4.5:1）。

## 后果

- 新页面只引用 `--oc-color-*` 与字号 token，不写死颜色、字号和中间字重；`check-css-tokens` 检查引用都有定义。
- 加一套色调 = 在 `tokens.css` 加一段 `[data-oc-theme="…"]`、在 `THEMES` 加一行，并补对比度检查。
- Windows 标题栏颜色、Mac 窗口、真实系统字体下的效果只能在真机上验收（交接里列出）。
