# 管理对象、三个角与统一页面骨架：交接

> 日期：2026-11-25。开发分支 `feat/management-scope`，从 master `ede5b1116` 拉出，合入 master `0f57b1a04` 后再合回 master。
> 设计：[信息架构与页面布局设计](oc-management-scope-information-architecture-design.md)（第 16 节是实施差异）。
> 决策：[ADR 0172](../adr/0172-every-management-action-names-its-object-host-app-connection-account-one-page-skeleton.md)。
> 截图：分支 `preview/management-scope` 的 README 顶部「实施结果」（开发机上用界面合同的假数据截取）。

## 一、结论

设计定下的十二条全部实现：四类对象；「主机」；三个角；主机四个子项、没有「设置」层；更新以自动为主；本地模式一个更新入口；
三段链路的「连接」页；权限三层的位置；统一页面骨架；页面代替弹窗；文件页像系统文件管理器；宿主的应用更新门面。

后端、接口、数据、官网都没有改。改的是前端三个包（`workspace`、`client`、`web`）、`frontend-core` 的路由表、
客户端宿主（`client/host`）的更新入口与菜单文案，以及文档。

开发机上的检查全部通过，失败集合与 master 基线相同（第三节）。真机上没有看过：Windows / macOS 实包的应用更新、
窗口角落、托盘与 Dock 菜单、原生确认框（第四节）。

## 二、改了什么

| 区域 | 内容 | 主要位置 |
| --- | --- | --- |
| 路由 | `v=system` 的 `system` 取 `files` / `members` / `health` / `architecture`，没有即概览；`v=settings`（应用设置，`settings_view` 选页签）与 `v=connection`（连接）是新页面；旧的 `system=settings[&settings_view=…]` 与 `v=onboarding` 地址落到最近的新位置，外观去应用设置 | `frontend-core/src/route.ts`、`surface.ts`、`web/migration/route-fixtures.json`、`web/surfaces.yaml` |
| 导航 | 「系统」改名「主机」，子项 概览 · 文件 · 成员 · 运行状态；应用设置与连接不在侧栏，面包屑就是名字；`activeDomain` 在这两页返回 `null` | `workspace/src/app/navigation/navigation.model.ts` |
| 左上 | 主机标识（产品名 + 主机位置 + 状态点），下拉：当前主机、连接详情、换一台主机…、断开（断开与换主机先确认）；浏览器里是打开的地址，不能切换 | `app/chrome/HostMark.tsx`、`host-identity.ts` |
| 左下 | 应用设置（更新下载好后「有更新」角标）、帮助与文档；浏览器里是「外观」 | `app/chrome/AppCorner.tsx`、`app-update.ts` |
| 右上 | 只有 OC 账户 ↗ 与退出登录；头部显示在这台主机上的角色；退出登录先确认，写明只撤销这台电脑对这台主机的登录 | `app/chrome/AccountMenu.tsx` |
| 应用设置 | 通用（通知、全局唤起、关闭窗口后）· 外观 · 关于与更新 · 诊断（本机日志、系统信息、卸载前准备）；桌面设置与诊断两个对话框删除 | `surfaces/app/app-settings-surface.tsx`、`appearance-settings.tsx` |
| 连接 | 这台电脑 → 连接 → 主机 三段状态，哪段有问题哪段变色并给一句话；重新授权、换一台主机、断开、在这台电脑上退出登录、本机 OC 启停、复制连接信息（已脱敏） | `surfaces/app/connection-surface.tsx`、`client/src/connection/connection-bridge.ts` |
| 主机 | 概览（位置与访问地址、版本、自动更新与「现在检查」确认）；成员；运行状态（健康 · 架构，数据源 / 存储是操作行的切换）；本地主机的概览说明「随 OC 应用一起更新」 | `surfaces/system/overview-surface.tsx`、`system-surface.tsx`、`status-tabs.tsx`、`instance-address.tsx` |
| 文件 | 文件夹树 \| 路径栏（← → ↑ + 可点路径）、可排序列表（名称、修改时间、修改者、大小）、状态栏 \| 预览（内容片段、最近变更）；单击选中、双击或 Enter 打开、Backspace / Alt+↑ 上一级、空格开关预览、Ctrl/Cmd+F 筛选当前文件夹、右键菜单；回到文件夹时选中项还在 | `surfaces/system/files-surface.tsx` |
| 页面骨架 | `IdentityBand` 不再画标题行：`h1` 只给读屏和焦点恢复，摘要放进外壳的 `#oc-page-summary`（看不见时留在页内，例如手机）；资源页页签移到功能区上方、搜索筛选在功能区右端（有筛选时不显示范围标签）；Agent 页去掉「已连接 / 接入新 Agent」页签；框架页的操作行与功能区同高；侧栏已列出的自动化页签在桌面上不再重复 | `ui/patterns/patterns.tsx`、`surfaces/resource/*`、`floorplans/floorplans.css` |
| 应用更新 | 宿主 `lib/app-updates.cjs`：stable 通道走 electron-updater，预览通道走事务式更新器，页面只见 `oc:update` 一套状态；`oc:desktop` 不再有更新动作；安装前的原生确认写明本机 OC 是否一起更新、主机会不会受影响；托盘 / Dock / 菜单的「检查 OC 应用更新…」走页面命令 | `client/host/lib/app-updates.cjs`、`main.cjs`、`preload.cjs`、`workspace/src/platform/app-updates.ts` |
| 首次连接页 | 已连接时转到工作区的「连接」页（`?updates=1` 转到应用设置 › 关于与更新）；工作区打不开时（恢复页「检查连接」→ `/connect?stay=1`，或尚未连接）仍有启停、退出登录、断开、卸载准备，并带同一个应用更新器与同一份诊断；Ctrl+Shift+L 与原生「诊断」在这里打开那份诊断 | `client/src/connection/ConnectionApplication.tsx`、`app/chrome/app-pages.tsx` |
| 命令与菜单 | 应用设置…（Mod+,）、连接、换一台主机…、OC 账户（在浏览器中打开）、退出 OC 应用…、OC 应用诊断、检查 OC 应用更新…、导出 OC 应用诊断日志；托盘 / Dock：连接、检查 OC 应用更新…、退出 OC 应用… | `app/workspace/commands.ts`、`host/main.cjs`、`host/lib/mac-lifecycle.cjs` |
| 平台合同 | `PlatformBridge` 增加 `updates`（`AppUpdateBridge`）与 `connection`（`ConnectionBridge`）；`openConnection({ updates, recovery })`；`DesktopBridge` 去掉更新方法 | `workspace/src/platform/contract.ts`、`connection.ts`、`client/src/platform-bridge.ts` |
| 文档 | ADR 0172；设计正本（cockpit「页面骨架」一节、modules、visual-system、observability、governance、local-first）；手册 00 / 01 / 02 / 04 / 10–15 | `docs/` |

