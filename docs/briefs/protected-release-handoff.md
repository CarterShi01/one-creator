# 受保护发行：交接清单（给部署测试机与 owner）

Status: 开发机已完成实现；linux-arm64 真机、linux-x86_64 与 Windows 模拟环境已验证；
以下各项需要开发机不具备的环境
Date: 2026-11-09
Related: [设计与实测](protected-release-design.md) · [ADR 0153](../adr/0153-product-ships-as-one-native-library-with-pinned-plan-trust.md) ·
[原生运行时交接清单](local-native-runtime-handoff.md)

开发机是 arm64 Linux，没有 Windows、macOS、x86_64、root、systemd 和签名身份，本月也没有可用的
GitHub Actions 额度，因此没有使用 Actions。下面先列已经做到什么程度，再列真机上还必须做的事。

**对外发布前的硬性前提：T2（Windows 真机）和 T3（macOS 真机）通过。** 在这之前不要把安装包交给用户。

## 0. owner 的决定（2026-11-09）

| 事项 | 决定 |
| --- | --- |
| 分支 `feat/protected-release` | **留在本地，不推送、不合并**（推送会自动触发 `adr-validate`、`cockpit-validate`、`oc-app-selftest`，本月没有 Actions 额度）。分支已在本地合入 master `f1ce4203` 并复验 |
| Windows / macOS 真机验收（T2、T3） | **交给部署测试机** |
| 激活私钥 | **先留在开发机**，启用付费时再装到官方 Home 并删除本地副本（T4） |
| 付费代码加密（设计文档 §5 阶段 C） | 等付费功能成为独立模块后再做 |

### 测试机怎样拿到代码（不经过 GitHub 分支）

分支没有推送，改用 git bundle 交付：开发机上的
`~/handoff/feat-protected-release.bundle` 包含 master `f1ce4203` 之后本分支的全部提交。
把这个文件拷到测试机，在测试机的仓库检出里执行：

```bash
git fetch origin                                   # 需要已有 master f1ce4203
git fetch /path/to/feat-protected-release.bundle feat/protected-release:feat/protected-release
git checkout feat/protected-release
```

这不会触发任何 Actions。测试机验收通过后，是否推送与合并仍由 owner 决定。

## 1. 已在开发机完成（不需要重做）

| 编号 | 内容 | 结果 |
| --- | --- | --- |
| V1 | 受保护的 linux-arm64 包（真机）：创建实例、四个进程就绪、Prefect flow 执行、MCP/OIDC、备份、停止 | 通过 |
| V2 | 带源码的包与受保护的包跑同一批测试（127 项 OC App 检查、472 个 Contexture 测试），结论一致 | 见设计文档 §4.1 |
| V3 | 冷构建与热构建耗时 | 保护阶段冷约 5 分钟/平台，热 2–15 秒 |
| V4 | 五个平台的原生库交叉编译、链接，且可复现（两次构建逐字节相同） | 通过 |
| V5 | 五个平台静态链接核对：取自 Python 的 290 个符号在同包运行库里全部存在，只依赖系统 C 库，macOS arm64 带签名 | 通过 |
| V11 | 合入 master `f1ce4203`（14 个提交，一处冲突已解决）后，在 linux-arm64 上重跑完整验收六步 | 全部通过 |
| V6 | linux-x86_64：在 qemu 用户态模拟器下运行真实的 x86_64 包——加载、冒烟、创建并启动实例、flow 完成、接口正常、停止无残留 | 通过 |
| V7 | Windows：在 Wine + 模拟器下用包内的 Windows CPython 加载 `_oc_native.pyd`，导入全部 6 个入口模块（565 个原生模块），构建完整应用 | 通过 |
| V8 | 发布门禁：`release.py package`、`product_artifact_gate.py`、桌面 `release-gate.cjs` 拒绝带源码或被改动的包 | 单测通过 |
| V9 | 授权：正式激活公钥 `activation-v1` 已内置；它签的租约在受保护的二进制里得到 `active`，自签租约、缓存带入公钥、去掉环境变量均被拒绝 | 通过 |
| V10 | 修复 Windows 上 OC App 无法启动的既有问题（依赖环境的 `.pth` 目录未进搜索路径，pywin32 因此找不到） | 已修，单测 + V7 验证 |

## 2. 需要在真机上完成

每台机器上都是同一条命令（需要 Python 3.12、`uv`、联网；不需要编译器）：

```bash
python ops/source_manager.py prepare --id contexture
python deployment/tests/validate_protected_bundle.py --work <临时目录> --report report.json
```

