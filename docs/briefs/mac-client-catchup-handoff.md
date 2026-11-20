# Mac 客户端对齐 Windows：交接清单

Date: 2026-11-20
Branch: `master`（由 `feat/mac-client-catchup` 快进合入，2026-11-20 按 Founder 要求推送，合入后的提交是 `406d6eaf`；Windows 的两项复核 T-W1、T-W2 是在合入之后补做，不是合入前）
Worktree: `.claude/worktrees/mac-catchup`
对齐到的 Windows 基线：客户端 `0.4.20`
计划：[mac-client-catchup-plan.md](mac-client-catchup-plan.md) · 验收步骤：[oc-desktop-mac-acceptance.md](../runbooks/oc-desktop-mac-acceptance.md) ·
决策记录：[ADR 0165（proposed）](../adr/0165-macos-client-follows-its-platform-and-updates-by-replacing-the-application.md)

## 0. 一句话

Mac 客户端在代码上追到了 Windows 当前的版本：窗口、菜单、关闭与后台、应用内更新、本机 OC 的运行时
都补齐了，Windows 的行为没有改。**这些代码没有在任何一台 Mac 上运行过**；开发机能做的验证都做了
（§2），必须在 Mac 上做的都列在 §3，有环境后照 runbook 执行。

## 1. 做了什么

提交号是 2026-11-20 最后一次变基后的；分支再变基或合并后会变，届时按提交标题对应。

| 内容 | 主要提交 | 对应计划 |
|---|---|---|
| 红绿灯按页面居中；工作区为红绿灯让位、顶栏可拖动；全屏时收回左上角；外壳出现前的页面也能拖动窗口 | `765d3b70` `2d0a679f` `abd56019` `a276e246` | M1 |
| Mac 标准菜单（关于/服务/隐藏、系统编辑角色、⌘W、窗口菜单）；没有窗口时的菜单 | `765d3b70` | M2 |
| 关闭最后一个窗口只隐藏；程序坞菜单；退出询问前先显示窗口；从程序坞回来时恢复所有被隐藏的窗口 | `765d3b70` `2a8aaa07` | M3 |
| 应用内更新：一份清单两个平台；`MacDesktopUpdater`；`mac-apply-update.sh`（换入、健康检查、数据保全、失败换回、被中断时换回）；Mac 包带上更新脚本；界面的「应用更新」面板对 Mac 开放 | `7f9cd1bf` `abd56019` `2a8aaa07` `f8d071a4` | M4 |
| 打包与发布脚本的 Mac 路径逐项核对（没有需要改的，记录在计划 M5） | `8236114b` | M5 |
| 生命周期测试的公共部分改用现在的桥（原来调用已不存在的 `window.oc.invoke`，**Windows 和 Mac 的 `test:lifecycle` 都会在第一步失败**）；真机测试用到的桥函数由单测保证存在；Mac 布局的浏览器测试；Mac 上运行的 Electron 流程；更新演练脚本 | `371979cd` `2d0a679f` `1b510f40` `2d938c8b` | M6 |
| 本机 OC 的运行时：supervisor 被强杀后服务不再残留；文件夹移动改用 Mac 的系统调用；`/tmp`、`/var` 下的数据目录不再被拒绝；Mac 包去掉无用的 pip 启动脚本；Mac 构建机的并行编译数有上限 | `f188ee5d` | M7 |
| 文档：`host/README.md` 的 macOS 一节和 16 个失效链接；Mac 验收 runbook；ADR 0165；`docs/TODO.md` 条目；界面文案（卸载提示、快捷键示例）用 Mac 的说法 | `a7693e75` `1b510f40` `8236114b` `21ae66d9` `60666585` | M8 |

新文件（Windows 不加载或不走到）：`host/lib/mac-chrome.cjs`、`mac-lifecycle.cjs`、`mac-updater.cjs`、
`host/scripts/mac-apply-update.sh`、`mac-update-rehearsal.sh`、`host/ui-tests/macos.spec.cjs`、
`deployment/native/parent_guard.py`；两份平台台账（`host/tests/platform-ledger.json`、
`deployment/native/platform-ledger.json`）及各自的测试。

