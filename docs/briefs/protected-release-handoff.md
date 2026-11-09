# 受保护发行：交接清单（给部署测试机与 owner）

Status: 开发机已完成实现与 linux-arm64 端到端验证；以下各项需要开发机不具备的环境
Date: 2026-11-09
Related: [设计与实测](protected-release-design.md) · [ADR 0153](../adr/0153-product-ships-as-one-native-library-with-pinned-plan-trust.md) ·
[原生运行时交接清单](local-native-runtime-handoff.md)

开发机没有 Windows、macOS、x86_64、root、systemd 和签名身份。五个平台的原生库都已在开发机上
**交叉编译并链接成功**，但只有 linux-arm64 真正加载并运行过。下面每一项都是「在真实环境里跑一次」。

## 1. 已在开发机完成（不需要重做）

| 编号 | 内容 | 结果 |
| --- | --- | --- |
| V1 | 受保护的 linux-arm64 包：创建实例、四个进程就绪、Prefect flow 执行、MCP/OIDC、备份、停止 | 通过 |
| V2 | 带源码的包与受保护的包跑同一批测试（127 项 OC App 检查、472 个 Contexture 测试），结论一致 | 见设计文档 §4.1 |
| V3 | 冷构建与热构建耗时 | 保护阶段冷约 5 分钟/平台，热 2–15 秒 |
| V4 | linux-x86_64、windows-x86_64、macos-arm64 完整安装包构建；macos-x86_64 保护阶段 | 构建成功，未运行 |
| V5 | 发布门禁：`release.py package`、`product_artifact_gate.py`、桌面 `release-gate.cjs` 拒绝带源码或被改动的包 | 单测通过 |
| V6 | 授权：自签租约、缓存带入公钥、去掉环境变量均被拒绝 | `check_plan_access` 通过 |

## 2. 需要在测试机上完成

### T1 Linux x86_64 服务器（发布机或测试服务器）

```bash
CONTEXTOCTOPUS_BUILD_OFFICIAL_RELEASE=YES deployment/official/build-official-release.sh <semver>
```

- 构建日志中两个平台各有一行 `+ protected product: … native modules …`；x86_64 这一行之后没有
  `cannot run on this machine`（说明冒烟导入实际执行了）。
- `product_artifact_gate.py` 与 `release.py package` 通过。
- 记录首次（冷）与第二次（热）构建的总耗时，回填设计文档 §3.2。
- 用产出的包按 [原生运行时交接清单](local-native-runtime-handoff.md) T3 安装并启动，确认
  `contextoctopus status` 五个服务健康、自动任务能被调度。
- 另用 `--source-product` 构建同一修订的 x86_64 包，执行
  `python deployment/tests/check_protected_equivalence.py --protected <包> --source <源码包>`，
  期望输出 `PROTECTED_PRODUCT_BEHAVES_LIKE_ITS_SOURCES`。

### T2 Windows

```powershell
npm --prefix frontend/client/host run build
npm --prefix frontend/client/host run dist
npm --prefix frontend/client/host run dist:check
```

- `build-runtime.cjs` 输出 `+ protected product` 并且冒烟导入通过（Windows 构建机即目标平台）。
- `dist:check` 通过：它用打包后的解释器调用宿主门面，这是原生库在 Windows 上第一次真实加载。
- 安装后点「开始使用」，四个进程就绪；任务管理器里没有残留进程。
- 观察首次启动时间与 Windows Defender 是否对 `_oc_native.pyd` 报警。若报警，记录检测名称；
  处理方式是对该文件做 Authenticode 签名（它是一个普通 DLL）。
- **若加载失败**（最可能的风险点是 GNU ABI 构建的扩展与 MSVC 构建的 CPython 之间的差异）：
  保留 `python.exe -c "import _oc_native"` 的完整报错。退路是在 Windows 构建机上改用 MSVC 编译同一批
  C 文件，`protect.py` 的缓存、链接与加载器设计不变。

### T3 macOS（arm64；x86_64 见 T6）

- 同 T2 的三条命令，在 macOS 构建机上执行；冒烟导入与 `dist:check` 通过。
- 正式签名与公证：确认 `_oc_native.so` 被 Developer ID 签名、公证通过；记录签名与公证耗时
  （现在只多一个 Mach-O 文件）。
- 安装后启动，四个进程就绪。

### T4 内置正式激活公钥（owner）

官方 Home 目前只在预览计费模式下配置激活签名密钥。上线付费前：

1. 在官方主机生成正式 Ed25519 激活签名密钥（私钥只留在官方主机）。
2. `python deployment/native/protect.py pin --public-key <公钥.pem>`，把输出的一行加入
   `oc_app/modules/plan/application/access.py` 的 `_PINNED_ACTIVATION_KEYS` 并提交。
3. 重新构建；用一个付费账号验证 `/v1/plan` 返回 `active`，再用预览环境或自签租约验证被拒绝。

在这之前，受保护的包对所有人都只提供 Free 能力。

### T5 owner 认可（ADR 0152 的第 3 道门）

阅读 [设计文档](protected-release-design.md) 的 §0、§3 与 §5（残余风险），确认该方案满足
「源码保护方案」这道门，或指出需要先做的后续阶段（B1/B2/C/D）。

### T6 macOS x86_64

现有依赖锁在 macOS x86_64 上无法解析出二进制包（与保护无关，原生运行时交接时已是如此），
因此该平台目前构建不出完整安装包。保护阶段本身在该平台已交叉编译通过。是否支持 Intel Mac
由 owner 决定。

### T7 CI

- `release.yml` 的 `--deployment-suite` 现在包含 `deployment.tests.test_protect`；其中真实编译的用例
  只在构建缓存里已有本平台 CPython 归档且有 `uv` 时运行，否则跳过。
- 桌面工作流（`desktop-release-candidate.yml` 等）会经 `build-runtime.cjs` 自动构建受保护的包；
  为避免每次冷构建，可缓存 `.gen/native-cache/protect/`（或设置 `OC_NATIVE_CACHE`）。

## 3. 已知问题

| 编号 | 内容 |
| --- | --- |
| K1 | Windows、macOS、linux-x86_64 的原生库从未被真实加载（T1–T3） |
| K2 | 正式激活公钥未内置，受保护的包只提供 Free（T4） |
| K3 | 有 Python 与逆向能力的人仍可针对单个版本在进程内绕过门禁；加固路径见设计文档 §5 |
| K4 | 21 个解释执行的模块（2.7% 代码行）可被反编译，内容为数据模型定义、Prefect flow 绑定、MCP 提示词与资源注册 |
| K5 | 原生库约 52 MB，每个进程常驻内存多约 30 MB；可通过链接期去重进一步缩小，未做 |
| K6 | `tools/verification/product_artifact_gate.py --source` 在开发机上因 `.claude/worktrees/` 下的旧检出失败，与本次改动无关 |
