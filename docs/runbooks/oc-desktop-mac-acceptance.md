# Mac 客户端验收步骤

Date: 2026-11-20
对应代码：`feat/mac-client-catchup`（见 [交接清单](../briefs/mac-client-catchup-handoff.md)）
对应设计：[对齐计划](../briefs/mac-client-catchup-plan.md)

这份步骤给第一次拿到 Mac 环境的人用。Mac 侧的代码是对照文档写的，**一行都没有在 Mac 上运行过**；
下面每一步都写了做法和通过标准，没通过的记下现象，不要绕过。

需要两台机器更好：一台 Apple 芯片，一台 Intel。只有一台时先做 Apple 芯片。
不要在自己日常用的账户里做第 5、6 节：用一个新建的 macOS 用户，或一台可以重置的机器。

## 0. 准备

| 项 | 要求 |
|---|---|
| macOS | 12 或更新（Electron 42 的下限） |
| 工具 | Node.js 22、Python 3.12、`uv==0.13.7`、Xcode 命令行工具（`codesign`、`otool`） |
| 源码 | 本分支；`python3 ops/source_manager.py prepare --id contexture`；`uv pip install -r pyproject.toml`（装进一个 Python 3.12 虚拟环境，下面的 `python3` 都指它） |
| 位置 | 所有命令都在仓库根目录执行；构建产物在 `frontend/client/host/dist/`，下文简写为 `$DIST` |
| 状态 | `~/.oc` 不存在；`/Applications/OC.app` 不存在 |

## 1. 单元测试（约 2 分钟）

```sh
export DIST=$PWD/frontend/client/host/dist
npm ci --prefix frontend/client/host
npm --prefix frontend/client/host test
python3 -m unittest discover -s desktop/runtime_tests -v
python3 -m unittest deployment.tests.test_parent_guard deployment.tests.test_platform_ledger \
  deployment.tests.test_native_runtime deployment.tests.test_build_bundle storage.providers.local.test_local -v
```

通过标准：全部通过。特别看这三项，它们在 Linux 上只能部分验证：

- `test_parent_guard`：Mac 上是真实语义（父进程消失后 `getppid()` 变成 1）。
- `test_local` 的 `test_a_directory_is_never_moved_over_an_existing_one`：Mac 上第一次真正调用
  `renameatx_np`。
- `tests/mac-apply-update.test.cjs`：仍然用替身工具，但这次由 Mac 的 `/bin/sh`（bash 3.2）解释脚本。
  确认它没有被跳过（需要 `python3` 和 `tar` 在 `PATH` 上）。

## 2. 构建开发包

```sh
npm --prefix frontend/workspace ci
npm --prefix frontend/client ci && npm --prefix frontend/client run build
npm --prefix frontend/web ci && npm --prefix frontend/web run build
CSC_IDENTITY_AUTO_DISCOVERY=false npm --prefix frontend/client/host run dist
npm --prefix frontend/client/host run dist:check
```

`CSC_IDENTITY_AUTO_DISCOVERY=false` 保证开发包不会被钥匙串里碰巧存在的证书签名。

通过标准：

- `$DIST` 下有 `OC-<版本>-mac-<arm64|x64>.zip` 和 `.dmg`。
- `dist:check` 输出 `Bundled native runtime and desktop executable verified`。
- `unzip -l $DIST/OC-*-mac-*.zip | head` 顶层只有 `OC.app/`。
- `ls -l $DIST/mac*/OC.app/Contents/Resources/updates/` 里有 `mac-apply-update.sh`，并且可执行。
- 记录签名状态，交接清单 R3 要用：

  ```sh
  codesign -dv --verbose=4 $DIST/mac*/OC.app 2>&1 | egrep 'Signature|TeamIdentifier|Authority'
  codesign --verify --deep --strict $DIST/mac*/OC.app; echo "verify exit $?"
  ```

## 2b. 没有 Mac 构建环境时：在 Linux 上交叉构建 Apple 芯片的开发包

Apple 芯片的未签名开发包可以在 Linux 上构建出来，拷到 Mac 上试用（2026-11-20 在开发机上这样做成功过，
产物的结构逐项核对过，见交接清单 §2）。Intel 的做不了，原因见交接清单 R13。签名和 dmg 只能在 Mac 上做。

