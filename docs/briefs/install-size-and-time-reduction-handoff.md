# 安装包体积与下载、安装、更新时长：方案与交接清单（给部署测试机）

Date: 2026-11-10
Status: 第一批 M0–M4 已由部署测试机落地并完成 Linux x86_64 实包测量；M5–M10 仍按本文的决策边界推进
Related: [原生运行时交接清单](local-native-runtime-handoff.md) · [受保护发行交接清单](protected-release-handoff.md) ·
[Agent 领任务与唤醒交接清单](agent-pull-wake-handoff.md) · ADR 0150 · ADR 0153

## 0. 目标与结论

**终极目标**：一个普通用户从点击下载到能用，以及之后每一次更新，花的时间和流量都落在成熟商业桌面产品的
正常范围内。体积只是手段，衡量标准是 §2 的五项预算。

**结论**：

- Omnigent 与 Prefect 已删除。删除后未裁剪的真实 Linux x86_64 包是 95,157,679 bytes（gzip）；完成 M1–M4 后
  是 **56,184,216 bytes（xz）**，运行时逻辑体积 **229,135,351 bytes**。B1 与按逻辑字节计算的 B3 已达标；
  文件系统实际分配为 237,101,056 bytes，仍需在最终安装目标盘持续观察。
- 体积之外还有四个直接决定时长的问题，此前没有人量过：下载没有进度也不能续传、标准库每次启动都重新编译、
  更新必须整包重下、桌面端没有自动更新。它们都列入本方案。
- 按 owner 的要求，**Caddy 保留在包里**，本地与私有云继续用同一个安装包。
- Windows 与 macOS 的安装包有一个本方案动不了的下限：Electron 外壳本身。预计 Windows 安装器落在
  120–150MB（估算，见 §1.4）。

下文原调研中凡标「实测」的数字都是 2026-11-10 在开发机（linux-arm64，4 核）上量的，做法见附录 A；
§6 是部署测试机随后用真实 Linux x86_64 受保护整包回填的结果。

## 1. 现状与实测

### 1.1 当前整包（来自测试机 2026-11-10 的调研）

| 部分 | 解包体积 | 占比 | 去向 |
| --- | ---: | ---: | --- |
| Omnigent Python 环境（含 340MB 的 Claude 可执行文件） | 583.5MB | 56.0% | 删除中（另一条线） |
| OC / Prefect 核心环境 | 225.2MB | 21.6% | Prefect 删除中；余下部分见 §1.2 |
| 内置 CPython | 97.3MB | 9.3% | 本方案 M1 |
| `_oc_native.so` | 55.1MB | 5.3% | 本方案 M6（收益小） |
| Caddy | 50.9MB | 4.9% | 保留（owner 决定） |
| Omnigent Workbench 前端 | 27.5MB | 2.6% | 删除中 |
| OC Web 前端 | 2.4MB | 0.2% | 不动 |

### 1.2 核心依赖环境：去掉 Prefect 之后（实测）

用开发机 venv 按依赖闭包统计（不含字节码）：

| 闭包 | 包数 | 体积 |
| --- | ---: | ---: |
| 现在（含 Prefect、FastAPI、SQLAlchemy） | 122 | 198.3MB |
| 去掉 Prefect 后（`core.in` 余下的直接依赖 + `pywebpush`） | 45 | 56.1MB |
| 再去掉 `pywebpush`（M5） | 31 | 44.1MB |

余下的大头：`cryptography` 14.1MB、`jsonschema-rs` 12.7MB、`aiohttp` 7.1MB（只因 `pywebpush` 而来）、
`pydantic-core` 4.6MB、`pyyaml` 2.9MB。OC 自己的代码不导入 `sqlalchemy` 和 `fastapi`，它们在 `core.in` 里只为 Prefect 服务，
应当随 Prefect 一并去掉。Windows 上 `mcp` 还会带进 `pywin32`，体积需测试机回填。

### 1.3 内置 CPython：哪些是白带的（实测，拆官方归档统计）

