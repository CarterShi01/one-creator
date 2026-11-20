# Mac 客户端对齐 Windows：现状与对齐计划

Date: 2026-11-20
Branch: `feat/mac-client-catchup`（从 `origin/master` `5f1907b1` 切出，实施期间两次变基，最后基于 `ea34cb28`）
Baseline: Windows 客户端开工时是 `0.4.18`，变基后是 `0.4.20`（`frontend/client/host/package.json`）
交接清单：[mac-client-catchup-handoff.md](mac-client-catchup-handoff.md)

Mac 侧自 2026-11-11 起冻结（`6e3d24da`、`b694616f`），此后一百多个提交都只在 Windows 上
打磨和验收。这份文档写明冻结后两边差了什么、这一次追哪些、不追哪些，以及每一步怎么做。
原则只有两条：

1. **不改 Windows 的行为**。Mac 的改动要么放在只有 `darwin` 才走的分支里，要么放在新文件里；
   两边共用的代码只在确有必要时改，并且保持 Windows 现有单元测试原样通过。
2. **没有 Mac 环境，就不声称 Mac 验证过**。这一次只做代码对齐和能在 Linux 上跑的单元测试；
   所有需要真机的检查都写进交接清单，等有环境后执行。

## 1. 现状

### 1.1 已经是跨平台、不用追的部分

| 部分 | 依据 |
|---|---|
| 界面（`frontend/client`、`frontend/workspace`） | 同一份 React 构建，两边共用 |
| 数据请求、设备登录、凭据保管 | `api-proxy`、`device-auth`、`credential-store`（`safeStorage` 在 Mac 上走钥匙串） |
| 诊断日志、查询缓存、资源变更流、窗口状态恢复 | `diagnostics`、`query-persistence`、`resource-stream`、`window-state` 都不分平台 |
| 系统通知、全局快捷键、桌面设置 | `desktop-notifications`、`global-shortcut`（已把 `CommandOrControl` 映射到 `Command`） |
| 应用链接 `contextoctopus://` | `open-url` 已处理；`CFBundleURLTypes` 由 electron-builder 的 `protocols` 写入 |
| 运行时启动 | `lib/runtime.cjs` 已区分 `python.exe` 与 `bin/python3` |
| 发布合同 | 官网 `release-contract.js` 已有 `all-desktop` 范围和两个 Mac 目标（zip，Developer ID + 公证） |
| 签名与公证闸门 | `release-gate.cjs`、`check-release-environment.cjs`、`verify-release-artifact.cjs` 已有 Mac 分支 |

### 1.2 冻结期间 Windows 得到、Mac 没有的部分