```sh
# 前提：Python 3.12 环境里装好 pyproject.toml 的依赖，uv 可用，vendor/contexture 已准备
npm --prefix frontend/workspace ci
npm --prefix frontend/client ci && npm --prefix frontend/client run build
npm --prefix frontend/web ci && npm --prefix frontend/web run build
npm ci --prefix frontend/client/host
python3 deployment/native/build_bundle.py --output frontend/client/host/build/runtime --replace \
  --platform macos-arm64 --release-id "0.4.20-$(git rev-parse --short=12 HEAD)" \
  --web-dist frontend/web/dist
( cd frontend/client/host && OC_DESKTOP_SKIP_APP_BUILD=1 node scripts/build-app.cjs \
  && CSC_IDENTITY_AUTO_DISCOVERY=false npx electron-builder --config electron-builder.config.cjs \
       --mac zip --arm64 --publish never )
```

产物是 `frontend/client/host/dist/OC-<版本>-mac-arm64.zip`。`--release-id` 里的版本号要和
`frontend/client/host/package.json` 一致。拷到 Mac 上后：

- 用 `scp` 或 U 盘拷贝一般不会带上隔离标记；用 AirDrop 接收或从浏览器下载会带上，首次打开要在
  「系统设置 › 隐私与安全性」里放行。两种情况都记一下实际看到的提示（`xattr -p com.apple.quarantine <zip>` 可以查）。
- 解开后把 `OC.app` 拖进「应用程序」再打开。
- 这样得到的包可以直接做第 3、4、5 节；第 1 节（在 Mac 上跑单测）和第 6 节（需要 dmg）仍然需要 Mac 上的源码环境。

## 3. 窗口、菜单、关闭

### 3.1 自动部分（约 3 分钟）

```sh
npm --prefix frontend/client/host run app:build
npm --prefix frontend/client/host run test:ui
```

`ui-tests/macos.spec.cjs` 的 7 项只在 Mac 上运行，用真实的主进程检查：红绿灯在两个页面的位置、
菜单结构、关闭最后一个窗口后隐藏并由程序坞唤回、程序坞菜单、窗口隐藏时退出先显示窗口再询问、
选「继续后台运行」后两个窗口都隐藏并都能唤回、进出全屏时界面收回和让出左上角。
它覆盖下表 W1、W6、W7、W9–W12、W14–W16 能由程序判断的部分；观感、拖动和真实的鼠标操作仍要人工做。

这 7 项是在没有 Mac 的情况下写的。**某一项失败时先判断是测试写错了还是产品不对**，把现象记下来。
同一条命令也会跑其余的界面流程（`onboarding.spec.cjs` 等），它们在 Mac 上同样应当通过。

### 3.2 人工部分（约 15 分钟）

把 `OC.app` 拖进「应用程序」，从那里打开。

| # | 做什么 | 通过标准 |
|---|---|---|
| W1 | 看连接页左上角 | 红绿灯在顶栏里垂直居中，不压住「OC」标志 |
| W2 | 选「本地启动」走完首次流程，进入工作区 | 红绿灯在侧栏顶部垂直居中，右边是完整的 `ContextOctopus`，没有被截断 |
| W3 | 点收起侧栏的按钮 | 红绿灯不压住任何按钮；顶栏的按钮整体右移 |
| W4 | 拖顶栏空白处；拖侧栏顶部；双击顶栏空白处 | 窗口跟着移动；双击按系统设置缩放或最小化 |
| W5 | 点顶栏每一个控件（收起、项目目录、路径、前往、新窗口、铃铛、账户菜单） | 每个都能点，没有被当成拖动 |
| W6 | 进入全屏再退出 | 全屏时左上角不留白，侧栏顶部显示标志和名称；退出全屏后红绿灯回到原位，界面重新让出左上角 |
| W7 | 菜单栏第一个菜单 | 标题是 OC；有「关于 OC」「服务」「隐藏 OC」「退出…」；「关于」显示当前版本 |
| W8 | 「编辑」菜单；在导出诊断日志的保存对话框里用 ⌘C/⌘V | 界面里和系统对话框里都能复制粘贴 |
| W9 | 「窗口」菜单，⌘W | 有「关闭窗口」「最小化」「缩放」；⌘W 关闭当前窗口 |
| W10 | 只剩一个窗口时点红色按钮 | 窗口消失，程序坞图标还在（有运行指示点），**不弹任何询问** |
| W11 | 此时看菜单栏 | 只有 OC、编辑、窗口；「打开 OC」可用 |
| W12 | 点程序坞图标 | 窗口回到关闭前的页面 |
| W13 | 窗口关闭状态下，让一个 Agent 发一条需要处理的消息 | 系统通知出现；点通知回到那条消息 |
| W14 | 右键程序坞图标 | 有「打开 OC」「连接与运行状态」「检查更新」，系统自带「退出」 |
| W15 | 本机运行着 OC 时按 ⌘Q | 弹出「取消 / 继续后台运行 / 停止本机运行并退出」；选「继续后台运行」后窗口隐藏、`curl http://127.0.0.1:8787/health/live` 仍然成功 |
| W16 | 窗口隐藏时按 ⌘Q（先点一下程序坞让 OC 成为当前应用） | 窗口先显示出来，询问挂在窗口上，看得见 |
| W17 | 选「停止本机运行并退出」 | 应用退出；`pgrep -fl OC.app` 没有残留进程；8787 端口不再监听 |
| W18 | 全屏状态下点红色按钮 | 先退出全屏再隐藏，没有留下一块黑屏 |
| W19 | 应用启动的头两秒内连续点程序坞图标 | 不弹「无法打开窗口」 |
| W20 | 浏览器打开 `contextoctopus://connection` | OC 回到前台并显示连接页 |