| 分类 | linux-x86_64 | macos-arm64 | windows-x86_64 |
| --- | ---: | ---: | ---: |
| 归档合计 | 98.5MB | 65.3MB | 63.2MB |
| 构建时已删（`include`、`share`） | 3.5MB | 1.3MB | 1.3MB |
| **解释器的第二份副本**（`libpython3.12.so*` / `.dylib`） | 32.8MB | 18.1MB | 无 |
| Tcl/Tk 与 `tkinter` | 9.5MB | 8.3MB | 10.8MB（1288 个文件） |
| pip、`ensurepip`、`Scripts` | 7.5MB | 7.5MB | 12.5MB（893 个文件） |
| IDLE、`turtledemo`、`lib2to3`、`pydoc_data`、`config-3.12-*`、`libs/` 等 | 2.5MB | 2.5MB | 3.4MB |
| 归档自带的 `__pycache__` | 0 | 0 | 4.0MB |
| **需要保留** | **42.7MB** | **27.5MB** | **31.2MB** |

在开发机上对 linux-arm64 归档实际做了这次裁剪：78MB → 34MB，文件数 1439 → 520。`ldd python/bin/python3.12`
只依赖系统 C 库，不依赖 `libpython`。用裁剪前后的两个解释器各自导入核心依赖闭包里的全部模块，
结果完全相同（711 个导入成功，33 个因可选依赖缺失而失败，两边一致），`ssl`、`sqlite3`、`ctypes`、`lzma`、
`zoneinfo`、`multiprocessing` 均可用。

### 1.4 压缩格式（实测）

对「裁剪后的 CPython + 去 Prefect 的核心环境 + Caddy」合成的 156MB 样本：

| 格式 | 压缩后 | 相对现状 | 压缩耗时 | 解压耗时 |
| --- | ---: | ---: | ---: | ---: |
| gzip -9（现状，`GzipFile` 默认级别） | 51.9MB | — | 24s | 1.0s |
| xz -6 单线程 | 36.0MB | -31% | 60s | 1.9s |
| xz -9e 四线程 | 34.5MB | -33% | 87s | — |
| zstd -19 四线程 | 40.5MB | -22% | 21s | 0.25s |
| zstd -22 `--long=27` | 38.9MB | -25% | 79s | — |

Python 自带的 `tarfile` 解 gzip 归档 1.3s，解 xz 归档 2.8s。对原生库样本，xz 比 gzip 小 36%。

由此估算删除与本方案全部完成后的 Linux 包（x86_64）：

| 部分 | 解包 | xz 后 |
| --- | ---: | ---: |
| CPython（裁剪后） | 约 43MB | 约 10MB |
| 核心环境（去 Prefect） | 约 56–60MB | 约 14–15MB |
| `_oc_native.so` | 约 55MB | 约 14MB |
| Caddy | 约 51MB | 约 11MB |
| Web 与其他 | 约 3MB | 约 1MB |
| **合计** | **约 210–215MB** | **约 50MB** |

同样内容用现在的 gzip 约 73MB。Windows 安装器 = Electron 外壳（同类应用通常 80–100MB）+ 运行时
（NSIS 用 LZMA 固实压缩，估 35–45MB），所以估 120–150MB；这个数必须由测试机实测。

### 1.5 字节码（实测）

- **标准库没有预编译。** `build_bundle.precompile` 只编译 `envs/*`，不编译 `python/lib`；运行时又设置了
  `PYTHONDONTWRITEBYTECODE=1`。结果是每个进程每次启动都从源码重新编译标准库。量得的差别：导入一组常用
  标准库模块，有字节码 105ms，没有 564ms。OC 一次启动有多个进程，每个都多付这约 0.45 秒。
  （Windows 归档自带一部分 `__pycache__`，Linux 与 macOS 归档没有。请测试机先在真实包里确认：
  `find python -name '*.pyc' | wc -l`。）
- 依赖环境带字节码时导入一组核心依赖 0.85s，完全不带 1.9s。所以字节码必须有，问题只是怎么带。
- 同时带源码和字节码，xz 后比只带源码多 5.3MB（约 25%）。只带字节码、不带源码（`compileall -b` 后删 `.py`）
  时，核心环境 72MB → 60MB，xz 后 14.0MB，比只带源码还小，文件数减半。

### 1.6 `_oc_native.so`（实测，抽样 55 个模块）

