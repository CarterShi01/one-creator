# 官网重新设计：交接说明

Status: 开发完成，已合入 `master`，待部署测试机验收与发布
Date: 2026-11-09
Branch: `master`（由 `feat/official-site-redesign` 合并而来）
Related: [官网 README](../../official/site/README.md) · [视觉规范](../design/30-interfaces/contextoctopus-visual-system.md) ·
[原生运行时交接清单](local-native-runtime-handoff.md)

## 1. 改了什么

官网面向不懂技术的普通用户重新设计，只剩三个页面：

| 页面 | 路径 | 内容 |
|---|---|---|
| 首页 | `/` | 一句话介绍、下载按钮、三个好处、三步上手、「获取 OC」（电脑 / 自己的服务器）、价格、常见问题 |
| 我的 OC | `/account` | 登录、确认新装的 OC、OC 列表（打开、状态、套餐、功能） |
| 隐私 | `/privacy.html` | 大白话隐私说明 |

行为上的变化：

1. **中英双语**。按浏览器语言自动选择，右上角可切换，选择记在浏览器里。不使用查询参数。
2. **跟随系统明暗**。
3. **已登录用户打开首页会直接进入 `/account`**。带锚点的链接（`/#downloads`、`/#linux-headless`）不跳转，
   所以客户端里已有的链接照常可用。下载始终不需要登录。
4. **主按钮直接下载访客自己电脑的版本**（Windows 或 Mac）。手机提示到电脑上打开，Linux 指向服务器命令。
5. 删除：首页的「输入 OC 地址打开」表单和「复制给 Agent 的指令」、「Recommended cloud · Coming later」、
   假的桌面窗口插图、`start.html`、账户区里的「选择部署位置」向导（`/account?advanced=server` 现在显示普通的「我的 OC」）。
6. 官网账户区不再引用产品代码（原来引用 Workspace 的 tokens、`global.css` 和 `BrandMark`），只引用官方 Home 合同类型。

官方身份服务（`official/identity`）没有改动。`/api/home/install-options` 接口仍在，但官网不再调用。

## 2. 开发机已验证

Node 22.21，依赖取自 `frontend/workspace` 的 `node_modules`（做法同原生运行时交接清单 V14）。

| 检查 | 结果 |
|---|---|
| `npm run check:account`（TypeScript） | 通过 |
| `npm run verify`（构建 + 38 项测试中 37 通过 1 跳过 + 下载路由 + 统一入口 + 视觉契约） | 通过 |
| `npm run test:browser`（无头 Chromium） | 12 组全部通过：首页中英文、深色、390px/320px、无 JavaScript、目录故障、已登录跳转；账户页登录、空状态、列表、套餐与功能弹窗、认领确认 |

跳过的 1 项是需要真实安装包的字节校验，开发机没有安装包。

合并 `master`（`b3184837`）时，`scripts/test-browser.mjs` 与 master 上对旧测试的修补冲突，保留了重写后的版本；
`scripts/check-unified-entry.mjs` 自动合并。合并后上面三项检查重新运行，结果相同。

开发机上的局限：

- 没有安装包和服务器发布，所以「下载可用」和「服务器命令可用」两种状态只用模拟数据看过界面，没有走真实文件。
- 账户页用的是模拟的 `/api/home*` 响应，没有连真实的官方身份服务，也没有走真实的 WorkOS 登录。
- `npm run test:edge`（需要 Docker 里的 Nginx 镜像）没有运行。
- 中文字体在开发机上是 Noto Sans CJK；Mac 上是苹方，Windows 上是微软雅黑，需要在真机上看一眼。

## 3. 部署机器要做的