## 4. 本机 OC 的运行时（约 15 分钟）

| # | 做什么 | 通过标准 |
|---|---|---|
| N1 | 「本地启动」后 `ps -axo pid,ppid,command \| grep -E 'parent_guard\|oc_app'` | 有一个 `deployment.native.parent_guard <pid> -- …` 进程，它的子进程是 `oc_app.hosts.service.main` |
| N2 | `kill -9 <supervisor 的 pid>`（N1 里 guard 的父进程） | 约半分钟内 guard 和 oc-app 都退出（guard 每半秒看一次父进程，发现后先请服务停止，最多等 20 秒再强制结束）；8787 端口释放；再点「启动 OC」能起来，不报「端口被占用」 |
| N3 | 在界面里「停止 OC」 | guard 和 oc-app 都退出，连接页显示「已停止」 |
| N4 | 把项目资料目录里的一个文件夹移到另一个文件夹下，再移到一个已有同名文件夹的位置（界面上没有移动入口时，让已接入的 Agent 做） | 第一次成功；第二次被拒绝，原文件夹和目标都没变 |
| N5 | 先完全退出 OC（否则第二个实例会让位给第一个），再运行 `/Applications/OC.app/Contents/MacOS/OC --oc-state-root=/tmp/oc-check` | 能进入连接页并显示「尚未开始」，不报 `unsafe_state` |
| N6 | 让一个 Agent 通过 MCP 连接本机 OC 并读一条资源 | 连接成功（验证受保护的原生库 `_oc_native.so` 在 Mac 上能加载全部入口） |

## 5. 应用内更新（新建的 macOS 用户里做，约 40 分钟）

需要两个版本的开发包：当前版本 A 和版本号更高的 B。交接清单 §2.1 的目录里已经有一对现成的
（A 是 `0.4.20`，B 是 `0.4.21`，代码相同，只差版本号），可以直接用；要自己构建 B，给 electron-builder 加
`--config.extraMetadata.version=<B>` 重新打包即可，运行时不用重建。
应用内更新只认官网的已签名清单，所以这一节用演练脚本直接运行应用自带的更新脚本，不经过界面：

```sh
# 安装的是 A；先退出 OC
frontend/client/host/scripts/mac-update-rehearsal.sh $DIST/OC-<B>-mac-<arch>.zip
```

它从已安装的应用里取出 `mac-apply-update.sh`，算好 SHA-256、当前版本和运行时标识，在
`~/Library/Application Support/OC/updates/transactions/rehearsal-<时间>/` 下执行，最后打印退出码、
回执和日志末尾。可选参数：`--inject-failure`（注入安装后的健康检查失败）、`--team-id <团队标识>`
（签名包）、`--app`、`--state-root`。它不检查发布签名，只用于验收，不要用它分发任何东西。

下表里“改参数”的场景（U4–U6）需要直接调用更新脚本：演练脚本会先打印它执行的完整命令（`Command: …`），
复制后改其中一项再运行即可。