| 做法 | 体积 | 说明 |
| --- | ---: | --- |
| 现状（`-Os`，`-s`） | 5.14MB | 平均每模块约 93KB |
| `-ffunction-sections` + `--gc-sections` | 5.14MB | 无收益 |
| 再加 `--icf=all` | 4.44MB | -14% |
| `--icf=safe` | 5.08MB | 基本无收益 |
| `-Oz` 代替 `-Os` | 4.44MB | 与 `-Os` 逐字节同大小，无收益 |

`zig cc` 不接受 `--icf`，要改成直接调用 `zig ld.lld`。按 55MB 推算，全量约省 8MB 磁盘、xz 后约 1.5MB。

### 1.7 现有流程里影响时长的四个问题（读代码确认）

1. **Linux 安装下载**（`release.py` 的 `_BOOTSTRAP`）：`curl --silent`，没有进度、没有重试、不能续传。
   361MiB 在家用网络上要几分钟，期间屏幕上只有一行字，断一次就从头来。
2. **Linux 更新下载**（`release.py` 的 `_download` / `fetch_runtime`）：单次 `urlopen`，120 秒超时，
   无续传、无进度，每次更新整包重下。
3. **桌面端没有自动更新。** `frontend/client/host` 没有接 `electron-updater`，更新等于用户重新下载并运行
   整个安装器。
4. **下载源是单台 nginx**（`deployment/official/releases.contextoctopus.com.nginx.conf`），没有 CDN。
   下载时长 = 体积 ÷ 两端带宽里较小的那个；源站上行带宽和跨境链路没有人量过。

## 2. 预算（验收标准）

这是建议值，测试机回填实测后由 owner 确认或调整。带宽按用户侧 20Mbps 计。

| 编号 | 项目 | 现状 | 预算 |
| --- | --- | ---: | ---: |
| B1 | Linux 服务器包下载体积 | 361MiB | ≤ 60MB |
| B2 | Windows / macOS 安装器体积 | 317MiB（Windows） | ≤ 150MB |
| B3 | 安装后磁盘占用（Linux 运行时目录） | 994MiB | ≤ 230MB |
| B4 | 从执行安装命令（或双击安装器）到可以打开界面，不含下载 | 未量 | Linux ≤ 60s；Windows ≤ 90s（开着 Defender） |
| B5 | 一次常规更新：下载体积 / 从点击到新版本可用 | 整包 / 30–60s + 下载 | ≤ 20MB / ≤ 45s |
| B6 | 已安装后的冷启动，到界面可用 | 约 1 分钟（含 Prefect） | ≤ 15s |

B1、B3 靠 M1–M5 达到；B5 靠 M8；B2 的下限由 Electron 决定；B4、B6 目前没有基线，第一步就是量出来。

## 3. 措施

按「收益 ÷ 风险」排序。M1–M4 是必须做的第一批；M5–M7 是第二批；M8–M10 涉及结构或花钱，需要 owner 决定。

### 前置条件

Omnigent 与 Prefect 的删除合入 master 之后再开始。两条线都会改 `deployment/native/build_bundle.py`、
`release.py`、`bundle.py`、`locks/`，同时改会冲突；而且本方案的基线必须在删除之后重新量。

### M0 先建立度量（第一步，不改产品行为）

写一个度量脚本（建议 `deployment/tests/measure_bundle.py`），对一个构建好的运行时目录和它的发布归档输出 JSON：

- 每个顶层部分的体积与文件数，以及全包最大的 30 个文件；
- 归档体积、打包耗时、解包耗时；
- 冷启动耗时：从启动命令到每个进程就绪、到 HTTP 入口第一次返回 200。

每做完一项措施跑一次，结果追加到本文 §6 的回执表。没有这一步，后面的每一项都无法判断是否值得。

### M1 裁剪内置 CPython

改 `build_bundle.install_python`，在现有删除 `include`、`share` 之后再删：

| 平台 | 删除 |
| --- | --- |
| Linux | `lib/libpython3.12.so*`、`lib/libpython3.so`、`lib/libtcl*`、`lib/tcl9*`、`lib/tk9*`、`lib/itcl*`、`lib/thread*`、`lib/pkgconfig`、`bin/` 下除 `python*` 以外的脚本 |
| macOS | `lib/libpython3.12.dylib`（**先核对**，见下）、Tcl/Tk 同上 |
| Windows | `tcl/`、`DLLs/tcl*.dll`、`DLLs/tk*.dll`、`DLLs/_tkinter.pyd`、`Scripts/`、`libs/` |
| 全部 | 标准库里的 `site-packages/pip*`、`ensurepip`、`idlelib`、`tkinter`、`turtledemo`、`turtle.py`、`lib2to3`、`pydoc_data`、`config-3.12-*`、`venv`、`__phello__`、`lib-dynload/_tkinter*` |