| 编号 | 事项 | 通过标准 |
|---|---|---|
| D1 | `official/site` 下 `npm ci --ignore-scripts`，然后 `npm run check:account`、`npm run verify`、`npm run test:browser`、`npm run test:edge` | 全部通过 |
| D2 | 带真实安装包构建（`OC_DOWNLOADS_REQUIRED=1`），`npm run test:browser` | 「available」分支通过：主按钮指向本机安装包，三个下载链接可用 |
| D3 | 更新边缘配置：`operations/contextoctopus.unified.nginx.conf` 里 `/start.html` 从返回文件改成 308 到 `/#downloads`。用 `operations/install-unified-entry.sh` 安装 | `/start`、`/start.html` 都 308 到 `/#downloads`；不更新的话 `/start.html` 会 404（没有别处链接到它） |
| D4 | 发布静态文件（`operations/deploy-static.sh`，它现在检查 `account.html` 而不是 `start.html`） | 首页、`/account`、`/privacy.html` 返回 200 |
| D5 | 线上验收首页：英文和中文浏览器各开一次，切换语言后刷新，系统切到深色，手机宽度 | 语言正确且刷新后保持；无横向滚动；深色下文字清晰 |
| D6 | 线上验收账户：未登录打开 `/account` → 登录 → 回到「我的 OC」；再打开 `/`，应直接进入 `/account`；打开 `/#downloads` 应停在首页且右上角显示「My OC / 我的 OC」；退出登录后 `/` 恢复为介绍页 | 如描述 |
| D7 | 线上验收认领：安装器给出的 `/account#claim=<码>` 链接，未登录时提示登录，登录后显示「Is this your OC? / 这是你的 OC 吗？」，确认后出现在列表里 | 如描述 |
| D8 | 在 Mac（Safari、Chrome）和 Windows（Edge）上各点一次主按钮 | 下载到对应平台的安装包；Mac 的 Safari 默认给 Apple 芯片版并有说明 |

**仍然有效的限制**（原生运行时交接清单 §3.1）：原生发布发布到官方主机并验证之前，不要用 `master` 重新构建、部署官网。
没有原生发布时，首页的服务器卡片会显示「服务器版本尚未发布」。

## 4. 统一的章鱼标志

2026-11-09 Founder 要求用章鱼做品牌标志并在所有地方统一使用，并在看过效果图后确认采用「六条腕、举起珊瑚色圆点」的方案。标志只有一份定义（`tools/brand/mark.mjs`），
规范见[视觉规范 §3.4](../design/30-interfaces/contextoctopus-visual-system.md)。

替换范围：官网页面、账户页、官网和网页版的浏览器图标、分享卡片、网页版应用图标（192/512）、桌面客户端图标、
产品里的 `BrandMark`（顶栏、导航底部、客户端首屏）、移动端顶栏、设备接入页、手册页眉、网页版和客户端的启动画面。
原来的文字标志「CO」和几个互不相同的旧图形已全部删除。

开发机已验证：视觉契约检查（含「所有位置与唯一定义一致」）、Workspace/Web/客户端的类型检查、lint、单元测试和构建、
官网整套检查与浏览器测试。PNG 图标是开发机用无头 Chromium 渲染的。

部署测试机补充验收：

| 编号 | 事项 | 通过标准 |
|---|---|---|
| D9 | 打包桌面客户端（Windows、Mac） | 任务栏 / Dock、安装包和窗口标题栏显示章鱼图标；首屏左上角是章鱼 |
| D10 | 打开网页版并「添加到主屏幕」 | 浏览器标签页图标和主屏幕图标是章鱼，圆角裁切后章鱼完整 |
| D11 | 把官网链接发到一个会显示预览的聊天工具 | 预览卡片是新的章鱼分享卡片 |
| D12 | Web 与客户端的 UI 契约测试、Storybook 构建 | 通过；截图基线如有变化，仅限标志所在位置 |

## 5. 产品负责人已确认的内容

Founder 于 2026-11-09 确认以下四项按现状发布，部署测试机无需再等待确认：

1. **价格**：首页不写 Personal Pro 的价格，只写「预览中，暂不收费」；价格只出现在登录后的开通弹窗里，取自官方目录。
2. **首页文案**（中英文）是这次新写的，尤其是中文主标题「工作留下，AI 随你换。」和免费版/Pro 的功能列表，
   后者按官方目录的能力清单改写成了大白话。
3. **联系方式**：隐私页和常见问题都没有公开邮箱，沿用「预览期通过邀请渠道联系」的说法。
4. 首页示意图里出现了 Claude Code、Codex、Hermes 三个第三方产品名。