## 三、开发机上的检查

| 检查 | 结果 |
| --- | --- |
| `tsc -b`：workspace、client、web | 通过 |
| workspace 单测（`npm test`） | 122 / 122 |
| lint 与架构边界：workspace、client、web；CSS token；视觉合同 | 通过 |
| `web` 迁移控制面（`check:migration`） | 19 个 Surface、48 个动作、142 条路由 fixture，通过 |
| `web` 脚本单测 | 18 / 18 |
| 宿主单测（`client/host`，`node --test`） | 合并后 212 通过，11 失败；这 11 个在 master 上同样失败（缓存、窗口恢复、桌面偏好、隔离更新标识，见 client-taste 交接） |
| 客户端界面合同（Playwright，110 项，含新增 `management-scope.spec.ts` 8 项） | 合并后 102 通过、5 失败；失败集合与同一时刻的 master 完全相同（中控与执行两个 1440/900 场景、`resource-stream`、`workspace-history`） |
| 网页界面合同（174 项，`public-release` 需要发布修订号，未跑） | 合并后 166 通过、8 失败；失败集合与同一时刻的 master 完全相同（`managed-team-native`、`resource-stream` ×2、`setup` ×3、项目页一项、`mobile-pwa`） |
| 系统 E2E（`bash e2e/run.sh check`，规划器选中 6 条旅程） | J01、J02、J03、J08、J10 通过（J10 在合并后的树上复跑通过）；J09 失败，在本分支的起点 `ede5b1116` 上以同样的方式失败（撤销程序钥匙时请求被判为「连接或账号已改变」），在当前 master 上更早失败（接入说明的文字已变）。J09 不是本分支引入的，留给测试机与 Agent 接入那条线 |