实现完成后请一位没有参与实现的审查者通读了整个分支差异，专找 Windows 回归和 Mac 的逻辑错误。
结论：Windows 路径逐处等价，没有发现回归；Mac 侧发现 5 处问题，已全部修复并补了测试（`2a8aaa07`）：
应用退出后更新脚本可能无声结束、未上传的 Mac 安装包被报成清单损坏、清单范围的类型检查变宽、
从程序坞回来只恢复一个窗口、进程匹配范围过宽。

那次审查之后的提交（被中断时换回、全屏、演练脚本、两份台账）又请同样独立的审查者读了第二轮（第一次尝试因用量限额
中断，之后重新做完）。Windows 路径和样式优先级没有发现问题；更新脚本里发现 7 处，已全部修复并补了测试：
被中断并换回的升级此前不会显示给用户（现在有独立的 `interrupted` 状态和提示）、拒绝升级时可能在旧进程
退出前就重新打开应用、中断处理里一次移动没有检查结果、三处重新打开没带自定义数据目录、脚本自己不检查
是否同一磁盘、结果已定但回执未写完时被中断会留下过期回执、台账测试把测试文件也算了进去。

最后我把没法在这里运行的三样东西对照真实代码逐条读了一遍，又改了几处：Mac 界面流程里两处会时好时坏的
等待（认领轮询期间退出、新窗口还没发布命令就点退出）；验收步骤里的工作目录、依赖安装、先后顺序，以及
签名一节误用了只能在 `master` 上跑的发布校验命令；更新器在退出前补查了脚本会拒绝的两种情况（回执或事务
目录是符号链接），并把工具报错换成产品自己的说法。

### 1.1 改到了两边共用的代码（Windows 需要复核的全部清单）

| 文件 | 改动 | 为什么对 Windows 无影响 | 依据 |
|---|---|---|---|
| `host/lib/update.cjs` `parseRelease` | 重写为两种范围、按平台取包 | `windows-first` 的校验条件和报错文字不变。Windows 上结果不同的输入只有两种：`all-desktop` 清单现在能解析（本意）；非 x64 的 Windows 报错文字多了「和 Mac」（主进程在那种机器上不调用） | 原有 `update.test.cjs` 全部原样通过；审查者逐输入比对 |
| `host/lib/desktop-updater.cjs` | `lastUpdateResult` 多一个带默认值的参数；多导出一个函数；回执状态多认一个 `interrupted`，但只在 Mac 的回执格式下接受 | 默认值就是原来写死的值；Windows 格式的回执带这个状态时照旧被拒绝 | 原有测试通过；`mac-update.test.cjs` 断言 Windows 不接受 |
| `host/main.cjs` | 更新器由 `createDesktopUpdater` 选择；关闭逻辑走 `closeIntent`；询问对话框包了一层；启动检查条件改为「更新器支持本平台」；新增一个只读的窗口状态请求 | `win32` 下分别得到原来的类、原来的分支、原来的对话框、原来的条件；新请求只有 Mac 的界面会发 | `mac-lifecycle.test.cjs`、`mac-update.test.cjs` 对 `win32` 的断言；`release.test.cjs` 里钉住的 Windows 文案未变 |
| `host/preload.cjs` | 多一个成员 `windowState` | 界面只在 `darwin` 上使用它 | 浏览器测试断言 Windows 不监听 |
| `host/lib/command-menu.cjs` | `commandMenuTemplate` 多一个平台参数 | 非 `darwin` 走原来的代码 | `command-menu.test.cjs` 逐字段断言 Windows 菜单与原来相同 |
| `host/lib/policy.cjs`、`global-shortcut.cjs` | 自定义数据目录经过 `macSystemPath`；快捷键被拒时的示例按平台 | 非 `darwin` 原样返回、原文案 | `policy.test.cjs`、`native-desktop.test.cjs` |
| `host/package.json` | 新增 `build.mac.extraResources` | 只在 Mac 目标生效 | `mac-update.test.cjs` 断言 Windows 脚本位置不变 |
| `client/src` 的 `App.tsx`、`main.tsx`、两个样式文件、`ConnectionApplication.tsx`、`native.ts`；`workspace/src/app/chrome/DesktopSettings.tsx` | Mac 规则与元素；更新面板的平台判断；状态多一个可选字段；卸载提示和快捷键占位符按平台 | 样式都限定在 `data-platform="darwin"`；元素只在 `darwin` 渲染；Windows 文案原样 | 浏览器测试钉住 Windows 的布局数值，并确认 Windows 不渲染拖动条、不带全屏标记 |
| `client/vite.config.ts` | 开发服务器不再监视 `host/dist`、`host/build`、`host/app` | 只影响开发服务器，不进任何产物；这三个目录都是构建输出，没有需要热更新的源码 | 界面合同测试 94 项通过；计时检查在产物在场时 7 次全过 |
| `lifecycle-tests/common.cjs`、`ui-tests/packaged.spec.cjs` | 见上表 M6 | **会改变 Windows 真机测试的行为**（从必然失败变为应当通过） | 只能在 Windows 真机确认，见 T-W1 |
| `deployment/native/supervisor.py` | 启动命令经过 `_command` | 非 `darwin` 返回原命令 | `test_parent_guard`；`test_native_runtime` 48 项通过 |
| `storage/files.py` | 选择系统调用的部分抽成函数 | Linux 仍是 `renameat2` 和原标志位；Windows 不走这里 | `test_local` 在 Linux 上真实执行 |
| `deployment/native/build_bundle.py`、`protect.py` | Mac 分支；`/proc` 不存在时的回退 | Windows 上 `os.sysconf` 不存在，回退被跳过，结果同原来 | `test_build_bundle` |

