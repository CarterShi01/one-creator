# Mac 客户端对齐 Windows：交接清单

Date: 2026-11-20
Branch: `feat/mac-client-catchup`（基于 `origin/master` `cb13e4b2`，8 个提交：下表 7 个加这份文档，**只在本地，没有推送，没有合并**）
Worktree: `.claude/worktrees/mac-catchup`
对齐到的 Windows 基线：客户端 `0.4.20`
计划：[mac-client-catchup-plan.md](mac-client-catchup-plan.md) · 验收步骤：[oc-desktop-mac-acceptance.md](../runbooks/oc-desktop-mac-acceptance.md)

## 0. 一句话

Mac 客户端在代码上追到了 Windows 当前的版本：窗口、菜单、关闭与后台、应用内更新、本机 OC 的运行时
都补齐了，Windows 的行为没有改。**这些代码没有在任何一台 Mac 上运行过**；开发机能做的验证都做了
（§2），必须在 Mac 上做的都列在 §3，有环境后照 runbook 执行。

## 1. 做了什么

| 提交 | 内容 | 对应计划 |
|---|---|---|
| `9fcddc17` | 红绿灯按页面居中；工作区为红绿灯让位、顶栏可拖动；Mac 标准菜单（关于/服务/隐藏、系统编辑角色、⌘W、窗口菜单）；关闭最后一个窗口只隐藏；程序坞菜单；退出询问前先显示窗口 | M1 M2 M3 |
| `28be99c8` | 应用内更新：发布清单同时接受 `windows-first` 和 `all-desktop`；`MacDesktopUpdater`；`mac-apply-update.sh`（换入、健康检查、数据保全、失败换回）；Mac 包带上更新脚本；界面的「应用更新」面板对 Mac 开放 | M4 M5 |
| `4faaed82` | 生命周期测试的公共部分改用现在的桥（原来调用已不存在的 `window.oc.invoke`，**Windows 和 Mac 的 `test:lifecycle` 都会在第一步失败**）；打包冒烟测试检查 Mac 的更新入口；新增一个单测，保证真机测试里用到的桥函数都真实存在 | M6 |
| `1db2c91f` | 本机 OC 的运行时：supervisor 被强杀后服务不再残留（Mac 专用的 `parent_guard`）；文件夹移动改用 Mac 的 `renameatx_np`；`/tmp`、`/var` 下的数据目录不再被当成符号链接拒绝；Mac 包里去掉无用的 pip 启动脚本；Mac 构建机的并行编译数有上限 | M7 |
| `9738c632` | 在真实浏览器里检查 Mac 布局（7 项），并修掉因此发现的两个问题：平台标记撞名、产品名被截断 | M6 |
| `f34a0b2e` | `host/README.md` 的 macOS 一节；Mac 验收 runbook | M8 |
| `caa5e9ce` | 对照官方文档核对后收紧三处：系统不让动应用时报告「没有改动」而不是「已回滚」；安装位置与数据不在同一磁盘时不提供应用内升级；备用拖动条改成真实元素 | M4 |

新文件（Windows 不加载或不走到）：`host/lib/mac-chrome.cjs`、`mac-lifecycle.cjs`、`mac-updater.cjs`、
`host/scripts/mac-apply-update.sh`、`deployment/native/parent_guard.py`。

### 1.1 改到了两边共用的代码（Windows 需要复核的全部清单）