预期：Linux x86_64 约 -52MB，macOS arm64 约 -36MB，Windows 约 -27MB 且少约 2400 个文件。

必须核对的事：

- **macOS**：`otool -L python/bin/python3.12`。只有当它不引用 `libpython3.12.dylib` 时才能删。开发机没有 macOS，
  这一条没有验证过。
- **Windows**：`python312.dll` 是解释器本体，不能删。`libs/` 是导入库，只在构建期链接 `_oc_native.pyd` 时用；
  链接取的是缓存里的头文件副本（`protect.link` 的 `-L`），请确认删包内副本不影响构建。
- `deployment/tests/check_native_linkage.py` 在 macOS 上从 `libpython3.12.dylib` 和 `bin/python3.12` 两处取导出符号，
  删除后只剩后者，核对脚本仍应通过；Linux 分支同理确认。
- 包内有没有任何地方调用 `-m pip`、`venv`、`ensurepip`（在仓库里搜过 `deployment/`、`desktop/`、桌面宿主脚本，
  没有运行时调用；`ops/deploy/up.sh` 用的是另一个 venv）。

通过标准：`validate_protected_bundle.py` 六步全过；三个平台真机启动正常。

### M2 发布归档从 gzip 改为 xz

- `release.package_runtime`：`gzip.GzipFile` 换成 `lzma.LZMAFile(format=FORMAT_XZ, preset=6)`，
  归档名 `oc-runtime-<version>-<platform>.tar.xz`（`release_host.artifact_name`）。
- 安装脚本 `_BOOTSTRAP`：`tar -xzf` 改 `tar -xJf`，必需命令清单加 `xz`。
- 更新器 `fetch_runtime` 用 `tarfile.open` 自动识别格式，包内解释器带 `lzma`（已在裁剪后的解释器上确认可导入），
  不需要改逻辑。
- 同步改 `deployment/tests/test_native_release.py` 里写死的文件名、`release_host.py` 的文档串，
  以及发布主机上按扩展名匹配的任何规则。

要验证的事：

- **确定性**：同一台机器两次打包逐字节相同（现有要求）。xz 的输出与 liblzma 版本有关，
  请在发布机上固定版本并记录；不要用多线程压缩，Python 的 `lzma` 不支持，也会改变输出。
- **最小化系统上有没有 `xz`**：在 Debian 12、Ubuntu 22.04 / 24.04、Rocky 9、Alibaba Cloud Linux 3、
  TencentOS 的最小镜像上各跑一次安装脚本。任何一个缺 `xz`，就让安装脚本给出明确的安装提示；
  不要为此再发一个 gzip 包（owner 要求安装包只有一种）。
- 打包耗时会比 gzip 长（样本上 60s 对 24s），在可接受范围内；回填实际数字。

选 xz 而不选 zstd 的理由：体积更小（-31% 对 -22%），Python 3.12 标准库能解，服务器上普遍自带；
zstd 解压快 1.7 秒，但对一次安装没有意义。

### M3 字节码：标准库也预编译

最小改动：`build_bundle.precompile` 的目录清单加上 `python/lib/python3.12`（Windows 是 `python/Lib`），
沿用现有的 `UNCHECKED_HASH`。每个进程启动省约 0.45 秒，包体 xz 后多约 2MB。

注意 `precompile` 在宿主 Python 不是 3.12 时会整个跳过，只打印一行提示。发布构建必须把这种情况当作失败，
否则会悄悄发出一个启动慢一倍的包。

进一步的可选项（M3b，单独验证，不通过就不做）：依赖环境与标准库**只带字节码**，即 `compileall -b` 后删除 `.py`。
收益是 xz 后比现状小约 5MB、文件数减半（对 Windows 安装速度有利）、启动不变。风险是个别库会读自己的源码
（`inspect.getsource` 一类）或依赖 `__file__` 指向 `.py`；报错堆栈也不再显示源码行。用受保护包与对照包的
等价性测试（127 项 OC App 检查、472 个 Contexture 测试）加一次真机全流程来判定。

