# OC 受保护发行：不泄露源码、不被伪造授权，且不拖慢发布

Status: implemented on `feat/protected-release`（决策记录 ADR 0153；已合入 master `f1ce4203` 的改动并复验）；linux-arm64 真机、linux-x86_64 与
Windows 模拟环境已验证，Windows / macOS 真机验证见 [交接清单](protected-release-handoff.md)
Date: 2026-11-09
Related: [ADR 0152 公开获取默认关闭](../adr/0152-public-acquisition-stays-closed-until-protected-release.md) ·
[ADR 0153](../adr/0153-product-ships-as-one-native-library-with-pinned-plan-trust.md) ·
[部署总览](../../deployment/README.md) ·
[2026-11-05 调研档](../research/contextoctopus-developer-protection-2026-11-05.md)

## 0. 结论

| 目标 | 做法 | 结果 |
| --- | --- | --- |
| 不泄露源码 | 自有 Python 全部编译成机器码，每个平台链接成一个原生库 | 安装包里 0 个 `.py`；758 个模块中 737 个为原生代码，21 个（2.7% 代码行）为无源码字节码 |
| 不被伪造授权 | 付费租约只认产品内置的官方公钥；受保护构建里校验无法用环境变量或配置关闭 | 自签租约、假官方服务、改缓存文件、去掉环境变量都拿不到付费能力 |
| 发布不能慢 | 逐模块按内容缓存编译结果；五个平台从同一台机器交叉编译 | 日常小发布保护阶段约 10 秒；首次或换工具链时单平台约 5 分钟 |

受保护是默认行为：`build_bundle.py` 不加参数就产出受保护的包，带源码的包必须显式要求，并且
无法通过任何发布路径。

## 1. 目标与边界

两类问题，与 2026-11-05 调研时相同：

1. **源码随安装包泄露。** 此前 `product/` 目录是原样拷贝的约 7 万行自有 Python（加 Contexture 约 2.7 万行）。
2. **付费能力被破解。** 此前校验开关是环境变量 `OC_PLAN_ENFORCED`，验证租约用的公钥随租约一起由
   官方 Home 下发并缓存在本机——把实例指向一个自建的假 Home 就能签出任意套餐。

边界：

- 继续用 Python 开发，开发流程不变；产品代码不为编译做适配。
- 仍是**一个发行包、一个更新通道**（商业方案的既定原则），不做 Free/付费分包。
- 产品完全运行在用户自己的机器上，用户拥有 root。目标是让复制和改写的成本从「解压、改一行」
  提高到「逐版本做二进制逆向」，并让授权**无法伪造**；不承诺无法被针对某个版本制作补丁（见 §5）。

## 2. 对 2026-11-05 方案的评估

| 当时的做法 | 评估 | 现在 |
| --- | --- | --- |
| 全量 Cython 编译为原生扩展 | 方向正确：这是 Python 唯一不留字节码的免费方案，实测全部模块零修改即可编译并通过行为测试 | 保留 |
| 每个模块一个原生文件（683 个） | 文件多：macOS 要逐个签名公证，Windows 杀毒逐个扫描，单个文件可被同名 `.py` 替换 | 改为每平台**一个**原生库 |
| 没有编译缓存，每次发布全量重编，两个架构各一遍 | 这是当时被搁置的原因 | 内容寻址缓存 + 平台无关的中间结果共享 |
| 依赖构建机的系统编译器 | 每个平台要一台带工具链的机器 | 锁定版本的 Zig 工具链，一台机器交叉编译五个平台 |
| Free/付费分包 | 发布物翻倍，与「一个发行包」原则冲突；目前只有一个付费门禁，过早 | 不做；后续如需更强保护走 §5 的密钥封装，不走分包 |
| 独立授权信任（内置公钥、禁止环境变量绕过） | 正确且成本低 | 保留并实现 |
| 鉴权 Registry、真实支付 | 属于发行与商业运营，不是打包问题；公网获取已由 ADR 0152 关闭 | 不在本次范围 |
| 基于 Docker 镜像逐层检查、私人 Panel 分离 | 架构已变（无 Docker、无 Panel） | 作废 |

被否决的其他路线：