| 文件 | 改动 | 为什么对 Windows 无影响 | 依据 |
|---|---|---|---|
| `host/lib/update.cjs` `parseRelease` | 重写为两种范围、按平台取包 | `windows-first` 的校验条件和报错文字不变 | 原有 `update.test.cjs` 全部原样通过；新增 3 项 |
| `host/lib/desktop-updater.cjs` | `lastUpdateResult` 多一个带默认值的参数；多导出两个函数 | 默认值就是原来写死的值 | 原有测试通过 |
| `host/main.cjs` | 更新器由 `createDesktopUpdater` 选择；关闭逻辑走 `closeIntent`；询问对话框包了一层；启动检查条件改为「更新器支持本平台」 | `win32` 下分别得到原来的类、原来的分支、原来的对话框、原来的条件 | `mac-lifecycle.test.cjs`、`mac-update.test.cjs` 对 `win32` 的断言；`release.test.cjs` 里钉住的 Windows 文案未变 |
| `host/lib/command-menu.cjs` | `commandMenuTemplate` 多一个平台参数 | 非 `darwin` 走原来的代码 | `command-menu.test.cjs` 逐字段断言 Windows 菜单与原来相同 |
| `host/lib/policy.cjs` | 自定义数据目录经过 `macSystemPath` | 非 `darwin` 原样返回 | `policy.test.cjs` |
| `host/package.json` | 新增 `build.mac.extraResources` | 只在 Mac 目标生效 | `mac-update.test.cjs` 断言 Windows 脚本位置不变 |
| `client/src/App.tsx`、`desktop-workspace-shell.css`、`ConnectionApplication.tsx`、`native.ts` | Mac 规则与元素；更新面板的平台判断；状态多一个可选字段 | 样式都限定在 `data-platform="darwin"`；元素只在 `darwin` 渲染 | 浏览器测试钉住 Windows 的布局数值，并确认 Windows 不渲染拖动条 |
| `lifecycle-tests/common.cjs`、`ui-tests/packaged.spec.cjs` | 见 `4faaed82` | **会改变 Windows 真机测试的行为**（从必然失败变为应当通过） | 只能在 Windows 真机确认，见 T-W1 |
| `deployment/native/supervisor.py` | 启动命令经过 `_command` | 非 `darwin` 返回原命令 | `test_parent_guard`；`test_native_runtime` 48 项通过 |
| `storage/files.py` | 选择系统调用的部分抽成函数 | Linux 仍是 `renameat2` 和原标志位；Windows 不走这里 | `test_local` 在 Linux 上真实执行 |
| `deployment/native/build_bundle.py`、`protect.py` | Mac 分支；`/proc` 不存在时的回退 | Windows 上 `os.sysconf` 不存在，回退被跳过，结果同原来 | `test_build_bundle` |

## 2. 开发机上验证过的（Linux arm64）

| 项 | 结果 |
|---|---|
| 客户端宿主单测 `npm --prefix frontend/client/host test` | 175 项通过（开工前基线 125 项，全部仍通过） |
| 其中更新脚本 `mac-apply-update.test.cjs` | 19 项通过，`sh`（dash）和 `bash --posix` 各跑一遍。**用的是替身工具**（见下） |
| 客户端 `tsc -b`、`oxlint`、架构边界、`vite build`、产物检查 | 全部通过 |
| 界面合同测试（Chromium，94 项） | 91 通过，3 跳过。`resource-stream.spec.ts` 要起一个真实的 Python 服务，需设 `OC_DESKTOP_PYTHON` 指向装了产品依赖的解释器，否则它会失败 |
| 其中 `macos-window.spec.ts` | 7 项通过；截图在 `frontend/client/output/macos-window/` |
| `deployment.tests.test_parent_guard` | 7 项通过，用真实进程：强杀 supervisor 后服务先被要求停止再退出 |
| `deployment.tests.test_native_runtime` | 48 项通过 |
| `test_build_bundle`、`test_protect` | 22 项（6 跳过，需要 uv 和平台归档） |
| `storage.providers.local.test_local` | 6 项通过 |
| `desktop/runtime_tests` | 62 项（2 跳过） |
| `tools/check_comment_hygiene.py` | clean |

没有运行的：`host/ui-tests`（Electron 界面流程，需要 Electron 二进制和显示环境）、任何打包、任何真机流程。

`tree 10000 rows … below 50ms long tasks` 这一项对机器负载敏感：开发机负载高时失败过（两核机器、负载 5.8），
负载降下来后单独重跑 3 次都通过，它的测试页也不包含这次的改动。

**替身测试证明了什么、没证明什么。** 更新脚本在 Linux 上用假的 `ditto`、`codesign`、`spctl`、`plutil`、
`open`、`ps` 和一个假的应用包运行。它证明步骤的顺序、换入与换回、回执的内容、参数校验。它**没有**证明
真实工具的输出格式和行为与假设一致；这些假设另外对照 Apple 和 Electron 的文档核对过一遍（§4 R 项里
标了哪些仍无法从文档确定）。

## 3. 必须在真实环境做的

按 [runbook](../runbooks/oc-desktop-mac-acceptance.md) 执行，这里只列项目和它回答的问题。

| # | 项 | runbook | 回答什么 |
|---|---|---|---|
| T-M1 | Mac 上跑单测 | §1 | `renameatx_np`、`parent_guard`、更新脚本在 bash 3.2 下第一次真实执行 |
| T-M2 | 构建开发包并 `dist:check` | §2 | Mac 运行时能否构建；受保护的 `_oc_native.so` 能否加载；更新脚本是否进包 |
| T-M3 | 窗口、菜单、关闭 W1–W20 | §3 | 这一轮的主要界面工作 |
| T-M4 | 本机 OC 运行时 N1–N6 | §4 | 服务不残留、文件夹移动、`/tmp` 数据目录、MCP |
| T-M5 | 应用内更新 U1–U10 | §5 | 换入、换回、数据保全、系统是否允许替换应用 |
| T-M6 | `test:packaged`、`test:lifecycle` | §6 | 安装、替换、卸载 |
| T-M7 | 签名与公证后的重做 | §7 | 强化运行时下内置 Python 能否运行；签名通道的更新 |
| T-W1 | **Windows** 上重跑 `test:lifecycle` 和 `test:packaged` | — | `4faaed82` 修的公共测试代码在 Windows 上是否通过 |
| T-W2 | **Windows** 上做一次常规的升级回归（`0.4.20` → 含本分支的版本） | `windows-central-oc-iteration-loop.md` | §1.1 的共用代码改动没有影响 Windows 更新 |

