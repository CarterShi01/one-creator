---
id: "0153"
title: "发行物不携带 Python 源码：产品编译为每平台一个原生库，授权只信任内置公钥"
status: accepted
date: 2026-11-09
decision: "任何安装包（桌面安装器内置的运行时与 Linux 服务器发行包）中的自有 Python 代码都以原生机器码发行：`deployment/native/protect.py` 把经过审查的产品源码逐模块经 Cython 转为 C，再用锁定版本的 Zig 工具链为目标平台编译，链接成每平台一个原生库 `product/_oc_native`；包内不再有 `.py`。只有必须由解释器执行的少数模块（定义 pydantic 模型或 Prefect flow、向 MCP SDK 注册本地函数）以无源码字节码发行，其代码行占比有上限并写入回执。编译结果按内容寻址缓存，一次发布只重新编译改动过的模块。受保护构建中 Plan 校验恒为开启，付费租约只接受产品内置的官方 Ed25519 公钥签名；环境变量与激活缓存都不能关闭校验或引入签名密钥。带源码的包只能用显式的开发参数构建，并被所有发布路径拒绝。"
why: "安装包原样携带约 7 万行自有 Python 源码，任何人解压即可阅读和改写；付费校验可以用一个环境变量关闭，签名公钥随租约一起下发，自建一个假的官方服务就能签出任意套餐。此前的方案（全量 Cython、Free/付费分包）没有编译缓存，每次发布都要重编所有模块且两个平台各一遍，因耗时被搁置。实测表明在内容寻址缓存下，日常发布的保护阶段只需 2–15 秒，冷构建单平台约 5 分钟，并且五个平台都能从一台 Linux 构建机交叉编译。"
design_refs: [interfaces, operations, security]
deciders: [founder, architect]
tags: [release, source-protection, licensing, build, security]
project: "one-creator"
depends_on: ["0150", "0152"]
related_to: []
supersedes: null
superseded_by: null
---

> 2026-11-10 按 [ADR 0154](0154-agents-pull-work-under-a-lease-and-omnigent-exits.md) 修订：Prefect 已从运行时删除，不再是需要保持解释执行的依赖。

# 0153. 发行物不携带 Python 源码：产品编译为每平台一个原生库，授权只信任内置公钥

## 背景

ADR 0152 把「owner 认可的源码保护方案及验证回执」列为重新开放公网获取的门之一。当时的现状：

- 安装包的 `product/` 目录是原样拷贝的 `.py`（651 个自有模块加 104 个 Contexture 模块）。
- `PlanAccess` 是否校验由 `OC_PLAN_ENFORCED` 环境变量决定；验证租约的公钥取自官方 Home 的响应并存入
  本机激活缓存，产品自身没有信任锚。
- 2026-11-05 的调研方案（全量 Cython 编译 + Free/付费分包）实现未提交即搁置，原因是每次发布都要
  完整重编。

## 决策

### 1. 发行物形态

`deployment/native/build_bundle.py` 在暂存审查过的源码之后调用 `deployment/native/protect.py`：

| 包内文件 | 内容 |
| --- | --- |
| `product/_oc_native.so`（Windows 为 `.pyd`） | 全部原生编译的产品模块，以及解析模块名的加载器 |
| `<模块>.pyc` | 必须解释执行的模块（定义 pydantic 模型或 Prefect flow、向 MCP SDK 注册本地函数），无源码字节码 |
| `<顶层包>/__init__.pyc` | 占位：首次导入顶层包时加载原生库 |
| `product/product-protection.json` | 回执：每个源文件的摘要与发行方式、原生库摘要、工具链、覆盖率 |
| 数据文件（JSON/YAML/Markdown） | 原位保留 |

模块在运行时保持与源码一致的 `__name__`、`__file__` 位置、包路径、`importlib.resources` 与
`python -m` 行为，产品代码不需要为编译做任何适配。哪些模块解释执行由
`deployment/product-source-manifest.json` 的 `protection` 规则决定；授权与调度门禁所在模块被列为
必须原生，解释执行的代码行占比上限为 5%。

### 2. 构建耗时

- Cython 转 C 的结果与平台无关，五个平台共用；目标平台的对象文件按「C 内容 + 工具链版本 + 目标 +
  Python 版本」寻址缓存。只有 `locks/protect.lock` 或 Python 版本变化才会全量重编。
- C 编译器是锁定版本的 Zig 工具链，任何构建机都能为五个平台交叉编译，不需要安装系统编译器。
- 目标平台与构建机一致时，构建结束后用包内解释器导入全部入口模块做冒烟验证。

### 3. 授权信任

- 受保护构建把 `PlanAccess` 中的 `_PROTECTED_BUILD` 置为真：校验恒为开启，租约只用
  `_PINNED_ACTIVATION_KEYS` 中的公钥验证。
- 已内置第一把正式激活公钥 `activation-v1`；私钥只在官方服务一侧，不进仓库。该表为空或条目无效时
  受保护的产品只提供 Free。新密钥用 `deployment/native/protect.py new-activation-key`（或已有公钥用
  `pin --public-key <pem>`）生成条目并提交。
- 开发检出（未受保护）保持原行为，便于联调预览环境。

### 4. 发布门禁

`release.py package`、桌面端 `release-gate.cjs` 与 `product_artifact_gate.py --directory` 都拒绝未受保护
或与回执不一致的包；`--source-product`（桌面端为 `OC_SOURCE_PRODUCT=1`）只用于开发。

## 不做什么

- 不做 Free/付费分包：仍是一个发行包、一个更新通道，付费深度由签名租约开启。
- 不承诺拥有 root 的使用者无法针对某个版本制作补丁；目标是没有可读源码、伪造不了授权、
  不能靠改配置或环境关闭校验。进一步的加固路径记录在设计文档的残余风险一节。

## 后果

- 构建机需要 Python 3.12 与 `uv`；首次构建下载 Zig 与 Cython（约 100 MB），之后离线可用缓存。
- 堆栈跟踪保留文件名与行号但没有源码行；`inspect.getsource` 对产品模块不可用。
- 新增依赖 pydantic 模型或 Prefect flow 的模块会自动归为解释执行，并计入占比上限。
- 静态规则判断不了第三方库是否要求真正的 Python 函数对象；调整保护规则或升级工具链后用
  `deployment/tests/check_protected_equivalence.py` 对比带源码的包与受保护的包的行为。
- linux-arm64 真机运行；linux-x86_64 在用户态模拟器下整机启动；Windows 库在 Wine 下被包内的
  Windows CPython 加载并导入全部入口模块；macOS 只有静态链接核对。Windows 的多进程整机启动、
  安装器与 macOS 的加载和签名需要在对应机器上验证（见交接清单）。
- 运行时把依赖环境中 `.pth` 文件列出的目录一并加入搜索路径（pywin32 依赖它；此前 OC App 在 Windows
  上因此无法启动）。

设计与实测数据见 [受保护发行设计](../briefs/protected-release-design.md)，
验证交接见 [交接清单](../briefs/protected-release-handoff.md)。