### M4 下载有进度、能重试、能续传

- 安装脚本：去掉 `--silent`，改 `--progress-bar`；加 `--retry 5 --retry-delay 2 --retry-connrefused`
  和 `-C -`；`.partial` 文件校验失败时才删除，下次运行接着下。下载前打印一行体积，例如「正在下载运行组件
  （约 50MB）」。
- 更新器 `_download`：按 `Range` 续传到同一个 `.partial`；失败后保留，下次接着下；把已下载字节数通过回调
  交给界面显示进度。总大小和 SHA-256 校验保持不变，续传不放松任何校验。

通过标准：下载到一半断网再恢复，安装与更新都能接着完成，最终校验通过；用限速（如 `tc` 或 `curl --limit-rate`）
模拟 2Mbps 时全程有进度显示。

### M5 用自有实现替换 `pywebpush`

`pywebpush` 只在 `oc_app/modules/notifications/adapters/push.py` 一处使用，却带进 `aiohttp` 等 14 个包、约 12MB。
Web Push 的两部分（VAPID 签名的 JWT、RFC 8291 的 `aes128gcm` 内容加密）用包里已有的 `cryptography` 加
`httpx2` 可以实现，约百行。

验证：对 Chrome、Edge、Firefox、Safari 各发一条真实推送并在浏览器里收到；订阅失效（404 / 410）的处理与现在一致。
这是安全相关代码，实现时对照 RFC 8291 附录的测试向量写单测。收益不大，排在第二批。

### M6 `_oc_native` 链接期去重（可选，收益小）

`protect.py` 的编译加 `-ffunction-sections -fdata-sections`，链接改为直接调用 `zig ld.lld` 并加
`--gc-sections --icf=all`（macOS 是 `ld64.lld`，Windows 是 MinGW 驱动，参数形式不同，逐平台确认）。
记得提高 `CACHE_EPOCH`。

收益约 -14%（磁盘约 8MB，下载约 1.5MB），可能减少每进程常驻内存（受保护发行已知问题 K5），请一并测量。
风险：`--icf=all` 会让内容相同的两个函数共用一个地址，依赖函数指针比较的代码会受影响；Cython 的运行时里有这类比较。
只有等价性测试与三平台真机全流程都通过才合入。`-Oz` 与 `--icf=safe` 已量过，没有收益，不必再试。

### M7 Windows 安装速度

Windows 上安装耗时主要取决于文件数量（每个文件都要经过 Defender 扫描）。先量：在开着实时保护的 Windows 上，
安装器从开始到结束的耗时，以及安装后的文件总数。M1 已经少约 2400 个文件，M3b 再减半。如果仍然超出 B4：

- 把标准库打成 `python312.zip`（Windows 的 CPython 原生支持，官方嵌入式发行就是这种布局）；
- `electron-builder` 的 `nsis` 段确认用固实 LZMA（`compression: "maximum"`），并测它对安装耗时的影响，
  体积与解压速度二者取其平衡。

### M8 分层更新（需要 owner 决定后再做）

日常发版变的只有产品层（`product/_oc_native.*`、`web/`、`facade/`，xz 后约 15MB）；CPython、依赖环境、
Caddy 只在锁文件变化时才变。建议：

- 首次安装仍是**同一个完整包**，不改变「安装包只有一种」。
- 发布清单 `release.json` 在完整包之外，为每个平台增加一个「产品层」归档，并记录它所依赖的底座指纹
  （`python_archive_sha256`、`core_lock_sha256`、Caddy 版本，三者 `runtime.json` 里已经有）。
- 更新器比较本机当前版本的底座指纹：相同就只下载产品层，把底座从当前版本目录硬链接到新版本目录，再解入产品层；
  不同就下载完整包。签名、校验、原子切换、回滚的方式都不变，两种归档都由同一份签名清单约束。

收益：常规更新从整包（约 50MB）降到约 15MB，B5 达标。代价：清单格式升版（`MANIFEST_SCHEMA`、
`CATALOG_SCHEMA`），发布主机与公网验证脚本要认识新的归档。这是发布合同的变更，实施前应写一份 ADR。