- **只发字节码（`.pyc`）**：构建零成本，但 3.12 字节码可被反编译回近似源码，不算保护。
- **加密字节码 + 自研加载器**：能挡住「解压即读」，但任何人可在运行中的解释器里导出代码对象，
  且需要自己维护一个原生加载器。
- **PyArmor 等商业混淆器**：构建快，但引入付费闭源运行时，历史版本有公开脱壳工具。
- **Nuitka**：保护强度与 Cython 相当，构建更慢，且改变进程与入口形态。

## 3. 方案

### 3.1 源码保护：每平台一个原生库

构建流程（`deployment/native/protect.py`，由 `build_bundle.py` 调用）：

```text
审查过的源码（product_sources 暂存）
  → Cython 转 C        与平台无关，五个平台共用，按内容缓存
  → Zig cc 编译        目标平台的对象文件，按内容缓存
  → 链接               product/_oc_native.so（Windows 为 .pyd）
  → 删除全部 .py，写回执 product/product-protection.json
```

受保护的包内 `product/` 与 `facade/` 的内容：

| 文件 | 说明 |
| --- | --- |
| `_oc_native.so` / `_oc_native.pyd` | 全部原生模块（51–57 MB，视平台），以及把模块名解析到库内代码的加载器 |
| `<模块>.pyc` | 必须解释执行的模块，无源码 |
| `<顶层包>/__init__.pyc` | 9 个占位文件，首次导入顶层包时加载原生库 |
| JSON / YAML / Markdown | 数据文件原位保留 |
| `product-protection.json` | 回执：每个源文件的摘要与发行方式、库摘要、工具链、覆盖率、构建统计 |

要点：

- **对产品代码透明。** 每个模块保持源码时的 `__name__`、`__file__` 位置（旁边的数据文件照常找到）、
  包路径、`importlib.resources` 和 `python -m`。没有 `__init__` 的命名空间包目录在源码删除后仍然可导入。
- **哪些模块解释执行**由 `deployment/product-source-manifest.json` 的 `protection` 规则决定：
  加载时导入 `pydantic` 或 `prefect` 的模块自动归为解释执行（pydantic 不接受编译后的方法作为模型成员，
  Prefect 需要 Python 函数对象），目前 19 个；另有 2 个显式列出
  （Contexture 把本地函数交给 MCP SDK 注册提示词和资源，SDK 要求真正的 Python 函数）。
  占比上限 5%，超过则构建失败。
- **必须原生的模块**（`require_native`）：`oc_app/modules/plan/**`、`oc_app/modules/schedule/**`、
  `oc_app/bootstrap/services.py`、`deployment/pairing.py`、`deployment/native/release.py`。
  它们若因规则变成解释执行，构建失败。
- **docstring 保留**（MCP 工具描述取自 docstring）；函数体、注释不在包里。堆栈跟踪保留文件名与行号。
- Contexture（Apache-2.0，自有框架）随产品一起编译。第三方依赖（`envs/`）保持原样并保留许可证文件。

为无源码发行改动的产品代码只有两处：

- `automation/prefect_flows.py`：flow 部署改为按模块路径加载（原来按 `.py` 文件路径，装好的产品里没有这个文件）；
  `python -m automation.prefect_flows` 改为服务可导入模块里的 flow。
- `oc_app/bootstrap/graph_managed.py`：`build_identity()` 在没有源码时取保护回执的摘要
  （回执记录了每个源文件的摘要）。

### 3.2 构建耗时

实测环境：4 核 arm64、16 GB 内存的开发机；产品共 758 个 Python 模块、约 10 万行
（自有代码约 7.2 万行，Contexture 约 2.7 万行）。

| 场景 | 保护阶段耗时 | 说明 |
| --- | --- | --- |
| 日常发布（改动 1–4 个模块） | **6–10 秒** | 只重新转 C 和编译改动的模块，其余复用，重新链接 |
| 同一平台完全没有改动 | 约 2 秒 | 只做摘要比对、链接和写回执 |
| 新增一个平台（C 已有缓存） | 268–287 秒 | 只编译该平台的对象文件 |
| 首次构建或更换工具链 / Python 版本 | 约 5 分钟 / 平台 | Cython 转 C 全部模块约 15 秒（一次，五平台共用） |
| 五个平台全部冷构建 | 约 23 分钟 | 只在 `locks/protect.lock` 或 `locks/python.json` 变化时发生 |