## 2. 开发机上验证过的（Linux arm64）

| 项 | 结果 |
|---|---|
| 客户端宿主单测 `npm --prefix frontend/client/host test` | 189 项通过（开工前基线 125 项，全部仍通过） |
| 其中更新脚本 `mac-apply-update.test.cjs` | 28 项通过，`sh`（dash）和 `bash --posix` 各跑一遍，路径里带空格。**用的是替身工具**（见下） |
| 客户端 `tsc -b`、`oxlint`、架构边界、`vite build`、产物检查 | 全部通过 |
| 共享工作区包 `tsc -b`、lint、单测 | 通过（98 项）；Web 包 `tsc -b` 通过 |
| 界面合同测试（Chromium，97 项） | 94 通过，3 跳过。`resource-stream.spec.ts` 要起一个真实的 Python 服务，需设 `OC_DESKTOP_PYTHON` 指向装了产品依赖的解释器，否则它会失败 |
| 其中 `macos-window.spec.ts` | 10 项通过；截图在 `frontend/client/output/macos-window/` |
| `deployment.tests.test_parent_guard` | 7 项通过，用真实进程：强杀 supervisor 后服务先被要求停止再退出 |
| `deployment.tests.test_native_runtime` | 48 项通过 |
| `test_build_bundle`、`test_protect` | 22 项（6 跳过，需要 uv 和平台归档） |
| `storage.providers.local.test_local` | 6 项通过 |
| Mac 依赖能否装齐 | 用打包器同样的参数做解析演练（不下载、不安装）：Apple 芯片通过；Intel 不通过，见 R13 |
| 完整的 Mac 运行时目录 | 用项目的打包器 `build_bundle.py` 为 macOS arm64 构建了应用要携带的整个运行时（157 MB：依赖 63M、产品 55M、解释器 38M），依赖包是按锁文件从索引下载的 Mac 版本。对它跑了宿主自己的发布闸门（通过）、宿主启动运行时用的路径逻辑（`python/bin/python3` 是指向 `python3.12` 的符号链接，三个模块搜索路径都在）、静态链接检查（通过）；逐个读了里面的 22 个二进制文件：全部含 arm64、最低系统 macOS 11.0、不依赖系统和包以外的库；有两个通用二进制文件的 Intel 半边没有签名，Apple 芯片的半边有，不影响运行。构建时 Web 界面目录用客户端的构建产物顶替，只为满足“必须带界面”的检查 |
| Mac 版 CPython 的裁剪 | 对项目锁定的真实归档（`cpython-3.12.16 aarch64-apple-darwin`）运行了打包器的裁剪步骤：`python/bin` 里的 `pip`、`idle3`、`2to3`、`pydoc3` 启动脚本被去掉，留下 `python3`（指向 `python3.12` 的符号链接，运行时和更新脚本都用它）；解释器不依赖 `libpython3.12.dylib` 得到证实后该库被去掉；体积从 67M 降到 28M |
| Mac 版解释器本身 | 读取两份锁定归档里的解释器（Mach-O）：arm64 版最低系统 macOS 11.0、自带临时签名；Intel 版最低系统 10.15、没有签名（Intel 不强制）。两者都把 `sqlite3`、`ctypes`、`fcntl`、`ssl` 编在解释器里，裁剪后仍在——更新脚本的数据保全检查和 Mac 的文件夹移动调用正依赖它们。Electron 42 要求 macOS 12，所以解释器的下限不构成限制 |
| 受保护的产品能否为 Mac 构建 | 用这个分支的代码真实构建了 macOS arm64 的受保护产品（交叉编译，160 秒）：708 个模块编进一个 55 MB 的原生库，14 个保持字节码，产品目录里没有 Python 源码；新模块 `deployment/native/parent_guard.py` 和改过的 `supervisor.py`、`storage/files.py` 都在库里。项目自己的静态检查 `check_native_linkage.py` 对它通过：CPU 类型正确、导出 709 个初始化函数与回执一致、用到的 288 个 Python 符号在裁剪后的 Mac 解释器里都有、只依赖系统库、带签名、最低系统 macOS 11.0。另外从暂存出的源码产品目录用 `python -m deployment.native.parent_guard` 启动成功。**没有做的是在 Mac 上加载这个库**——那只能在真机上做（T-M2） |
| `desktop/runtime_tests` | 62 项（2 跳过） |
| 官网 `official/site` 单测（其中有读取客户端更新合同的） | 55 通过，1 跳过；这次没有改官网的任何文件 |
| ADR 校验、文档生命周期自检、四层文档导航检查、`tools/check_comment_hygiene.py` | 全部通过 |