它依次完成：构建受保护的包（含包内解释器的导入冒烟）、制品门禁、单元测试、构建带源码的对照包、
行为对比、从受保护的包创建并启动一个本地实例直到自动化 flow 完成。六步全部 `ok` 即通过；
把 `report.json` 带回来。有 Actions 额度时也可以手工触发 `protected-product-validate` 工作流，
它只是这条命令的包装，不会自动运行。

### T1 Linux x86_64（发布机）

- 运行上面的命令；另按 [原生运行时交接清单](local-native-runtime-handoff.md) T3 用
  `deployment/official/build-official-release.sh` 的产物做一次 systemd 安装。
- 记录首次（冷）与第二次（热）构建耗时，回填设计文档 §3.2。

### T2 Windows（发布前必须）

- 运行上面的命令。重点看 `live` 一步：这是 Windows 上第一次多进程整机启动（模拟环境做不了这一步）。
- 再走桌面安装器：`npm --prefix frontend/client/host run build && … run dist && … run dist:check`，
  安装后点「开始使用」，四个进程就绪，退出后任务管理器里没有残留进程。
- 观察 Windows Defender 是否对 `_oc_native.pyd` 报警。若报警，记录检测名称；处理方式是对该文件做
  Authenticode 签名（它是一个普通 DLL）。
- 若原生库在真实 Windows 上加载失败：保留 `python.exe -c "import _oc_native"` 的完整报错。退路是在
  Windows 构建机上改用 MSVC 编译同一批 C 文件，缓存、链接与加载器设计不变。

### T3 macOS arm64（发布前必须）

- 运行上面的命令（macOS 上没有任何模拟验证，这是第一次真实加载）。
- 正式签名与公证：确认 `_oc_native.so` 被 Developer ID 签名、公证通过；记录签名与公证耗时
  （现在只多一个 Mach-O 文件）。

### T4 把激活私钥装到官方 Home（owner，启用付费前）

公钥已经内置在产品里，产品这一侧不需要再做什么。私钥目前在开发机：

```text
~/.local/share/contextoctopus-official/activation/
  activation-v1.pem          私钥（PKCS#8 PEM），仅本人可读
  activation-v1.env          OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64=…  官方 Home 直接使用的形式
  activation-v1.public.pem   公钥（已内置，密钥 ID bd0ee836abfa2dc611bbae67）
```

1. 把 `activation-v1.env` 中的变量配置到官方 Home（连同 `OC_HOME_ACTIVATION_ISSUER`），做一份离线加密备份。
2. 从开发机删除这个目录。
3. 用一个付费账号验证 `/v1/plan` 返回 `active`。

在这之前官方不会签发任何付费租约，所有人都是 Free——这与今天的线上状态相同（计费未启用）。
如果你更愿意在官方主机上自己生成密钥，用 `protect.py new-activation-key` 生成后替换内置条目即可。

### T5 owner 认可（ADR 0152 的第 3 道门）

阅读 [设计文档](protected-release-design.md) 的 §0、§3 与 §5（残余风险），确认该方案满足
「源码保护方案」这道门。付费代码加密（§5 的阶段 C）已确定等付费功能成为独立模块后再做。

### T6 macOS x86_64

现有依赖锁在 macOS x86_64 上解析不出二进制包（与保护无关），因此该平台构建不出完整安装包。
保护阶段本身在该平台已交叉编译并通过静态核对。是否支持 Intel Mac 由 owner 决定。

## 3. 已知问题

| 编号 | 内容 |
| --- | --- |
| K1 | Windows 的多进程整机启动、安装器、杀毒软件反应，以及 macOS 的一切运行行为，都没有在真机上验证（T2、T3）；这是对外发布的前提 |
| K2 | 激活私钥还在开发机上，需要移到官方 Home 并删除本地副本（T4） |
| K3 | 有 Python 与逆向能力的人仍可针对单个版本在进程内绕过门禁；加固路径见设计文档 §5 |
| K4 | 21 个解释执行的模块（2.7% 代码行）可被反编译，内容为数据模型定义、Prefect flow 绑定、MCP 提示词与资源注册 |
| K5 | 原生库约 52 MB，每个进程常驻内存多约 30 MB；可通过链接期去重进一步缩小，未做 |
| K6 | `tools/verification/product_artifact_gate.py --source` 在开发机上因 `.claude/worktrees/` 下的旧检出失败，与本次改动无关；在干净检出里通过 |
| K7 | 模拟环境的局限：qemu 的 `-L` 路径转换会让逐级打开目录失败（验证时改为直接调用动态加载器绕开）；Wine 8 缺 `bcryptprimitives.dll`（测试时补了一个垫片）且不能创建子进程。这些只影响验证手段，不在产品里 |