合并 master 时，master 新加的 自动化 › 定时 把「＋ 新建定时」放在标题区，按页面骨架移到了操作行；页面标题区如果还有动作，现在会单独显示一行，不会被隐藏。
右上账户菜单只在打开时读取「我在这台主机上的角色」（`/v1/account/access`），不在每个页面上读取。

为了在 worktree 里跑系统 E2E，把主检出的 `.venv` 链进 worktree，并在 `vendor/contexture` 克隆了锁定的提交（`56fcaa43`）。
这两样都不在提交里。

## 四、测试机要在真机上看的

Windows 与 macOS 各装一次本分支打出的客户端，按顺序：

| # | 场景 | 看什么 |
| --- | --- | --- |
| T1 | 预览通道实包，远程主机 | 左上显示主机地址和绿点；左下「应用设置」；有新版本时左下出「有更新」；应用设置 › 关于与更新能下载、能「重启并更新」；原生确认框写着「主机上的 OC 不会被更新」；更新后连接与登录保留 |
| T2 | 预览通道实包，本地 OC | 左上「这台电脑」；主机 › 概览写「随 OC 应用一起更新」、没有「现在检查」；更新确认写「这台电脑上的 OC 会一起更新」；更新后本机 OC 自动恢复 |
| T3 | stable 通道包（若有） | 关于与更新走 electron-updater；状态、下载进度、安装与预览通道一致；预览通道的事务式更新器不在后台检查 |
| T4 | 托盘（Windows）/ Dock（macOS） | 菜单是「打开 OC」「连接」「检查 OC 应用更新…」「退出 OC 应用…」；未连接时「检查 OC 应用更新…」在首次连接页打开更新面板；已连接时打开应用设置 |
| T5 | macOS 窗口 | 红绿灯在侧栏顶部，主机标识在其下且主机名完整；全屏时标识回到顶部；收起侧栏时标识让位、不压按钮；顶部可拖动窗口 |
| T6 | Windows 窗口 | 侧栏顶部仍可拖动窗口，主机标识可以点开；右侧窗口按钮区不被遮挡 |
| T7 | 主机不可达（断网或停服务器） | 左上变「连不上」；连接页第三段变色并写「问题出在主机这一段」；恢复页「检查连接」打开首次连接页并能看到更新与诊断 |
| T8 | 退出登录 / 断开 / 换一台主机 | 三个确认框写明对象；退出登录后设备凭据撤销、连接目标仍在；断开后回到首次连接页；数据不变 |
| T9 | 诊断 | Ctrl+Shift+L 与「帮助 › OC 应用诊断」在工作区打开应用设置 › 诊断；未连接时在首次连接页打开；导出日志可用 |
| T10 | 文件页 | 真实空间里排序、双击、Backspace、右键「在文件管理器中显示」（本地主机）；大文件夹下滚动与键盘移动流畅 |
| T11 | 浏览器访问远程主机 | 左上是访问地址、下拉无切换；左下「外观」；右上只有 OC 账户与退出登录；主机 › 概览「现在检查」需要确认 |
| T12 | Electron UI 测试 | `client/host/ui-tests` 的 diagnostics、resource-stream、packaged、macos 四个文件已改成新结构，开发机没有 Electron，未运行 |

## 五、没做的

- 新建文件夹、重命名、移动、删除单个文件，以及全空间搜索：主机没有这些接口，界面上没有放按钮。
- 多人共用主机、对象共享、分享副本：只定了位置（主机 › 成员、项目页「共享」、团队页「分享」），没有实现。
- 主机名称：合同里没有，显示用 host。

## 六、以后改这块要注意

- 新的管理动作先回答「对象是谁」，放进它那一处：账户在右上、这个应用在左下、连接在左上、主机在侧栏。
- 新页面不要画标题行：用 `IdentityBand` 给标题和摘要；操作放操作行；页签在操作行上方；一个页面一行页签。
- 应用更新只经过 `lib/app-updates.cjs`；不要在页面里再写第二个更新控件，首次连接页复用 `UpdateSettings`。
- 改 `desktop-workspace-shell.css` 里的平台规则要同步 `host/tests/platform-ledger.json` 与 `host/tests/mac-chrome.test.cjs`。
- 客户端界面合同会重写 `frontend/client/output/` 下已跟踪的截图，跑完用 `git checkout -- frontend/client/output` 还原
  （只还原这个目录，不要还原整个 `frontend/web`）。
