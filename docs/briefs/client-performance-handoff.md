# OC 客户端与中心性能：交接（2026-11-25）

用户反馈：私有云形态下整个 OC 客户端页面加载和响应都很慢。本文记录已查明的原因、已合入的修复，以及测试部署机需要处理和验证的事项。原始日志与分析数据在分支 `perf/logs-1125` 的 `output/perf/`。

## 一、已查明的原因

| # | 原因 | 证据 | 状态 |
|---|---|---|---|
| R1 | 存储层每次读库都新开 SQLite 连接，并重新分词整个表结构做迁移账本校验；一个请求做 10–170 次 | 本地复现占请求耗时约 95%；部署机 py-spy 主线程热点一致 | 已修复（master） |
| R2 | Contexture `ManagedRuntime._preflight` 每个托管请求和每次 MCP 工具调用都重新校验全部 116 个工具的注册与输入 Schema（约 180 ms，在事件循环上同步执行） | 本地按真实工具集测量；py-spy 中 MCP 调用下的 `check_schema` | 已修复（contexture-mcp a84b8d2，OC 锁定已更新） |
| R3 | 客户端主进程每 30 秒上报连接状态，页面每次都重做兼容检查并短暂撤销"兼容"，推送流断开重连后全部查询失效重拉 | 客户端诊断日志 3 天约 1.9 万次重拉 | 已修复（master） |
| R4 | 首次打开要等身份确认和侧栏数据才显示页面 | 模拟慢服务端测量 | 已改进（master：外壳先出、骨架屏、渐进加载、首屏只取必要数据） |
| R5 | 推送流每 15 秒心跳和每次变更都在内部完整执行一次 `/v1/me` | 代码 | 已修复（master） |
| R6 | 客户端每 30 秒为 `status` 起一个 Python 子进程（约 1.4 s/次） | 客户端诊断日志约 5,900 次 | 已修复（master），未在真实 Electron 中运行 |
| R7 | 托管空闲时每 10 秒调一次 `next-task`；每次刷新在线心跳，满 30 秒写库并广播 `work` 变更，所有客户端随之整类重拉 | 服务端日志每 12 秒一个约 2 s 请求、昼夜不停；`work` 推送间隔集中在 33–40 s；在线心跳表只有 hosted 条目在刷新 | 已按 ADR 0173 改为唤醒（master），未在真实托管电脑上运行 |

已合入 master 的提交：`2c9e8c7b1`（存储连接池）、`2803d7018` / `bdc40e5c1`（首屏）、`13bd8dea7`（30 秒重拉）、`45e5692ce`（Contexture 锁定 a84b8d2）。本地验证：OC 测试 125/126 通过（唯一失败为需要 `OC_RUNTIME_REVIEW_NATIVE_STORAGE` 的已知用例），存储自测、前端类型检查、单元测试、构建、lint 通过；Contexture 本地全量检查通过（2782 passed）。

## 二、测试部署机待办

### T1 部署包含上述修复的版本并实测
- 用 master `45e5692ce` 或更新版本打包并更新私有云中心（`vm-0-13-ubuntu`）与 Windows 客户端。
- 正常使用一天后，按 `perf/logs-1125` 的方式再采一次：服务端 `state/logs/oc-app.log` 中含 `request_id=` 的行，以及 Windows 客户端"诊断 → 导出诊断日志"。提交到新分支，便于前后对比。
- 重点看：服务端真实请求的中位耗时（修复前约 2 s）、并发时是否还排队、耗时是否随运行时间上涨（修复前约每小时 +70 ms，原因未查明，已排除数据增长）、客户端计时与服务端计时之差（修复前中位约 1 s）。

### T2 停用测试机上的旧版 OC 自动驾驶（Omnigent 版）
测试机上仍在运行已从代码中删除的旧托管引擎：
- `~/.local/share/oc-autopilot/current/python/bin/python3 -s -m oc_autopilot run`
- `omnigent.cli server --port 45163`（使用 `~/.local/state/oc-autopilot/omnigent/chat.db`）及 `omnigent.host._daemon_entry` / `omnigent.runner._zygote`

它是 R7 在当前环境中的唯一来源（在线心跳表 `vm-0-13-ubuntu-autopilot`，hosted），也在执行每 3 小时一次的 no-op 轮询任务（`windows-field-lab`，每天 :32 分建任务）。处理要求：
1. 先确认这个每 3 小时的轮询是否仍需要；需要的话迁到新版托管（OC 客户端里的托管按钮）或 OC 的定时数据，再停旧版。
2. 停止并卸载旧版自动驾驶及其 Omnigent 服务与用户级服务单元，保留其状态目录备份即可。
3. 停用后观察：服务端每 12 秒一次的约 2 s 请求、客户端每约 36 秒一次的 `work` 推送应消失。

### T3 分发接口 500 错误
`oc-app.log` 中反复出现（约 54 次）：

```
FileNotFoundError: /opt/contextoctopus/runtime/0.5.6-d43b122bcb82/product/hands/adapters/directory.json
  hands/adapters/directory.py public_directory ← distribution/bundle/setup.py direct_mcp_section / setup_contract
  ← oc_app/modules/system/distribution/adapters/releases.py PrebuiltReleaseCatalog.setup_contract
```

即 `/api/setup`、`/setup` 一类请求读取运行时目录里不存在的 `hands/adapters/directory.json`。请确认 0.5.7 及以后的运行时包是否已包含该文件；如仍缺失，查打包清单为何漏掉它。

### T4 R5、R6 的真实客户端验证
打包后，在 Windows 客户端上确认：连接正常时不再每 30 秒起 Python 子进程（诊断日志中 `runtime-start command=status` 只在启动、操作后和网络变化时出现）；断网与恢复时连接状态仍能正确切换。

### T5 托管唤醒（ADR 0173）的真实运行
设计见 `docs/briefs/hosting-wake-design.md`。旧版自动驾驶（T2）不支持唤醒，验证要用新版托管（OC 应用里的托管按钮，或新的无桌面安装命令）：
1. 托管开启后，"托管的电脑"显示在线；关掉托管或断网后，几秒内变为离线（不再等 90 秒）。
2. 新建一个交给托管的任务，托管应在约 1 秒内领取（本地测量 0.08 秒，原来最长约 10 秒）。
3. 托管空闲 10 分钟内，服务端日志里不应再有它每 12 秒一次的请求；客户端诊断日志里不应再有每约 36 秒一次的 `work` 推送。
4. 对托管中的任务点暂停或停止，托管应即时收到（原来最长约 5 秒）。
5. 断开托管电脑的网络，"这台电脑"卡片应很快显示"连不上你的 OC"，恢复后自动消失。
6. 设一个几分钟后到点的定时任务，到点时托管应按时领取（托管按 `next-task` 返回的 `next_due_at` 本地设闹钟）。

## 三、尚未决定

- 人类会话推送流的可见性判断仍逐条经内部 HTTP 读取（ADR 0173"不做"一节），以及客户端按事件种类精确刷新，后续单独做。
- 运行时间越长越慢的原因（T1 数据回来后再判断）。