| # | 差距 | 现象（读代码得出，未在 Mac 上运行） | 位置 |
|---|---|---|---|
| G1 | 工作区窗口没有为红绿灯留位置 | `titleBarStyle: "hiddenInset"` 下红绿灯压在侧栏的品牌标志上；侧栏收起后压在顶栏按钮上 | `desktop-workspace-shell.css` 只有 `win32` 规则 |
| G2 | 工作区窗口拖不动 | 整个工作区没有任何 `-webkit-app-region: drag`；Mac 隐藏标题栏后没有可拖动区域 | 同上（连接页有，工作区没有） |
| G3 | 红绿灯与顶栏不对齐 | 连接页顶栏 48px、工作区顶栏 40px，红绿灯用系统默认位置 | `main.cjs` `createProductWindow` |
| G4 | 应用菜单不是 Mac 的样子 | 没有“关于 / 隐藏 / 服务”，没有 ⌘W、最小化、缩放；“编辑”菜单用点击回调而不是系统角色，原生对话框里 ⌘C/⌘V 不生效 | `lib/command-menu.cjs` |
| G5 | 关闭窗口等于退出 | 点红色按钮会走 Windows 的“退出 / 后台运行 / 停止本机”询问；Mac 的习惯是窗口关了应用留在程序坞 | `main.cjs` `closeWindow` |
| G6 | 后台运行依赖托盘 | 托盘菜单（打开 / 连接状态 / 检查更新 / 退出）在 Mac 上应当是程序坞菜单 | `main.cjs` `background` |
| G7 | 没有窗口时菜单失效 | 所有窗口都隐藏或关闭后，菜单项仍指向已不存在的窗口，点了弹“命令不可用” | `main.cjs` `showCommandMenu` |
| G8 | 启动时点程序坞会报错 | `activate` 在界面协议注册前就可能触发 `createProductWindow` | `main.cjs` `app.on("activate")` |
| G9 | 退出询问可能看不见 | 窗口隐藏时 ⌘Q，询问对话框挂在隐藏窗口上 | `main.cjs` `closeWindow` |
| G10 | **没有应用内更新** | `DesktopUpdater` 只认 `win32/x64`；`parseRelease` 只认 `windows-first` 和唯一的 exe；应用只有 PowerShell 的更新脚本；界面里“应用更新”面板写死 `win32` | `lib/desktop-updater.cjs`、`lib/update.cjs`、`scripts/windows-apply-update.ps1`、`ConnectionApplication.tsx` |
| G11 | 发布清单一换范围，更新就失效 | 官网清单一旦改成 `all-desktop`（三个安装包），**现有 Windows 客户端**的 `parseRelease` 会拒绝整份清单 | `lib/update.cjs` |
| G12 | Mac 包里带着 Windows 的更新脚本，没有自己的 | `extraResources` 不分平台 | `package.json` `build` |
| G13 | 生命周期测试脚手架过期 | `lifecycle-tests/common.cjs` 还在调 `window.oc.invoke` 和 `#join-consent`，现在的桥是 `window.oc.server.invoke`；Mac 和 Windows 的生命周期测试都会在第一步失败 | `lifecycle-tests/common.cjs` |
| G14 | 打包后的冒烟测试不查 Mac 的更新入口 | `packaged.spec.cjs` 的更新菜单检查只在 `win32` 跑 | `ui-tests/packaged.spec.cjs` |
| G15 | 文档只写了 Windows | 没有 Mac 的验收步骤和已知边界 | `host/README.md`、`docs/runbooks` |
| G17 | Intel Mac 的运行时装不出来 | 依赖锁里的 `cryptography==50.0.0` 没有 Intel Mac 的二进制包，而依赖只允许二进制包。实施后期做依赖解析演练时才发现，不是冻结造成的 | `deployment/native/locks/core.lock`（交接清单 R13，待决定） |
| G16 | 运行时（Python）侧的 Mac 路径 | 冻结后 Windows 修了一批文件系统、锁、进程问题；POSIX 分支在 Mac 上是否成立需要逐项核对 | `deployment/native`、`desktop/`（见 §4 M7） |

### 1.3 这一次不追的部分（以及原因）

| 不做 | 原因 |
|---|---|
| 解冻 CI 的 Mac 车道（`b694616f` 关掉的四个工作流） | GitHub Actions 额度不足；解冻等于每次候选都跑两台 Mac。交接清单写了怎么解冻 |
| 官网下载页放出 Mac | 没有新的 Mac 安装包；页面必须继续显示“暂未提供”。有了签名并公证的包后把范围改成 `all-desktop` 即可，合同已支持 |
| Windows Field Lab 的 Mac 版（`windows-field-*.ps1`） | 那是为 Windows 真机试点搭的观察与远程升级工具；Mac 还没有试点机器，先不造 |
| `scripts/local-update`（本机安装更新演练）的 Mac 版 | 它演练的是 electron-updater 的稳定通道路径，Windows 上也只在专门的机器上跑；等 Mac 有环境再对齐 |
| 改动 Windows 的任何现有行为 | 审计中发现的 Windows 疑点只记录在交接清单 §“顺带发现”，不在这一次改 |
| App Store、DMG 背景图、自动登录启动等 Mac 独有的新功能 | 这一次是“对齐”，不是加功能 |

这张表里的 G17 只记录、不处理：是否继续支持 Intel Mac 需要 Founder 决定。这一次的实现对两种芯片一视同仁，
实际能构建出来的只有 Apple 芯片。

## 2. 设计决定

这些决定已记入 [ADR 0165](../adr/0165-macos-client-follows-its-platform-and-updates-by-replacing-the-application.md)（`proposed`）。

**D1 关闭窗口不退出。** Mac 上关闭最后一个窗口只是把窗口藏起来：应用留在程序坞，本机 OC 继续运行，
通知继续送达；点程序坞图标回到原处。不询问，因为什么都没有停。⌘Q、菜单“退出…”、程序坞“退出”
才进入和 Windows 相同的退出询问（三个选项和文案不变）。

**D2 后台运行不用托盘。** “继续后台运行 / 继续接收通知”在 Mac 上只隐藏窗口；托盘菜单的三项
（打开 OC、连接与运行状态、检查更新）放进程序坞菜单，“退出”由系统自带。