### M9 桌面端更新方式（需要 owner 决定）

现在桌面端更新等于重装。两条路：

- 接 `electron-updater`，用它的块级差分（blockmap）。改动集中在宿主，但 macOS 需要签名与公证过的 zip 源，
  Windows 需要 Authenticode 签名，否则系统会拦。
- 外壳与运行时分开更新：Electron 外壳很少变，运行时放在用户数据目录，复用 M8 的分层更新。更新体积最小，
  但已签名的 macOS 应用包内容不能被改动，运行时必须搬出应用包，改动面更大。

本方案不替 owner 选，只记录：不做这一项，B5 在桌面端无法达标。

### M10 下载源（需要 owner 决定，涉及费用）

先量再决定。在测试机之外找三处网络（国内家用宽带、国内云服务器、海外）下载当前归档，记录平均速率与耗时。
如果任一处低于 10Mbps，说明瓶颈在源站带宽或跨境链路，缩小体积解决不了，需要在源站前面加 CDN 或对象存储。
归档不可变且由签名清单约束，放到任何 CDN 上都不降低安全性；`catalog.json` 与 `install.sh` 要设置短缓存。

## 4. 实施顺序

| 步骤 | 内容 | 依赖 |
| --- | --- | --- |
| 1 | 等 Omnigent、Prefect 删除合入；清理 `core.in` 里只为 Prefect 服务的依赖 | 另一条线 |
| 2 | M0 度量脚本；量出删除后的基线，填 §6 | 1 |
| 3 | M1 CPython 裁剪 | 2 |
| 4 | M3 标准库预编译 | 2 |
| 5 | M2 xz 归档 | 2 |
| 6 | M4 下载进度与续传 | 5 |
| 7 | 第一批整体验收（§5），回填 §6，对照 §2 | 3–6 |
| 8 | M10 下载速率测量；M7 Windows 安装耗时测量 | 7 |
| 9 | M5、M3b、M6 逐项单独做、单独验证，不达预期就放弃 | 7 |
| 10 | 把 M8、M9、M10 的数据交给 owner 决定 | 8 |

每一项单独提交，这样任何一项出问题都可以单独回退。

## 5. 验收

每一项措施完成后：

```bash
python ops/source_manager.py prepare --id contexture
python deployment/tests/validate_protected_bundle.py --work <临时目录> --report report.json
python deployment/tests/measure_bundle.py ...        # M0 新增
```

第一批（M1–M4）整体完成后，三个平台各做一次真机全流程：

| 编号 | 环境 | 做什么 | 通过标准 |
| --- | --- | --- | --- |
| A1 | Linux x86_64 干净服务器（2 核 4G） | 用安装脚本从零安装 | 有下载进度；B1、B3、B4 达标；服务就绪 |
| A2 | 同上 | 下载中途断网后重跑 | 续传完成，校验通过 |
| A3 | 同上 | 从上一个版本更新 | 更新成功；回滚路径仍可用 |
| A4 | Linux arm64 | 同 A1 | 同 A1 |
| A5 | 六种最小化发行版镜像 | 只跑安装脚本 | 能解包，或给出明确的缺少 `xz` 的提示 |
| A6 | Windows（开启 Defender 实时保护） | 安装器安装、首次启动、退出 | B2、B4、B6 达标；无残留进程 |
| A7 | macOS arm64 | 安装、首次启动、退出 | 签名与公证仍通过；B2、B6 达标 |
| A8 | 任一平台 | 网页推送、MCP 连接、OIDC 登录、备份、自动化流 | 与裁剪前行为一致 |

A6、A7 同时是受保护发行交接清单里 T2、T3 的内容，可以合并做。

## 6. 回执表（测试机填写）