没有运行的：

- `host/ui-tests`（Electron 界面流程，包括新写的 `macos.spec.cjs`）。在开发机上试过让 Electron 无显示运行，
  进程在启动时崩溃，没有可用的显示环境，放弃。这些流程要在有桌面的机器上跑。
- 任何打包、任何真机流程。

`tree 10000 rows … below 50ms long tasks` 这一项在实施过程中时过时不过，起初我以为是机器负载。最后查清了：
它测的页面里没有这个分支改过的任何代码，但在 worktree 里构建过安装包之后，`frontend/client/host` 下多出
七千多个构建产物文件，开发服务器会监视它们，所有页面都变慢，这项检查就在临界线上摆动（同一时刻纯 `master`
7 次全过，这个分支 7 次过 5 次；把产物挪走后 7 次全过）。已让开发服务器忽略这三个产物目录（`vite.config.ts`），
产物在场时也是 7 次全过。这个问题与平台无关，在 Windows 上构建过安装包的检出里同样会出现。

**替身测试证明了什么、没证明什么。** 更新脚本在 Linux 上用假的 `ditto`、`codesign`、`spctl`、`plutil`、
`open`、`ps` 和一个假的应用包运行。它证明步骤的顺序、换入与换回、被中断时的处理、回执的内容、参数校验。
它**没有**证明真实工具的输出格式和行为与假设一致；这些假设另外对照 Apple、Electron 的文档和已安装的
electron-builder 源码核对过一遍（§4 里标了哪些仍无法从文档确定）。

### 2.1 一个可以直接拿到 Mac 上试的包

验证过程中顺手在开发机上交叉构建出了一个真实的安装包，留着给第一次真机试用：

| 项 | 值 |
|---|---|
| 位置 | `/home/kexing/oc-mac-preview/OC-0.4.20-mac-arm64.zip`（仓库之外，旁边有校验文件和说明）；worktree 的 `frontend/client/host/dist/` 下也有一份 |
| 大小与校验 | 172,599,710 字节；SHA-256 `6fb5e364deb3d48f7fbae2e585fbf14d71173da3516fbf7cef9ddbfe625a7da5` |
| 来源 | 本分支提交 `824dbd5c8948`（变基到 `origin/master` `38b892c3` 之后重新构建；此后的提交只改文档）；运行时标识 `0.4.20-824dbd5c8948`；受保护构建（产品是原生库，没有 Python 源码）；带真实的 Web 界面和手册 |
| 适用 | 只适用于 Apple 芯片的 Mac，macOS 12 及以上 |
| 状态 | 未签名、未公证，**从未在 Mac 上运行过**。只用于试用和验收，不要分发 |