**D3 Mac 更新复用同一份已签名的发布清单。** 清单验签、大小、SHA-256、不跟随重定向这些规则
和 Windows 完全相同（同一个 `update.cjs`）。Mac 的安装包是 zip；清单里若是 dmg，应用内不升级，
提示去官网下载。

**D4 Mac 的回滚基线是当前的应用本身。** Windows 需要缓存“当前版本的安装器”才能回滚；Mac 只要把
现有的 `OC.app` 挪到事务目录，失败了挪回来即可，所以不需要安装时留存安装包。相应地，“能否一键升级”
的判断变成：应用是否装在可写的位置、是否被系统隔离运行（App Translocation）、是否在只读磁盘映像里。

**D5 Mac 更新器是新文件，不改 Windows 更新器。** `MacDesktopUpdater` 继承 `DesktopUpdater` 的状态机，
只覆盖检查、下载、安装计划三步；更新脚本是新的 `mac-apply-update.sh`。Windows 的类和脚本一行不动。

**D6 清单解析同时接受两种范围。** `parseRelease` 认 `windows-first` 和 `all-desktop`，各平台取自己的
那一个安装包。这样从包含本次改动的版本起，Windows 客户端不会因为清单里多了 Mac 而失效（G11）。
**更早的 Windows 客户端仍会失效**，所以切换范围的时机写进交接清单。

**D7 不绕过系统安全机制。** 更新脚本不去掉隔离属性、不改 Gatekeeper 设置、不提权。应用装在需要
管理员权限的位置时，应用内升级显示为不可用并说明原因。

**D8 签名状态与发布通道一致。** 和 Windows 一样：`dev-preview` 必须是未签名（或仅本机临时签名），
其余通道必须是有效的 Developer ID 签名，并且团队标识与当前安装的应用一致。

## 3. 改动清单（按实施顺序）

每一步做完都跑 `npm --prefix frontend/client/host test`（Linux 上可跑，125 项为基线）。

### M1 窗口与标题栏（G1、G2、G3）

- 新增 `host/lib/mac-chrome.cjs`：按当前页面（连接页 48px / 工作区 40px）算红绿灯位置。
- `main.cjs`：`darwin` 建窗时带 `trafficLightPosition`，页面切换时 `setWindowButtonPosition`。
- `desktop-workspace-shell.css`：只在 `data-platform="darwin"` 下，侧栏品牌区左侧让出红绿灯（只显示
  产品名，不显示标志，否则名字会被截断）；侧栏收起时顶栏左侧让位；品牌区和顶栏空白处可拖动，
  顶栏里的控件不可拖动。
- 外壳出现之前的页面（恢复会话、需要登录）没有顶栏：`App.tsx` 只在 Mac 上渲染一条拖动条，
  只在这些页面显示。
- 全屏时系统收起红绿灯：窗口把全屏状态告诉界面（`window.oc.windowState`），让位规则只在非全屏时生效。
- 测试：`tests/mac-chrome.test.cjs`；`ui-contract/macos-window.spec.ts`（在浏览器里检查布局）。

### M2 应用菜单（G4、G7）

- `command-menu.cjs`：`commandMenuTemplate` 增加平台参数。`darwin` 下第一个菜单补“关于 / 服务 /
  隐藏”，“编辑”用系统角色，“窗口”补“关闭窗口 ⌘W / 最小化 / 缩放 / 前置全部窗口”。
  不传平台或传 `win32` 时输出与现在完全相同。
- 新增没有窗口时的 Mac 菜单（打开 OC、退出）。
- 测试：扩充 `tests/command-menu.test.cjs`，并断言 Windows 的输出不变。

### M3 关闭、后台、退出、程序坞（G5、G6、G8、G9）

- `main.cjs`：`darwin` 下关闭最后一个窗口改为隐藏（全屏时先退出全屏）；`background()` 不建托盘；
  退出询问前先把窗口显示出来；程序坞菜单；`activate` 等界面就绪后才响应；“关于”面板信息。
- 新增 `host/lib/mac-lifecycle.cjs` 放可单测的纯函数（关闭时该做什么）。
- 测试：`tests/mac-lifecycle.test.cjs`。

### M4 应用内更新（G10、G11、G12）