整包构建（含依赖环境安装与字节码预编译）在热缓存下：受保护 30–43 秒，带源码约 24 秒，
即保护在日常发布中每个平台多花十几秒。四个平台（linux-arm64、linux-x86_64、windows-x86_64、
macos-arm64）依次热构建完整安装包共约 2.5 分钟。

为什么快：

- **缓存键只含内容**：`(Cython 版本, 编译指令, 模块名, 源码摘要)` 决定 C 文件；
  `(C 文件, Zig 版本, 目标平台, 编译参数, Python 归档摘要)` 决定对象文件。改一个文件只重编一个文件。
- **中间结果跨平台共享**：Cython 的输出与平台无关。
- **并行**：编译并行度按 CPU 数与可用内存自动确定（每个编译进程约需不到 1 GB），可用 `--jobs` 指定。
- **缓存位置**：`--cache` 目录下的 `protect/`（默认 `.gen/native-cache/protect/`，已被 git 忽略，
  约 1.4 GB：C 文件 450 MB、每平台对象文件约 200 MB、工具链 410 MB）。发布机保留这个目录即可；
  删除它只会让下一次构建变成冷构建。

### 3.3 授权：内置信任锚，校验不可关闭

改动集中在 `oc_app/modules/plan/application/access.py`（该文件被列为必须原生）：

| 攻击方式 | 之前 | 现在（受保护构建） |
| --- | --- | --- |
| 去掉 `OC_PLAN_ENFORCED` 环境变量 | 校验关闭，全部能力放行 | 无效：构建时把 `_PROTECTED_BUILD` 置为真，校验恒为开启 |
| 把实例指向自建的假官方服务，自签租约 | 通过（公钥随租约下发） | 拒绝：只用 `_PINNED_ACTIVATION_KEYS` 中的公钥验签 |
| 直接改写激活缓存文件 | 可以带上自己的公钥通过 | 拒绝：缓存里的公钥不再被信任 |
| 把别的实例的租约拷过来 | 拒绝（租约绑定实例公钥指纹） | 不变 |
| 租约过期 | 14 天离线宽限后退回 Free，不删数据 | 不变 |

- 构建标记（stamp）机制：manifest 的 `protection.stamps` 声明「某文件的某一整行在受保护构建中替换成什么」。
  行必须恰好出现一次，被标记的文件必须在 `require_native` 中；回执里记录的是替换前（审查过的）源码摘要。
- **正式激活公钥已内置**（`activation-v1`，密钥 ID `bd0ee836abfa2dc611bbae67`，2026-11-09 生成）。
  这对密钥只用于付费套餐：官方服务在用户付费后用私钥签发租约，产品用内置公钥确认租约是官方签的；
  免费用户不涉及它。私钥不在仓库里，生成在开发机的
  `~/.local/share/contextoctopus-official/activation/`（仅本人可读），启用付费前要装到官方 Home
  （`activation-v1.env` 中的 `OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64`）并离线备份，然后从开发机删除。
  已验证：按官方 Home 的方式（Node）加载这把私钥，算出的密钥 ID 与内置的一致、签名能被内置公钥验证；
  在受保护的二进制里，它签的租约得到 `active`，自签的租约被拒绝。
- 轮换：`python deployment/native/protect.py new-activation-key --directory <仓库外目录> --name activation-v2`
  生成新密钥并打印内置条目（已有公钥则用 `pin --public-key`）；新公钥先随一个版本发出去，官方再换用新私钥。
  表为空或条目格式不对时受保护的产品只提供 Free，`check_plan_access` 会检查仓库里的条目都有效。
- 预览环境用的是另一把密钥；要在受保护的包上联调预览付费链路，需把预览公钥临时加入该表。
- 开发检出（未受保护）行为不变：仍可用环境变量开关、信任随租约下发的公钥，便于联调。
- `deployment/pairing.py` 仍负责向官方取租约并写缓存；是否放行由 `PlanAccess` 独立判定。

### 3.4 发布门禁