对它核对过的事实（都是读文件得出的）：压缩包顶层只有 `OC.app`，17 个符号链接都保留；`Info.plist` 里的名称、
标识、版本 `0.4.20`、最低系统 12.0、`contextoctopus` 协议都对；主程序在 `Contents/MacOS/OC`；
`Contents/Resources/updates/mac-apply-update.sh` 在包里、可执行、与源码逐字节相同，演练脚本没有进包；
应用归档里有三个 Mac 模块，界面的样式和代码里有这次加的 Mac 规则与文案；更新器对这个包算出的升级基线是
“可以原地升级”，更新脚本的清单探针读出的运行时标识正确。

同一目录下还有第二个包 `OC-0.4.21-mac-arm64.zip`（SHA-256
`90d6b39403ff44c45a7d618b3daf51c433c840792cde0a659246ee617df69458`）：代码和运行时完全相同，只是版本号加一，
做法和项目自己的升级演练包一样。它只为一件事存在——让应用内更新的演练（runbook §5 的 U1–U3）在 Mac 上
不需要任何构建工具：装 `0.4.20`，退出，用旁边的 `mac-update-rehearsal.sh` 指向 `0.4.21` 的包即可。

它是否能启动、界面是否如预期，是真机第一步要回答的。怎么构建的写在 runbook §2b，以后可以照做。

## 3. 必须在真实环境做的

按 [runbook](../runbooks/oc-desktop-mac-acceptance.md) 执行，这里只列项目和它回答的问题。

| # | 项 | runbook | 回答什么 |
|---|---|---|---|
| T-M1 | Mac 上跑单测 | §1 | `renameatx_np`、`parent_guard`、更新脚本在 bash 3.2 下第一次真实执行 |
| T-M2 | 构建开发包并 `dist:check`（没有 Mac 构建环境时，先用 §2.1 那个现成的包做 T-M3 到 T-M5） | §2、§2b | 受保护的 `_oc_native.so` 能否在 Mac 上加载（构建和进包已在开发机上确认） |
| T-M3 | 窗口、菜单、关闭：`test:ui`（含 `macos.spec.cjs` 7 项）和人工 W1–W20 | §3 | 这一轮的主要界面工作；自动部分先跑，失败时先判断是测试写错还是产品不对 |
| T-M4 | 本机 OC 运行时 N1–N6 | §4 | 服务不残留、文件夹移动、`/tmp` 数据目录、MCP |
| T-M5 | 应用内更新 U1–U10（用 `mac-update-rehearsal.sh`） | §5 | 换入、换回、数据保全、系统是否允许替换应用 |
| T-M6 | `test:packaged`、`test:lifecycle` | §6 | 安装、替换、卸载 |
| T-M7 | 签名与公证后的重做 | §7 | 强化运行时下内置 Python 能否运行；签名耗时；签名通道的更新 |
| T-W1 | **Windows** 上重跑 `test:lifecycle` 和 `test:packaged` | — | 修过的公共测试代码在 Windows 上是否通过 |
| T-W2 | **Windows** 上做一次常规的升级回归（`0.4.20` → 含本分支的版本） | `windows-central-oc-iteration-loop.md` | §1.1 的共用代码改动没有影响 Windows 更新 |

## 4. 已知风险与未决事项