## 4. 已知风险与未决事项

| # | 事项 | 影响 | 建议 |
|---|---|---|---|
| R1 | **发布清单切换范围的顺序。** 已安装的 Windows 客户端（`0.4.20` 及更早）只认 `windows-first`；官网清单一旦改成 `all-desktop`，它们的应用内更新会报「清单身份无效」 | 老 Windows 客户端收不到更新 | 先发一个包含本分支的 Windows 版本（清单仍是 `windows-first`），等在用的 Windows 客户端都升上来，再发第一个 `all-desktop` 清单。期间 Mac 包可以构建和手动分发，但不进清单 |
| R2 | **macOS 13+ 的「App 管理」保护**可能不允许脚本移动「应用程序」里的 OC，尤其是没有团队标识的未签名包。文档没有明确说明整包重命名的情况 | 应用内更新在未签名包上可能总是失败 | 已处理失败路径：第一步被拒绝时报告「没有改动」并重新打开原应用。真机 U1 会直接回答能不能过；过不了时未签名预览版只能手动替换，签名版按团队标识应当允许 |
| R3 | **未签名开发包的签名状态。** electron-builder 在没有证书时不做签名（不是临时签名）。代码把 `Signature=adhoc` 和「完全没有签名」都当作预览版允许的状态，其余视为无效 | 若实际读到的是第三种状态，预览版更新会被拒绝 | runbook §2 记录 `codesign` 输出，U7 核对。需要确定状态时可给预览版设 `mac.identity: "-"`（临时签名），但配合强化运行时要加 `disable-library-validation` 权利，未验证，所以这次没改 |
| R4 | **未签名的包可能收不到系统通知。** 核对文档时查到：Electron 42 的通知改用系统新接口，要求应用已签名（来自 Electron 的变更说明，未在真机确认） | 预览版「窗口关了仍然收到通知」可能不成立 | W13 验证；签名后重做 |
| R5 | **强化运行时下的内置 Python。** 签名构建启用了 `hardenedRuntime`，包内 Python 解释器和全部 `.so` 必须带同一团队的签名才能加载；Python 构建本身不签名，依赖 electron-builder 遍历签名 | 签名包里本机 OC 可能起不来 | runbook §7；起不来时加权利文件或单独签名运行时目录 |
| R6 | 红绿灯位置是按顶栏高度算的（`x:14`，40px 顶栏 `y:12`，48px 顶栏 `y:16`），没有看过实际观感；全屏时侧栏顶部会留白 | 观感 | W1、W2、W6 |
| R7 | 更新脚本靠 `ps -axo pid=,comm=` 找本应用的残留进程；文档未写明 `comm` 一定是绝对路径 | 极端情况下漏掉残留进程 | U2 时看 `apply.log`；必要时改用别的查找方式 |
| R8 | Mac 的 `/bin/sh` 是 bash 3.2；脚本用到的写法逐项核对过，但没有在 3.2 上执行过 | 脚本语法 | T-M1 的 `mac-apply-update.test.cjs` 就是用它执行 |
| R9 | 带预发布后缀的版本号（如 `0.5.0-rc.1`）不能应用内升级，Mac 上会提示去官网下载 | 候选版本的升级体验 | 与 Windows 一致（Windows 的脚本同样只接受三段数字）；需要时两边一起放开 |
| R10 | CI 的 Mac 车道仍然关闭 | Mac 没有自动构建和自动验收 | 解冻方法见 §5 |
| R11 | 官网下载页仍显示 Mac「暂未提供」 | 符合现状 | 有签名并公证的包后按 §5 切换 |
| R12 | `scripts/package-validated-mac.cjs`（复用 `0.2.0` 原生载荷重新打包）已经用不上：原生运行时早已不同，它自己的校验会拒绝 | 无 | 这次只在 README 标注；有新的 Mac 基线后决定更新或删除 |
| R13 | Mac 依赖的二进制包可用性只做过 arm64 的解析演练，x64 没做过，且早于 `watchfiles` 加入 | Intel Mac 的运行时可能构建不出来 | T-M2 在 Intel 机器上回答 |