| # | 场景 | 通过标准 |
|---|---|---|
| U1 | 未配置的客户端，A → B | 退出码 0；回执 `accepted`；`OC.app` 是 B 并自动打开；事务目录下没有 `rollback`、`candidate` |
| U2 | 本机运行过 OC 并有数据，A → B | 同上；回执 `health.mode` 是 `create`，`preserved.ok` 是 `true`；打开后项目都在，本机 OC 在运行。记录升级后是否弹出钥匙串授权、是否仍是已登录（未签名的包每次构建签名不同，可能要重新授权这台电脑，见交接清单 R15） |
| U3 | 演练脚本加 `--inject-failure` | 退出码 2；回执 `rolled-back`；`OC.app` 仍是 A 并自动打开；数据都在 |
| U4 | `--sha256` 改错一位 | 退出码 1；回执 `failed`；`OC.app` 没动；A 被重新打开 |
| U5 | 去掉 `--allow-unsigned`，加 `--team-id ABCDE12345` | 退出码 1；回执写明新应用的签名状态；`OC.app` 没动 |
| U6 | OC 没退出就运行（`--parent-pid` 给 OC 的真实进程号） | 约 60 秒后退出码 1，回执 `failed`，写明 OC 没有退出 |
| U6b | 更新进行到一半时注销当前用户（U2 的场景，看到新版本的本机 OC 正在启动时注销） | 重新登录后「应用程序」里仍是 A，能正常打开；回执 `interrupted`；「应用更新」面板提示上次升级被打断、已放回 A |
| U7 | 看 U1 的 `apply.log` 和回执里的 `candidate.signature` | 是 `AdHoc` 或 `NotSigned`。如果是 `Invalid`，记下第 2 节的 `codesign` 输出：开发包的签名状态和代码的假设不一致，见交接清单 R3 |

界面部分：

| # | 做什么 | 通过标准 |
|---|---|---|
| U8 | 连接页 →「应用更新」→「检查更新」 | 官网清单还是 `windows-first` 时显示「官网当前发布的版本还没有 Mac 安装包」，不是红色错误 |
| U9 | 把 `OC.app` 留在「下载」里直接双击打开，再看「应用更新」 | 能看到应用是否被系统隔离运行；若是，面板提示先拖进「应用程序」 |
| U10 | 程序坞菜单「检查更新」；「帮助」菜单「检查更新…」 | 都打开连接页并展开「应用更新」 |

官网发布了包含 Mac 的清单之后，再补一次完整的界面流程：检查 → 下载 → 「升级并重启」→ 自动重开 →
面板显示「上次升级到 B 已通过健康检查」。

## 6. 安装、替换、卸载的自动化检查（一次性机器）

```sh
npm --prefix frontend/client/host run test:packaged
CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only npm --prefix frontend/client/host run build:upgrade-fixture
CI=true OC_DESKTOP_LIFECYCLE_CI=ephemeral-only npm --prefix frontend/client/host run test:lifecycle
```

这三条命令会拒绝在已有 OC 的账户里运行：`~/.oc` 或 `/Applications/OC.app` 存在时直接报错退出。
所以要么在第 3–5 节之前做，要么换一个新建的 macOS 用户做。`build:upgrade-fixture` 会用“当前版本号加一”
再打一次包，耗时和第 2 节的打包相当。

通过标准：`test:packaged` 通过（这次包含 Mac 的更新入口检查）；`test:lifecycle` 输出
`PASS: read-only DMG copy, packaged GUI, reinstall …`。

## 7. 签名与公证（拿到 Apple 开发者资质之后）

```sh
export OC_DESKTOP_RELEASE=1 CSC_LINK=… CSC_KEY_PASSWORD=… APPLE_ID=… APPLE_APP_SPECIFIC_PASSWORD=… APPLE_TEAM_ID=…
time npm --prefix frontend/client/host run dist
```

`OC_DESKTOP_RELEASE=1` 打开发布闸门：缺任何一个签名或公证变量、运行时不是受保护构建、发布标识不完整，
打包都会在开始前被拒绝。记下 `time` 的结果（交接清单 R14：签名器会给运行时里的每个二进制文件单独签名）。

这一节只验证“能签、签完能用”。正式的候选产物还要过 `verify:release-artifact` 和导出交接包，它们只接受
从 `master` 构建、在一次性机器上、带发布授权变量的环境，步骤在
[`oc-desktop-owned-native-release.md`](oc-desktop-owned-native-release.md)，不要在测试分支上跑。

通过标准：

- `codesign --verify --deep --strict --verbose=2 $DIST/mac*/OC.app` 通过；
  `spctl --assess --type execute --verbose=2` 显示 `accepted`、`source=Notarized Developer ID`。
- 包内的 Python 解释器和每一个 `.so` 都带同一个团队的签名：
  `find $DIST/mac*/OC.app/Contents/Resources/runtime -name '*.so' -o -name 'python3*' | xargs -n1 codesign -dv 2>&1 | grep -c TeamIdentifier`。
- 启用强化运行时后本机 OC 仍能启动、MCP 能连接（重做 N1、N6）。
- 用签名包重做 U1、U3，把 `--allow-unsigned` 换成 `--team-id <团队标识>`。

## 记录

每一项写：通过 / 没通过 / 没做，没通过的附现象和日志（`~/Library/Application Support/OC/logs`、
事务目录下的 `apply.log`、`~/.oc/product/instance/state/logs`）。结果追加到交接清单的「回执」一节。