| # | 事项 | 影响 | 建议 |
|---|---|---|---|
| R1 | **发布清单切换范围的顺序。** 已安装的 Windows 客户端（`0.4.20` 及更早）只认 `windows-first`；官网清单一旦改成 `all-desktop`，它们的应用内更新会报「清单身份无效」 | 老 Windows 客户端收不到更新 | 先发一个包含本分支的 Windows 版本（清单仍是 `windows-first`），等在用的 Windows 客户端都升上来，再发第一个 `all-desktop` 清单。期间 Mac 包可以构建和手动分发，但不进清单 |
| R2 | **macOS 13+ 的「App 管理」保护**可能不允许脚本移动「应用程序」里的 OC，尤其是没有团队标识的未签名包。文档没有明确说明整包重命名的情况 | 应用内更新在未签名包上可能总是失败 | 已处理失败路径：第一步被拒绝时报告「没有改动」并重新打开原应用。真机 U1 会直接回答能不能过；过不了时未签名预览版只能手动替换，签名版按团队标识应当允许 |
| R3 | **未签名开发包的签名状态（基本确认）。** 在开发机上用 electron-builder 真实打出了 macOS arm64 的未签名应用，并读了里面的签名数据：主程序、Electron 框架、内置 Python、产品原生库都带着链接器生成的临时签名（没有团队标识），整个应用没有资源封印。所以 `codesign -dv` 会报 `Signature=adhoc`，正是更新器对预览版接受的状态；而严格校验（`--verify --deep --strict`）在这种包上会失败——更新器对临时签名不要求通过它，这个取舍是对的。剩下没确认的只有 `codesign` 在这种包上的退出码 | 低 | runbook §2 的两条 `codesign` 命令和 U7 一并确认 |
| R4 | **未签名的包可能收不到系统通知。** 核对文档时查到：Electron 42 的通知改用系统新接口，要求应用已签名（来自 Electron 的变更说明，未在真机确认） | 预览版「窗口关了仍然收到通知」可能不成立 | W13 验证；签名后重做 |
| R5 | **强化运行时下的内置 Python。** 核对 electron-builder 源码的结果：签名器会遍历应用内所有二进制文件，默认权利模板含 `allow-jit`、`allow-unsigned-executable-memory`、`disable-library-validation`，所以解释器和每个 `.so` 都会带上同一团队的签名，加载不需要额外权利。没有在真机上签过 | 低；签名包里本机 OC 起不来时从这里查 | runbook §7 |
| R6 | 红绿灯位置是按顶栏高度算的（`x:14`，40px 顶栏 `y:12`，48px 顶栏 `y:16`），没有看过实际观感 | 观感 | W1、W2 |
| R7 | 更新脚本靠 `ps -axo pid=,comm=` 找本应用的残留进程；文档未写明 `comm` 一定是绝对路径 | 极端情况下漏掉残留进程 | U2 时看 `apply.log`；必要时改用别的查找方式 |
| R8 | Mac 的 `/bin/sh` 是 bash 3.2；脚本用到的写法逐项核对过，但没有在 3.2 上执行过 | 脚本语法 | T-M1 的 `mac-apply-update.test.cjs` 就是用它执行 |
| R9 | 带预发布后缀的版本号（如 `0.5.0-rc.1`）不能应用内升级，Mac 上会提示去官网下载 | 候选版本的升级体验 | 与 Windows 一致（Windows 的脚本同样只接受三段数字）；需要时两边一起放开 |
| R10 | CI 的 Mac 车道仍然关闭 | Mac 没有自动构建和自动验收 | 解冻方法见 §5 |
| R11 | 官网下载页仍显示 Mac「暂未提供」 | 符合现状 | 有签名并公证的包后按 §5 切换 |
| R12 | `scripts/package-validated-mac.cjs`（复用 `0.2.0` 原生载荷重新打包）已经用不上：原生运行时早已不同，它自己的校验会拒绝 | 无 | 这次只在 README 标注；有新的 Mac 基线后决定更新或删除 |
| R13 | **Intel Mac 的运行时现在构建不出来（已确认）。** 用打包器同样的参数对当前依赖锁做了解析演练：Apple 芯片全部能解析（含后来加入的 `watchfiles`）；Intel 卡在 `cryptography==50.0.0`——这个版本在 PyPI 上只发布了 Apple 芯片的 Mac 包，没有 Intel 的。它是唯一的阻塞项，去掉它其余都能解析。项目规定依赖只用二进制包，所以这不是换台机器能解决的 | Intel Mac 没有安装包；官网合同里的 `macos:x64` 目标和 `all-desktop` 范围要求的三个安装包凑不齐 | 需要你决定：(a) 不再支持 Intel Mac，把 `all-desktop` 改成 Windows + Apple 芯片两个包（要改官网合同、候选组装和客户端的清单解析，三处一起）；(b) 把 `cryptography` 降到还发布通用 Mac 包的版本（影响所有平台，要过安全评估）；(c) 只对 Intel Mac 允许从源码构建它（构建机要装 Rust，破例）。在决定之前先只做 Apple 芯片。补充事实（2026-11-20 查 PyPI）：上游从 `49.0.0`（2026-06）起不再发布 Intel Mac 的包，最后一个带的是 `48.0.1`；项目声明的范围是 `>=43,<51`，所以 (b) 在声明上可行，但等于把这个安全相关的依赖永久停在一个上游已不再为 Intel Mac 更新的版本上。上游已经放弃这个平台，我的建议是 (a)。选 (a) 要改的地方已经查清，量不大：发布范围的定义有三处必须一起改（官网 `src/release-contract.js`、`scripts/assemble-release-candidate.mjs`、客户端 `lib/update.cjs`），官网下载页的 Intel 选项（`src/download-view.js`），打包目标与锁定归档（`deployment/native/build_bundle.py`、`protect.py`、`locks/python.json`、宿主 `scripts/build-runtime.cjs`），宿主里按 `x64`/`arm64` 判断 Mac 的几处（更新器、发布校验、验收脚本），以及对应的六七个测试文件 |
| R14 | **签名可能很慢。** 签名器把运行时目录里每个二进制文件都单独签一次，字节码 `.pyc` 也算，数量上万。项目有意不设签名排除项（`release.test.cjs` 钉住了这一点），所以这次没有排除它们 | 签名构建耗时长，极端时超时 | T-M7 记录签名耗时；太慢时再决定是否为 `.pyc` 设排除（它们仍由应用整体的封印覆盖），那是一次要改掉现有约定的决定 |
| R15 | **未签名的包升级后可能要重新登录这台电脑。** 登录凭据用系统钥匙串加密；应用的签名每次构建都不同时，钥匙串可能弹出授权或拒绝读取。读不出来时客户端按「未登录」处理，文件不会被删除，重新授权即可 | 预览版升级后多一次授权；签名版没有这个问题 | U2 时记录升级后是否弹钥匙串、是否仍是已登录 |
| R16 | 更新在换入后被系统中断（注销、关机）时，脚本把原应用放回并写回执（状态 `interrupted`），但来不及做健康检查和数据保全检查 | 界面提示「上次升级被打断，已放回旧版本」；放回的应用没有被再次检查 | U6b 验证；下次启动时应用自己的启动检查会发现问题 |