| 位置 | 检查 |
| --- | --- |
| `build_bundle.py` | 默认受保护；目标平台与构建机相同时，用包内解释器导入全部入口模块（冒烟）；`--source-product` 仅用于开发并在 `runtime.json` 记为 `"protection": null` |
| `tools/verification/product_artifact_gate.py --directory` | 包内文件必须恰好是：审查过的数据文件、回执、一个与回执摘要一致的原生库、回执声明的字节码；每个审查过的 `.py` 必须在回执中且摘要一致；不得有任何 `.py` |
| `deployment/native/release.py package` | 拒绝未受保护、库与回执不一致或仍含源码的包 |
| 桌面端 `release-gate.cjs` / `check-package.cjs` | 同上；并用打包后的解释器实际调用宿主门面 |

## 4. 验证结果（开发机，linux-arm64）

| 项 | 结果 |
| --- | --- |
| 全部 737 个原生模块转 C 并编译 | 零失败，产品源码零修改（除 §3.1 两处与授权加固） |
| 五个平台交叉编译并链接 | linux-arm64、linux-x86_64、windows-x86_64、macos-arm64、macos-x86_64 全部成功 |
| 五个平台静态链接核对（`check_native_linkage.py`） | 每个库从 Python 取用的 290 个符号在同包的 Python 运行库里全部存在；只依赖系统 C 库（Windows 为 UCRT，Linux 不高于 glibc 2.17）；导出 737 个初始化函数，与回执一致；macOS arm64 库带代码签名 |
| 可复现 | 相同输入两次构建，五个平台的原生库逐字节相同 |
| linux-x86_64（用户态模拟器 qemu 下运行真实的 x86_64 包） | 原生库加载、入口导入冒烟通过；创建并启动实例，四个服务健康，自动化 flow `Completed`，MCP/OIDC/Workbench 正常，停止后无残留 |
| Windows（Wine 兼容层 + 模拟器下运行包内的 Windows CPython） | `_oc_native.pyd` 被加载，6 个入口模块全部导入成功，565 个原生模块初始化（与 Linux 相同），完整应用构建成功，授权门禁生效；局限见 §4.2 |
| 从受保护的包创建并启动实例（本地形态） | OC App、Prefect、Omnigent、自动化 worker 四个进程 20 秒就绪；所有日志无 traceback |
| Prefect flow 在无源码的包里执行 | 调度与对账 flow 持续以 `Completed` 结束 |
| HTTP 行为 | `/health/live`、`/v1/server-info`、`/mcp` 401 与资源元数据、OIDC 发现文档、Workbench 健康检查均正常 |
| 备份、停止 | 备份成功；停止后无残留进程 |
| 行为等价 | 127 项 OC App 检查与 472 个 Contexture 测试分别跑在带源码的包与受保护的包上，结论一致，见 §4.1 |
| 导入时间与内存 | 导入完整应用约 2.2 秒（源码加字节码缓存约 1.5–1.8 秒）；单进程常驻内存多约 30 MB |
| 单元测试 | `deployment.tests.test_protect` 11 项、`test_native_runtime` + `test_native_release` 32 项、`test_product_artifact_gate` 35 项、`check_plan_access`、桌面宿主 44 项全部通过 |
| 各平台原生库大小 | linux-arm64 51 MB、linux-x86_64 54 MB、windows-x86_64 52 MB、macos-arm64 57 MB |

### 4.1 行为等价对比

静态规则判断不了「某个第三方库是否要求真正的 Python 函数对象」，所以用行为对比兜底：
同一个源码修订分别构建带源码的包（`--source-product`）和受保护的包，用各自包内的解释器与依赖环境
跑同一批测试，比较每一项的通过/失败结论。

| 测试集 | 带源码的包 | 受保护的包 | 结论不同的项 |
| --- | --- | --- | --- |
| `oc_app/tests/check_*.py`（127 项） | 98 通过 | 96 通过 | 2 项，均为设计使然 |
| Contexture 自带单元测试（472 个） | 393 通过 | 393 通过 | 0 |