- `lib/update.cjs`：`parseRelease` 接受两种范围，按平台取安装包（D6）。
- 新增 `lib/mac-updater.cjs`：`MacDesktopUpdater`（D4、D5、D8）。
- 新增 `scripts/mac-apply-update.sh`：等待应用退出 → 校验 SHA-256 → 解压 → 核对版本与签名 →
  记录数据指纹 → 换入新应用 → 健康检查 → 数据保全检查 → 重新打开；任何一步失败自动换回旧应用。
  回执格式 `oc.mac-client-update/1`，字段与 Windows 回执对应。
- `package.json`：`build.mac.extraResources` 带上 Mac 脚本（Windows 包内容不变）。
- `main.cjs`：按平台选更新器；启动后的自动检查包含 Mac；安装步骤按平台走。
- 应用退出之后脚本不允许无声结束：这台 Mac 的状态与客户端看到的不一致时（没有数据目录、归档不见了），
  写一份 `failed` 回执并重新打开 OC。换入之后被系统中断（注销、关机）时，先把原应用放回再退出。
- 两种情况不提供应用内升级并说明原因：安装位置与数据不在同一个磁盘（换入是重命名，跨盘会变成
  可能中断的复制）；系统不允许移动已安装的应用（脚本报告「没有改动」，不报告成回滚）。
- 界面：`ConnectionApplication.tsx` 的“应用更新”面板对 `darwin` 开放，文案里的“安装包”保持通用。
- 测试：`tests/mac-update.test.cjs`（清单解析、基线判断、安装计划）；
  `tests/mac-apply-update.test.cjs` 在 Linux 上用替身命令（`ditto`、`codesign`、`open` 等）把脚本的
  成功、健康检查失败后回滚、未改动前失败三条路径跑通。替身只证明流程，不证明 Mac 上的真实行为。

### M5 打包与发布脚本

- 核对 `electron-builder.config.cjs`、`check-package.cjs`、`test-packaged.cjs`、
  `verify-release-artifact.cjs` 的 Mac 路径与当前产物名一致；发现不一致就修。
- “Mac 包带 Mac 更新脚本”的断言放在 `tests/mac-update.test.cjs`。

逐项核对的结果（读代码并对照已安装的 electron-builder 26.18 源码，没有在 Mac 上构建）：

| 脚本或配置 | Mac 分支 | 结论 |
|---|---|---|
| `package.json` `build.mac` | 目标 dmg + zip、`hardenedRuntime`、产物名 `OC-${version}-mac-${arch}.${ext}` | 与官网合同（zip）、更新器、生命周期测试（dmg）用到的文件名一致 |
| `electron-builder.config.cjs` | 发布模式下 `notarize: true`、强制签名 | 不变。`release.test.cjs` 钉住了“发布配置不设 `signIgnore`”，所以没有加任何签名排除项 |
| 默认权利文件 | 未指定 `entitlements`，用 electron-builder 自带模板 | 模板含 `allow-jit`、`allow-unsigned-executable-memory`、`disable-library-validation`，内置 Python 加载自己的 `.so` 不需要额外权利 |
| 签名范围 | 签名器遍历 `OC.app/Contents` 下所有二进制文件 | 运行时目录里的解释器、每个 `.so` 都会被签名；字节码 `.pyc` 也算二进制文件，会逐个签名，耗时可能很长（交接清单 R14） |
| `build.mac.extraResources` | 追加到顶层列表之后 | 更新脚本进包且保留可执行位；Windows 的脚本也会进 Mac 包（无害，F6） |
| zip 的内容 | electron-builder 用 7za 打包，保留符号链接 | 顶层只有 `OC.app`，与更新脚本“恰好一个应用”的检查一致 |
| `scripts/build-runtime.cjs` | `macos-arm64` / `macos-x86_64` | 与 `build_bundle.py` 的目标名一致 |
| `scripts/check-package.cjs`、`test-packaged.cjs` | `dist/mac-arm64/OC.app`（arm64）、`dist/mac/OC.app`（x64） | 与 electron-builder 的输出目录一致 |
| `scripts/verify-release-artifact.cjs`、`export-owned-release.cjs` | 产物取 zip，应用取对应目录，签名检查走 `public-macos.cjs` | 一致 |
| `scripts/release-gate.cjs`、`check-release-environment.cjs` | 要求 `CSC_LINK`、`CSC_KEY_PASSWORD` 和三个 Apple 公证变量 | 一致 |
| `scripts/test-lifecycle.cjs`、`build-upgrade-fixture.cjs`、`lifecycle-tests/macos.cjs` | 用 dmg，升级包名 `OC-upgrade-<版本+1>-mac-<arch>.dmg` | 一致；公共部分已在 M6 修复 |
| `lifecycle-tests/public-macos.cjs`、`scripts/test-public-native-acquisition.cjs` | zip 用 `ditto -x -k` 解开，装进 `/Applications`，查签名、Gatekeeper、公证票据 | 一致；结束时的“正常退出”在未配置状态下不经过询问，与这次的关闭逻辑不冲突 |
| `scripts/check-interactive-lab.cjs`、`lib/interactive-acceptance.cjs` | Mac 车道的机器检查与隔离属性读取 | 代码完整；车道在 CI 中关闭（R10） |
| `scripts/package-validated-mac.cjs` | 复用 `0.2.0` 的原生载荷 | 已过时（R12） |
| `scripts/local-update/*` | 只支持 Windows | 这次不追（§1.3） |