### 4.1 顺带发现、这次没有改的（多数在 Windows 侧）

都是读代码得出的，没有在真机上确认。

| # | 发现 | 位置 | 建议 |
|---|---|---|---|
| F1 | **Windows 升级后可能换了一个浏览器配置目录。** 更新脚本重新打开应用时总是带 `--oc-state-root=<数据目录>`；主进程见到这个参数就把 `userData` 改到 `<数据目录>\browser-profile`，而登录凭据存在默认的 `%APPDATA%\OC`。如果成立，升级后的那一次启动看起来像没登录，再次正常启动才恢复 | `windows-apply-update.ps1` `Resume-Installed`；`main.cjs` 开头的 `productState` | 在 Windows 试点机上用默认数据目录升级一次，看升级后第一次启动是否仍是已登录。Mac 的脚本只在应用原本就用了自定义目录时才带这个参数 |
| F2 | **Windows 的工作区窗口可能拖不动。** 工作区的样式里没有任何拖动区域（连接页有）。Windows 用的是隐藏标题栏加系统按钮覆盖层 | `desktop-workspace-shell.css` | 在 Windows 上试着拖工作区顶栏。拖不动的话，把这次给 Mac 写的三条拖动规则的平台限定放开即可 |
| F3 | 命令面板把快捷键原样显示成 `Mod+K`，两个平台都是 | `workspace/src/app/chrome/WorkspaceCommandPalette.tsx` | 显示时把 `Mod` 换成 `Ctrl` 或 `⌘` |
| F4 | 旧的 MCP 启动脚本生成逻辑指向受保护包里已删除的源文件，也没有设置模块搜索路径 | `desktop/runtime.py` `ensure_mcp_launcher` | 只有旧的 `connect-agent` 动作会走到，宿主已不暴露这个动作；随 WSL 桥一起删除 |
| F5 | `storage/sqlite_backup.py` 依赖 `/proc/self/fd` | 只被运维工具使用，桌面备份不走它 | 要在 Mac 上跑运维工具时再处理 |
| F6 | Mac 包里也带着 `windows-apply-update.ps1`（顶层 `extraResources` 不分平台） | `host/package.json` | 无害；想清理时挪到 `build.win.extraResources`，同时改 `release.test.cjs` 里对应的断言 |
| F7 | supervisor 状态文件里记录的服务进程号，在 Mac 上是守护进程的；服务被信号结束时记录的退出码是 `128+信号` 而不是负数 | `deployment/native/supervisor.py` | 目前没有任何代码读取这两个值；以后有人读时注意 |

