# OC 统一客户端：实现与验收记录

日期：2026-11-06

**结论：开发实现、Windows 开发安装包和本机可执行的自动化门禁已落地；正式双端发布验收尚未完成。**
不能把模拟的 N 机 M Agent、配置好的 Mac CI、未签名安装包写成生产交付完成。

## 交付入口

- [现状摸底与调研](../research/oc-unified-desktop-delivery-2026-11-06.md)
- [详细设计](../briefs/oc-unified-desktop-design.md)
- [实施、打包和验收计划](../briefs/oc-unified-desktop-implementation.md)
- [开发与构建说明](../../desktop/README.md)
- Windows 开发安装包：`desktop/dist/OC-0.1.0-win-x64.exe`
  - 大小：123310389 bytes
  - SHA-256：`DD5E2B35DF40BAA73930B0E71ED2949884F1A0A26739D1041ED4CE4F34A21588`
  - 未签名；未发布到官网，也未替换已有生产安装。

## 已实现的产品外部流程

1. 同一个 OC 产品选择“在这里开始 / 加入已有 OC”；加入不初始化第二份主脑。
2. 先检查本机条件，再收集安装配置。索引配置通过既有 helper 生成私有文件，
   不要求普通用户手写 JSON；高级用户仍可选择既有私有配置。
3. 首次 Owner 设置与机器设备授权分开呈现。设备接入可以恢复 pending 状态，
   不因重试、重启或不确定的交换结果重新签发身份。
4. 额外 Agent 复用已接入机器与 Host，不为每个 Agent 重装后台或重新登记电脑。
5. 受管执行明确授权；普通 MCP 注册不冒充既有 IDE 对话已受管。
6. 已就绪连接恢复进入现有 Workspace；接入管理与业务窗口一次只显示一个。
   业务内容无 Node、preload 或产品管理 IPC。
7. 关闭、后台运行、停止失败和连接丢失有明确反馈；从机不能停止远端主脑。
8. Native bridge 随同 OC 交付；常规 Client/Core 载荷排除 native-only RPC 与桌面代码，
   不产生不完整的跨包依赖。
9. Personal 机器路由从已有 gateway 白名单生成；程序入口继续由上游认证，
   浏览器专用 Account 路由不因此开放。设备批准回到正确的私有 ledger，
   现有官方身份 handoff 与 Owner claim 保留。

官网、Console、Workspace 的主页面职责和内部业务功能没有重做。

## 实际执行的验证

| 门禁 | 本次结果 | 证据范围 |
| --- | --- | --- |
| Python 统一控制、向导、平台与包边界 | 61 项通过 | 生产 handler + 隔离文件系统/fixture I/O；不是真实模型执行 |
| Native IPC、地址、发布门禁与运行协议 | 11 项通过 | Node 单元测试与语法检查 |
| Electron 用户旅程 | 7 项通过 | 真实 Windows Electron；明确的 fixture transport，另含真实 Python 首启 |
| Private transport/handoff Node 测试 | 6 项通过 | 真实 Panel/grant 逻辑，fixture authority/persistence |
| Personal Python transport | 4 项通过 | 开始请求、私有批准、一次性交换、拒绝及元数据覆盖 |
| 既有产品 artifact policy | 38 项通过 | 现有打包边界回归 |
| 既有 Host connect | 13 项通过 | 既有测试，UTF-8 模式 |
| 既有 MCP bridge 与 Windows argv 合同 | 实际 WSL 通过 | loopback fixture server、SSE/JSON、session continuity、Bash 参数传递 |
| PowerShell 5 与 Unicode 路径 | 通过，已计入 61 项 | 真实 PS5 写入/解析安装脚本；真实 WSL 路径转换，强制 OEM 437 场景 |
| Personal nginx | 实际固定镜像 `nginx -t` 通过 | 无网络、无宿主端口、只读配置挂载；容器和临时目录已移除 |
| Windows NSIS + 独立原生组件 | 构建和检查通过 | 没有向用户系统执行安装/卸载 |
| 冻结依赖闭包 | 通过 | 实际 EXE 执行 JSON Schema、YAML、Ed25519、4 个 adapter 与 bridge 资源检查；不打开用户状态 |
| 原生应用图标 | 打包读取检查通过 | OC 图标替代默认 Electron 图标，实际原生读取 ASAR 内 PNG |

N/M 模拟使用 **5 台和 12 台机器，每台 3 种不同接入目标**
（Claude Code / Codex / 通用 MCP），其中一台建立主脑。
覆盖单次登记、共享 Host、追加目标、重复接入、失联不换主、撤销隔离及未知结果保留。
通用 MCP 多消费者幂等复用另行验证；不把这些消费者描述成已接管的独立 IDE Session。

构建使用独立 Python 环境，补齐了实际冻结配置校验需要的 `jsonschema`。
Python、直接/间接依赖的上游许可文件已随运行组件保留。
签名后 verifier 字节发生变化会使生产构建失败，不通过修改已封印应用或关闭校验掩盖问题。

## 尚未通过的正式发布门禁

- 当前环境只有 Windows。Mac Intel / Apple Silicon 的源码路径、doctor 回归与原生 CI 已配置，
  **未实际运行 Mac 构建、DMG 安装或真机生命周期验收**。
- 未提供 Windows 签名、Apple Developer ID / notarization 身份。
- 未准备可供此次客户端发行使用的批准资源：Personal release、最终已签 verifier 与许可、
  批准的 installer OCI digest/version、官方账户 HTTPS origin。
- 新增 Personal edge/Compose 接入合同需要新的批准镜像和签名发行；
  不能声称现有线上旧镜像已经获得这些路由。
- 未使用真实账户完成新机器批准、真实 Provider 登录和 Agent 推理/控制验收。
- 跨版本升级、系统级卸载与数据保留仍需在两个真实平台完成发布演练。
- 一键主脑迁移向导未新增；继续使用既有受控 backup/restore/cutover，不能称为自动迁移已完成。

未推送、未部署、未更改生产账户或用户现有 Agent 凭据。
本任务失败测试留下的已确认临时目录已清理；用户原有未跟踪目录未删除。

## 环境基线限制

全仓 `product_source_boundary.py` 在原有 `.claude/worktrees/`、
`hermes-home/` 材料上失败；没有删除这些目录来制造通过。
针对本次包边界的新增测试及现有 38 项 artifact policy 回归通过。
完整 npm advisory 请求遭配置的包源 HTTP 429 限流，不能视为完整安全审计通过。

## 重现命令

```text
python3 -X utf8 -m unittest discover -s desktop/runtime_tests -v
npm --prefix desktop test
npm --prefix desktop run test:ui
npm --prefix cockpit/panel run build
node --test deployment/tests/personal-machine-routes.test.mjs cockpit/panel/tests/private-device-handoff.test.mjs
python3 -X utf8 -m unittest discover -s deployment/tests -p test_personal_client_transport.py -v
python3 -X utf8 tools/verification/test_product_artifact_gate.py
node deployment/tests/check_personal_nginx.mjs
npm --prefix desktop run dist
npm --prefix desktop run dist:check
```

完整的外部条件与双端验收表见[实施计划](../briefs/oc-unified-desktop-implementation.md)。