两边都失败的项与编译无关：它们需要仓库检出里才有、而安装包里没有的文件或模块（或包内没有 pytest）。
设计使然的 2 项：`check_authorization_architecture` 读取产品的 `.py` 源文件做检查；
`check_plan_access` 会把授权校验关掉再断言放行——在受保护的包里校验关不掉，断言因此失败，
这正是加固生效的证据。

第一次对比发现了一个真实差异（`check_mcp_presentation`：MCP 提示词注册失败），原因是上面提到的
两个 Contexture 模块；把它们列为解释执行后差异消失。这个对比已固化为
`deployment/tests/check_protected_equivalence.py`（约 4 分钟），作为每次调整保护规则或升级工具链后的验证。

### 4.2 Windows 与 x86_64 是怎么验证的，以及还差什么

开发机是 arm64 Linux，没有 Windows、macOS、x86_64，也没有可用的 GitHub Actions 额度。能做的是：

- **x86_64**：用 qemu 用户态模拟器直接运行 x86_64 的安装包（包内解释器、依赖和原生库都是真实的
  x86_64 代码），完成了整机启动。差的只是真实硬件上的一次确认，风险很低。
- **Windows**：在模拟器里用 Wine 运行包内自带的 Windows CPython（MSVC 构建），加载用 GNU ABI 构建的
  `_oc_native.pyd` 并导入全部入口模块。这回答了最大的未知——两种工具链构建的代码能否一起工作。
  Wine 在这个环境里不能创建子进程，所以**多进程的整机启动、安装器、杀毒软件的反应没有验证**，
  这些必须在真实 Windows 上做一次（交接清单 T2）。
- **macOS**：没有任何办法运行，只有静态核对（符号、依赖、CPU 类型、代码签名）。真机验证见 T3。

这次 Windows 验证还发现并修复了一个**与保护无关、原本就存在**的问题：运行时把依赖环境放在
`PYTHONPATH` 上，Python 不会处理其中的 `.pth` 文件，而 pywin32 的模块只能通过 `pywin32.pth` 列出的目录
找到；MCP SDK 在 Windows 上会导入它们，所以 OC App 在 Windows 上启动即失败。现在运行时
（`deployment/native/bundle.py` 的 `site_paths`）会把 `.pth` 列出的目录一并加入搜索路径。

Windows 上的行为测试（模块契约检查的带源码/受保护对比）没有做成：在这套模拟环境里 Wine 运行测试进程会
挂起或在初始化标准输出时失败，这是模拟环境的问题，无法区分产品行为，因此不作为证据。Windows 上的
行为等价由真机上的 `validate_protected_bundle.py` 验证（它包含同一套对比）。

## 5. 残余风险与后续阶段

诚实的边界——以下情况本方案**不能**阻止：

1. **有 Python 与逆向能力的人针对某个版本打补丁。** 产品运行在用户的机器上。原生库没有源码，
   但类名、方法名等标识符仍以字符串形式存在于库中；懂 Python 的人可以写一个自定义启动器，
   在进程内替换 `PlanAccess` 或被门禁保护的服务对象。这比改环境变量难得多，
   但不需要破解签名。任何纯本地校验的软件都有这个上限。
2. **21 个解释执行的模块**（数据模型定义、Prefect flow 绑定、MCP 提示词与资源注册，2.7% 代码行）
   可以被反编译。其中没有授权逻辑。
3. **Electron 宿主脚本与前端**是 JavaScript：界面已压缩且不带 source map，宿主脚本是明文，
   业务逻辑不在其中。
4. **时钟回拨**可以让一份有效租约在宽限期内不失效；联网时租约会被官方的最新状态覆盖。
5. **克隆整个实例目录**（含实例私钥）得到的是同一个实例，官方侧目前不检测并发使用。

按投入产出排序的后续加固（均未实现，等付费功能形成实际收入时再做）：

| 阶段 | 做法 | 挡住什么 |
| --- | --- | --- |
| B1 | 把租约校验与门禁判定做成不可修改的原生类型，被门禁保护的服务直接在 C 层调用它 | 进程内替换（上面的第 1 条的简单形式） |
| B2 | 启动时校验 `envs/` 与原生库的摘要清单，发现改动时只提供 Free | 通过改第三方 `.py` 注入代码 |
| C | **付费代码密钥封装**：付费模块在包内以密文存在，解密密钥只随有效的付费租约由官方下发 | 没有付费账号的人即使绕过全部门禁也没有可运行的付费代码；这是不分包条件下最强的手段，需要官方 Home 与发布流程配合 |
| D | 付费插件不进基础安装包，按账号权益从官方单独下发（OpenViking 已按此方向排除在包外） | 同上，适用于独立的大块付费能力 |