## 5. 以后要做的发布动作（这次都没做）

1. **已合入 master，尽快补做**：T-W1、T-W2 在 Windows 上通过（在下一个 Windows 版本发布之前）；Founder 看过 ADR 0165。
2. **解冻 CI 的 Mac 车道**：恢复 `b694616f` 改掉的四个工作流矩阵（`desktop-release-candidate.yml`、
   `desktop-release-stage.yml`、`public-native-acquisition-validate.yml`、
   `interactive-native-acceptance.yml`）和 `check-public-native-evidence.cjs` 里的车道表，并把
   `interactive-acceptance.test.cjs`、`public-acquisition.test.cjs` 的期望改回三个目标。需要 Actions 额度
   或自有的 Mac 构建机（`docs/runbooks/oc-desktop-owned-native-release.md`）。
3. **官网放出 Mac**：候选组装时设 `OC_DESKTOP_CANDIDATE_SCOPE=all-desktop`，清单要求 Windows、Apple 芯片、
   Intel 三个安装包。**先满足 R1 的顺序，并先就 R13 作出决定**：Intel 的包现在构建不出来，`all-desktop`
   这个范围就凑不齐；若决定不再支持 Intel，要先把这个范围改成两个包。稳定通道的自动更新元数据（`latest-mac.yml`）官网脚本已经会生成。
4. **签名资质**：Apple Developer ID 和公证凭据到位后做 runbook §7。
5. **验收通过后**：把 ADR 0165 改为 `accepted`，在 `docs/TODO.md` 的对应条目里收尾。

## 6. 下一次再追

**先看台账。** `frontend/client/host/tests/platform-ledger.json` 逐文件记录了客户端里每一处区别对待
Windows 和 Mac 的代码，以及另一个平台在那里怎么做。`platform-ledger.test.cjs` 在数量变化或新文件出现
平台分支时失败，要求当场写明另一个平台的处理；暂时不做的进 `deferred`。所以从现在起，下一次要追的
内容就是台账里的 `deferred` 加上台账测试被改动的记录（`git log -p -- frontend/client/host/tests/platform-ledger.json`），
不用再从头梳理。本机 OC 的运行时（Python）一侧有同样的一份：`deployment/native/platform-ledger.json`
和 `deployment/tests/test_platform_ledger.py`，逐文件记录每一处判断操作系统的代码和 Mac 在那里走哪条路。
下面的命令是台账之外的兜底。

这次对齐到 `origin/master` `38b892c3`（客户端 `0.4.20`）。下一次从这里开始比较：

```sh
BASE=406d6eaf   # 本次对齐合入 master 后的提交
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
（哪怕是「不支持，原因是…」），这样差距就不会再攒成一大块（ADR 0165 第 11 条）。

这次明确没追、下次优先考虑的两项：Windows Field Lab 的 Mac 版（观察与远程升级脚本，连同中心 OC 里接收
回报的部分，需要先有一台 Mac 试点机）；`scripts/local-update` 的 Mac 版（稳定通道自动更新的本机演练）。

## 7. 回执

（Mac 和 Windows 真机验证的人在这里追加：日期、机器、每一项的结果、没通过项的现象与日志位置。）