### 4.1 顺带发现、这次没有改的（多数在 Windows 侧）

都是读代码得出的，没有在真机上确认。

| # | 发现 | 位置 | 建议 |
|---|---|---|---|
| F1 | **Windows 升级后可能换了一个浏览器配置目录。** 更新脚本重新打开应用时总是带 `--oc-state-root=<数据目录>`；主进程见到这个参数就把 `userData` 改到 `<数据目录>\browser-profile`，而登录凭据存在默认的 `%APPDATA%\OC`。如果成立，升级后的那一次启动看起来像没登录，再次正常启动才恢复 | `windows-apply-update.ps1` `Resume-Installed`；`main.cjs` 第 44 行附近 | 在 Windows 试点机上用默认数据目录升级一次，看升级后第一次启动是否仍是已登录。Mac 的脚本只在应用原本就用了自定义目录时才带这个参数 |
| F2 | **Windows 的工作区窗口可能拖不动。** 工作区的样式里没有任何拖动区域（连接页有）。Windows 用的是隐藏标题栏加系统按钮覆盖层 | `desktop-workspace-shell.css` | 在 Windows 上试着拖工作区顶栏。拖不动的话，把这次给 Mac 写的三条规则的平台限定放开即可 |
| F3 | `host/README.md` 里早先的文档链接还是 `../docs/…`，宿主目录搬家后应为 `../../../docs/…` | `host/README.md` 第 43–51 行等 | 顺手修 |
| F4 | 旧的 MCP 启动脚本生成逻辑指向受保护包里已删除的源文件，也没有设置模块搜索路径 | `desktop/runtime.py` `ensure_mcp_launcher` | 只有旧的 `connect-agent` 动作会走到，宿主已不暴露这个动作；随 WSL 桥一起删除 |
| F5 | `storage/sqlite_backup.py` 依赖 `/proc/self/fd` | 只被运维工具使用，桌面备份不走它 | 要在 Mac 上跑运维工具时再处理 |
| F6 | Mac 包里也带着 `windows-apply-update.ps1`（顶层 `extraResources` 不分平台） | `host/package.json` | 无害；想清理时挪到 `build.win.extraResources`，同时改 `release.test.cjs` 里对应的断言 |

## 5. 以后要做的发布动作（这次都没做）

1. **合并前**：T-W1、T-W2 在 Windows 上通过。
2. **解冻 CI 的 Mac 车道**：恢复 `b694616f` 改掉的四个工作流矩阵（`desktop-release-candidate.yml`、
   `desktop-release-stage.yml`、`public-native-acquisition-validate.yml`、
   `interactive-native-acceptance.yml`）和 `check-public-native-evidence.cjs` 里的车道表，并把
   `interactive-acceptance.test.cjs`、`public-acquisition.test.cjs` 的期望改回三个目标。需要 Actions 额度
   或自有的 Mac 构建机（`docs/runbooks/oc-desktop-owned-native-release.md`）。
3. **官网放出 Mac**：候选组装时设 `OC_DESKTOP_CANDIDATE_SCOPE=all-desktop`，清单里就有两个 Mac zip。
   **先满足 R1 的顺序**。
4. **签名资质**：Apple Developer ID 和公证凭据到位后做 runbook §7。

## 6. 下一次再追

这次对齐到 `origin/master` `cb13e4b2`（客户端 `0.4.20`）。下一次从这里开始比较：

```sh
BASE=cb13e4b2   # 合并后换成本分支合入 master 的那个提交
# 之后只出现在 Windows 分支里的宿主代码
git diff $BASE..origin/master -- frontend/client/host ':!frontend/client/host/package-lock.json' \
  | grep -nE '^\+.*(win32|powershell|\.exe|nsis|APPDATA|Authenticode)'
# 界面里按平台写死的地方
grep -rnE 'platform (!==|===) "win32"|data-platform="win32"|includes\(host\.platform\)' \
  frontend/client/src frontend/workspace/src
# 运行时里新的平台分支
git diff $BASE..origin/master -- deployment/native desktop storage | grep -nE '^\+.*(os\.name|sys\.platform|"nt"|win32)'
```

每一处命中问三件事：Mac 上有没有对应的东西要做；现有的 Mac 分支是否还成立；有没有共用代码被改成了
只对 Windows 成立。以后给 Windows 加平台专属功能时，顺手在同一个提交里给 Mac 留一个明确的分支
（哪怕是「不支持，原因是…」），这样差距就不会再攒成一大块。

## 7. 回执

（Mac 和 Windows 真机验证的人在这里追加：日期、机器、每一项的结果、没通过项的现象与日志位置。）