## 6. 操作手册

构建机需要：Python 3.12、`uv`、可访问包索引与 GitHub Releases（首次下载 Zig、Cython 与目标平台的
CPython 归档，之后走缓存）。不需要安装任何 C 编译器。

```bash
# 受保护的包（默认）
python deployment/native/build_bundle.py --output /tmp/oc-runtime --platform linux-x86_64 \
    --release-id 3.1.0-<12 位源码修订号> --web-dist frontend/web/dist

# 开发用：保留源码，不能发布
python deployment/native/build_bundle.py ... --source-product

# 检查一个包
python deployment/native/protect.py verify --product /tmp/oc-runtime/product
python tools/verification/product_artifact_gate.py --directory /tmp/oc-runtime/product

# 行为等价验证（两个包都必须是本机平台）
python deployment/tests/check_protected_equivalence.py \
    --protected /tmp/oc-runtime --source /tmp/oc-runtime-source

# 内置一把官方激活公钥（已有公钥），或在仓库之外生成一对新的
python deployment/native/protect.py pin --public-key activation-public.pem
python deployment/native/protect.py new-activation-key --directory ~/.local/share/contextoctopus-official/activation --name activation-v2

# 在一台真机（Windows / macOS / Linux）上完成全部验收
python deployment/tests/validate_protected_bundle.py --work <目录> --report report.json

# 不运行也能做的核对（任何平台的包）
python deployment/tests/check_native_linkage.py --bundle /tmp/oc-runtime
```

常见情况：

| 现象 | 处理 |
| --- | --- |
| 构建报「would ship as bytecode ... the protection rules allow 5%」 | 新增了大量依赖 pydantic / Prefect 的模块；把模型定义与业务逻辑分开，或评估后调整上限 |
| 构建报「must be native but imports pydantic」 | 授权或门禁模块里引入了 pydantic；移出去 |
| 冒烟报某模块导入失败 | 与源码态行为不一致的地方；多半是代码在运行时读取自己的 `.py` 文件或依赖 Python 栈帧 |
| 等价验证报 `REGRESSION` | 某个模块不能原生编译（常见原因：第三方库要求真正的 Python 函数对象）；按报错定位模块，加入 `protection.interpreted` |
| 新模块必须解释执行 | 加入 manifest 的 `protection.interpreted`，并说明原因 |
| 升级 Cython / Zig | 改 `locks/protect.in`，重新生成 `protect.lock`；下一次构建为冷构建 |
| 构建机内存小被杀 | 用 `--jobs` 降低并行度 |

## 7. 文件索引

| 文件 | 作用 |
| --- | --- |
| `deployment/native/protect.py` | 保护阶段：分层规则、转 C、编译、链接、回执、冒烟、校验 |
| `deployment/native/native_loader.py` | 原生库的入口模块：模块名到库内代码的查找与加载 |
| `deployment/native/locks/protect.{in,lock}` | 锁定的 Cython 与 Zig 版本及哈希 |
| `deployment/product-source-manifest.json` → `protection` | 解释执行规则、必须原生的模块、占比上限、构建标记、冒烟入口 |
| `deployment/tests/test_protect.py` | 规则测试与真实编译测试 |
| `deployment/tests/check_protected_equivalence.py` | 带源码的包与受保护的包的行为对比 |
| `deployment/tests/check_native_linkage.py` | 不运行也能确认的事：目标系统的加载器是否会接受这个库（需要 `lief`） |
| `deployment/tests/validate_protected_bundle.py` | 在一台真机上一条命令完成构建、门禁、对比与整机启动，并输出报告 |
| `.github/workflows/protected-product-validate.yml` | 同一个验收脚本的 Actions 包装；只能手工触发，不会自动消耗额度 |
| `oc_app/modules/plan/application/access.py` | 内置信任锚与强制校验 |