| 阶段 | Linux 包 | Linux 解包 | 文件数 | Windows 安装器 | 打包耗时 | 安装到可用 | 冷启动 | 更新 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 现状（2026-11-10） | 361MiB | 994MiB | — | 317MiB | 208s | — | 约 60s | 30–60s |
| 删除 Omnigent、Prefect 后 | 95,157,679 B（gzip） | 271,818,067 B 逻辑 / 280,920,064 B 分配 | 3,879 | — | 48.50s | 3.84s 解包 | — | 整包 |
| + M1 + M3 + M2 | **56,184,216 B（xz）** | **229,135,351 B 逻辑 / 237,101,056 B 分配** | **3,465** | — | 142.48s | 5.59s 解包 | 待最终实例回填 | 整包 |
| + M4（最终中心 OC，private.20） | **56,175,676 B（xz）** | **229,057,121 B 逻辑 / 237,031,424 B 分配** | **3,465** | — | 同上 | 4.24s 解包；下载显示进度并可续传 | **11.64s 到公网 HTTP 200 / 11.62s `oc-app` ready**；17.15s 整个 systemd 命令完成 | 整包；断线保留 partial 并续传 |
| + M5 / M3b / M6（各自一行） | | | | | | | | |

说明：M3 后包内共有 507 个 `.pyc`。M2 把发布机构建时间增加约 94 秒，但用户侧解包只增加约 1.75 秒；
这是以一次发布成本换约 39MB 下载量，符合当前优先级。M4 的 Range 续传、源站忽略 Range、传输中断重连、
partial 保留和最终校验均有自动化测试。private.20 的启动数据来自正式 systemd 实例与公网 HTTPS 入口，
运行服务只有 `oc-app` 和 `edge`；公网 HTTP 可用时间满足 B6 的 15 秒预算。

## 7. 已知风险与没有验证的事

| 编号 | 内容 |
| --- | --- |
| R1 | 已在 Linux x86_64 构建真实裁剪后受保护整包；Windows 与 macOS 的真实安装器仍未回填 |
| R2 | macOS 上删除 `libpython3.12.dylib` 没有验证（M1 的 `otool` 核对是前提） |
| R3 | Prefect 删除后的 Linux x86_64 核心环境已进入最终实包；Windows 多出的 `pywin32` 尚未计入 |
| R4 | Windows 安装器 120–150MB 是估算；Electron 外壳是下限，要再往下只能换外壳技术，不在本方案内 |
| R5 | `_oc_native` 的 55 个模块是从缓存里隔十取一抽的样，缓存里混有旧版本对象；14% 是量级判断，不是全量结果 |
| R6 | Linux 私有云实例已实测 11.64 秒到公网 HTTP 200，满足 B6；Windows/macOS 的冷启动仍待真机回填 |
| R7 | xz 归档的逐字节可复现依赖 liblzma 版本固定 |
| R8 | 源站带宽与 CDN 的必要性完全没有数据（M10） |

## 8. 需要 owner 决定的事

| 事项 | 何时需要 |
| --- | --- |
| §2 的预算数字是否认可 | 第一批验收后，对照实测 |
| M8 分层更新是否做（发布清单格式要升版，需要 ADR） | 第一批完成后 |
| M9 桌面端更新走哪条路 | 第一批完成后 |
| M10 是否在源站前加 CDN 或对象存储 | 拿到三处网络的下载速率后 |

## 附录 A：实测做法（可在测试机重做）

- **依赖闭包**：在装有全部核心依赖的 venv 里，用 `importlib.metadata` 从直接依赖出发沿 `Requires-Dist` 展开，
  累加每个发行包登记的文件体积，排除 `__pycache__`。
- **CPython 分类**：对 `.gen/native-cache/cpython-3.12.16+20261026-*-install_only_stripped.tar.gz`
  执行 `tar -tvzf`，按路径归类累加。
- **裁剪验证**：解开 linux-arm64 归档，保留一份原样、一份按 M1 删除；两个解释器各自以 `-s -I` 导入核心环境
  目录下的全部模块并比较输出。
- **压缩**：`tar --sort=name --mtime=@0 --owner=0 --group=0` 打成同一个 tar，再分别用
  `gzip -9`、`xz -6 -T1`、`xz -9e -T4`、`zstd -19 -T4`、`zstd --ultra -22 --long=27` 压缩并计时。
- **字节码**：`python -m compileall --invalidation-mode unchecked-hash` 前后比较体积；用 `-B` 与清空
  `__pycache__` 组合出三种状态，各跑三次导入计时。
- **原生库**：从 `.gen/native-cache/protect/c` 取 55 个互不重名的 C 文件，用缓存里的 Zig 0.17.1 以
  `-target x86_64-linux-gnu.2.17` 和 `protect.py` 的现有参数编译，再以不同链接参数用 `zig ld.lld` 链接比较。