### M6 测试脚手架（G13、G14）

- `lifecycle-tests/common.cjs` 改用现在的桥（`window.oc.server.invoke`），去掉已不存在的控件。
- `ui-tests/packaged.spec.cjs` 的更新入口检查对 Mac 开放。
- 界面合同测试增加 `darwin` 的布局断言（`ui-contract/macos-window.spec.ts`）。
- 新增 `ui-tests/macos.spec.cjs`：在 Mac 上用真实的主进程检查红绿灯位置、菜单、关闭后隐藏与程序坞
  唤回、程序坞菜单、隐藏状态下退出时的询问。其他系统上跳过。

### M7 运行时（G16）

- 按审计结果逐项处理 `deployment/native`、`desktop/` 中 Mac 会走到的 POSIX 分支。
  确认有问题的修；只是可疑的记进交接清单，等真机验证。
- 实际处理的四项：supervisor 消失后服务残留（新增 `parent_guard.py`，只在 Mac 上套用）；文件夹移动
  调用了 Mac 没有的 `renameat2`（改用 `renameatx_np`）；`/tmp`、`/var` 下的数据目录被当成符号链接拒绝
  （宿主把这几个系统别名写成真实位置）；Mac 包保留了无用的 pip 启动脚本。

### 实施结束时追加的验证（计划之外）

计划写的是“只做代码对齐和 Linux 上能跑的单元测试”。实施到最后发现开发机能做的比这多，就做了：

- 用这个分支真实构建了 macOS arm64 的受保护产品、完整的运行时目录和未签名的应用压缩包（交叉构建），
  并逐项核对了产物的结构；项目自己的静态链接检查和宿主的发布闸门对它通过。
- 对两份锁定的 Mac 版 CPython 归档运行了裁剪步骤，读了解释器的最低系统版本、签名和内置模块。
- 用打包器同样的参数对依赖锁做了两种 Mac 芯片的解析演练，由此发现 G17。
- 读了未签名包里的签名数据，确认更新器对预览版接受的签名状态与实际一致。

结果都记在交接清单 §2；构建方法记在验收步骤 §2b；构建出的包留在 `/home/kexing/oc-mac-preview/`。
这些都不等于在 Mac 上运行过。

### M8 文档

- `host/README.md`：补 Mac 的窗口、菜单、关闭、更新说明；顺手把 16 个因目录搬迁而失效的文档链接改对。
- 界面文案：卸载准备完成后的提示、全局快捷键的示例，在 Mac 上用 Mac 的说法。
- 新增 `docs/runbooks/oc-desktop-mac-acceptance.md`：有 Mac 环境后的验收步骤。
- `docs/briefs/mac-client-catchup-handoff.md`：交接清单。

## 4. 下一次再追的时候

为了让下一次不用从头梳理，这一次做了两件事。第一，客户端里每一处区别对待两个平台的代码都登记在
`frontend/client/host/tests/platform-ledger.json`，由 `platform-ledger.test.cjs` 守住：新增或改动平台专属
代码时测试失败，要求当场写明另一个平台怎么做，暂时不做的进 `deferred`。第二，把“差距从哪里来”固定成
一个可以重复的检查（运行时一侧不在台账范围内，用它）：

```sh
# 冻结点之后只在 Windows 分支里出现的代码
git diff <上次对齐的提交>..HEAD -- frontend/client/host | grep -nE "win32|powershell|\.exe|nsis"
# 界面里按平台写死的地方
grep -rnE 'platform (!==|===) "win32"|data-platform="win32"' frontend/client/src frontend/workspace/src
```

交接清单末尾记录本次对齐到的提交，下次从那里开始比较。
