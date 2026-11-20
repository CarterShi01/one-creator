# 托管并入 OC 应用：实现交接（给部署测试机）

Date: 2026-11-20

决策：[ADR 0166](../adr/0166-hosting-agents-is-part-of-the-oc-application.md)（托管是应用的一部分），
[ADR 0164](../adr/0164-an-agent-takes-work-when-its-person-says-so.md)（普通 Agent 不再自我唤醒），
[ADR 0163](../adr/0163-connecting-an-agent-is-one-mcp-connection.md)（接入就是一次 MCP 连接）。

## 1. 做了什么

用户在有 Agent 的电脑上打开 OC 应用，到「自动化 → 执行 → 这台电脑」点「在这台电脑上开启托管」，
应用自己完成登记、启动和看护。没有安装命令、安装码、终端问答，也没有独立的产品名。

| 层 | 文件 | 内容 |
| --- | --- | --- |
| 托管组件 | `autopilot/oc_autopilot/hosting.py` | 供应用调用的 JSON 控制面：`status / agents / enable / disable / project-add / project-remove / configure`，一条请求进、一条 JSON 出 |
| 托管组件 | `autopilot/oc_autopilot/cli.py` | 新增 `oc-autopilot hosting`；`run --owned`：标准输入关闭即交回任务并退出 |
| 应用主进程 | `frontend/client/host/lib/hosting.cjs` | 定位组件、申请登记码、启动与看护子进程、有界重启、随应用恢复、连接改变即停、移除 |
| 应用主进程 | `frontend/client/host/main.cjs`、`preload.cjs` | IPC `oc:hosting`；文件夹由系统选择框选出；托管运行时关窗转托盘、退出前确认 |
| 打包 | `frontend/client/host/scripts/stage-hosting.cjs`、`electron-builder.config.cjs` | 把已解包的组件放进 `build/hosting` 并写 `hosting.json`；存在时才打进 `resources/hosting` |
| 界面 | `frontend/workspace/src/surfaces/automation/machines.tsx`、`platform/hosting.ts` | 「这台电脑」面板；原「机器 / 添加机器」改为「托管中的电脑 / 添加没有桌面的电脑」 |

没有数据或 schema 迁移。OC 服务端没有新接口：登记仍走 `POST /v1/account/autopilot/registrations` 与
`/v1/account/autopilot/register`，移除仍走 `/v1/work/machines/remove`。

## 2. 本机实际运行的检查

开发机：无 root、无 Electron、无 Omnigent 引擎的 Linux arm64。

| 命令 | 结果 |
| --- | --- |
| `autopilot`: `python -m unittest discover -s tests` | 52/52 通过（含新增 `test_hosting.py` 7 项） |
| `frontend/client/host`: `node --test tests/hosting.test.cjs` | 10/10 通过 |
| `frontend/client/host`: `node --test tests/hosting-component.test.cjs` | 1/1 通过：主进程模块驱动**真实** Python 组件完成登记、文件夹、设置、移除（对端为假的 OC 登记接口） |
| `frontend/client/host`: `node --test tests/*.test.cjs` | 125 通过，11 失败：全部因本机未安装宿主依赖（`lowdb`、`app-builder-lib`），与改动无关 |
| 手工：真实组件 `run --owned` | 启动后保持运行；关闭标准输入后立即以 0 退出。引擎不存在时它每 60 秒重试并留下日志 |
| `frontend/client`: `tsc -b`、`npm run lint` | 通过 |
| `frontend/client`: UI 契约 `hosting.spec.ts` | 7/7 通过 |
| `frontend/client`: UI 契约 `first-run / native-features / diagnostics / entry` | 通过（与 hosting 合计 27 项） |
| `frontend/workspace`: `tsc -b`、lint、`npm test` | 通过，98/98 |
| `frontend/web`: UI 契约 `smoke`（自动化、Agent 部分）、`setup`、`agent-adapters` | 37/37 通过 |
| OC 后端：`check_work_leases / check_work_autopilot / check_work_lease_composition / check_automation(_mcp)` 等 | 通过 |
| `docs/adr/scripts/validate-adr.py`、`check_current_system_docs.py` | 通过 |

## 3. 没有做、没有验证的（请部署测试机完成）

按重要性排序。前三项是这次交接的实质内容。

### T1. Windows 上引擎能否原生运行 —— 最大的未知

托管组件目前只在 Linux x86_64 / arm64 完成过构建与真机验收；ADR 0155 明确写了 Windows 不承诺。

请在真实 Windows 11 上验证：

1. 能否为 Windows 构建组件（固定 CPython + `autopilot/omnigent/requirements.lock` 的依赖 + 打过补丁的 Omnigent）。
   `deployment/official/autopilot_bundle.py` 目前只有 Linux 平台矩阵。
2. `omnigent start --non-interactive` 能否在原生 Windows 启动本机 server 与 Host。
3. Host 能否驱动已登录的 Claude Code 与 Codex 完成一轮会话（它们在 Linux 上依赖终端转发，Windows 上是否可用未知）。
4. `autopilot/oc_autopilot/service.py` 只有 systemd 与 launchd；应用拥有进程后不需要它，但请确认 `run --owned` 在 Windows 上不触及它。
5. `autopilot/oc_autopilot/cli.py` 的 `cmd_run` 注册 `SIGTERM`/`SIGINT`；Windows 上 `signal.SIGTERM` 可注册，但请实际确认关闭标准输入能让进程退出并交回任务。

**若第 2 或第 3 步不成立**：不要硬凑。回报结论，由开发侧为 Windows 另写只驱动 Claude Code / Codex 的轻量驱动
（接口见 `autopilot/oc_autopilot/engine/base.py`）。在此之前 Windows 安装包不携带组件，页面会显示
“这个版本的 OC 在这台电脑的系统上还不能托管 Agent”，这是设计好的降级，不是故障。

### T2. 把组件打进安装包

`electron-builder.config.cjs` 只在 `frontend/client/host/build/hosting/hosting.json` 存在时才打包组件。发布流程需要增加一步：

```sh
# 先得到该平台已校验、已解包的组件目录（deployment/official/autopilot_bundle.py 的产物）
node frontend/client/host/scripts/stage-hosting.cjs <解包目录> [--platform win32|darwin|linux]
```

请确认并补齐：

1. 发布脚本（`scripts/build-runtime.cjs` / 发布流水）在打包前调用上面这一步，并把组件纳入现有的受保护发行校验
   （无 `.py` 源码、签名、摘要）。`scripts/release-gate.cjs` 与 `verify-signed-resources.cjs` 目前不认识 `resources/hosting`。
2. **macOS**：组件里的可执行文件与动态库需要随应用一起签名和公证，否则会被 Gatekeeper 拦截。
3. **实际体积**：独立组件压缩后 47–56 MB（Linux）。请测量打入后的安装包与安装后占用，并评估与
   `resources/runtime` 共用同一份 CPython（两者现在各带一份）。
4. 组件的 `python/bin/omnigent` 启动器依赖 `sys.executable` 旁边的相对位置，请确认装进 `resources/hosting` 后仍成立。

### T3. 真实端到端（Linux 或 macOS 桌面，装了已登录的 Claude Code 或 Codex）

1. 安装带组件的应用，连接中心 OC，允许这台电脑。
2. 「自动化 → 执行 → 这台电脑」：状态为“未开启”，页面上没有命令、安装码或下载字样。
3. 点「在这台电脑上开启托管」：数秒内变为“托管中”；中心 OC 的「托管中的电脑」里出现这台电脑且在线。
4. 「项目文件夹」：选一个项目 → 弹出系统文件夹选择框 → 选定后出现在列表里。选主目录或磁盘根应被拒绝并有中文说明。
5. 「检查这台电脑上的 Agent」：已登录的 Agent 显示“就绪”，未登录的显示“需要登录”。
6. 新建一个有明确验收标准的「自动驾驶」任务：这台电脑在数秒内领取，Agent 开工，直到提交。
7. 任务进行中点「停止托管」：任务被交回（不是等租约过期），中心 OC 显示这台电脑离线。
8. 再次开启：不再登记（OC 的凭证列表里没有新增一条），立即恢复。
9. 任务进行中关窗：应用转入托盘，任务继续。从托盘退出：弹出“会停止这台电脑的托管”确认；确认后任务交回。
10. 重新打开应用：托管自动恢复，不需要点任何按钮。
11. 任务进行中强杀应用主进程：托管进程应随之退出并交回任务（标准输入关闭）。请确认没有残留进程。
12. 在「管理」里断开当前 OC 或退出登录：托管立即停止；改连另一个 OC 后，项目文件夹名单为空。
13. 「从 OC 移除这台电脑」：确认后，中心 OC 的机器列表与凭证列表里都不再有它。
14. 导出诊断日志：`hosting` 事件只有 `stage / result / code`，没有路径、项目名、地址或凭据。
15. 检查 `<应用状态目录>/hosting/config/credentials/machine` 权限为仅本人可读（Windows 上请确认 ACL）。

### T4. 其余未验证

- **Electron 旅程没有为托管新增用例**，`main.cjs` 里的 IPC、文件夹选择框、关窗转托盘、退出确认都只做了语法检查，
  没有在 Electron 里运行过。请至少补一条：脚本化组件（`OC_DESKTOP_HOSTING_COMMAND` 指向一个假程序）下的开启 → 停止。
- **开机自启未实现**。重启电脑后需要打开一次 OC，托管才会恢复。是否需要、怎么做（登录项 + 隐藏启动）请回报后再定。
- **引擎缺失时的表现**：组件进程会留着每 60 秒重试，页面此时显示“托管中”，只有点「检查这台电脑上的 Agent」才会看到引擎没起来。
  若真机上常见，需要让组件把“引擎未就绪”主动报给应用。
- **同机已有命令行安装**：应用把组件状态放在自己的目录里，两者互不干扰，但同一台电脑会以两个机器身份登记。未做合并或提示。
- **GitHub Copilot**：命令行里 `agents --enable copilot` 会用 pip 安装 SDK；应用内没有对应入口，受保护的组件里也不应运行 pip。

### T5. 与 Mac 客户端合并后的行为（提交 `b903bd376` 变基在 `2343ffb13` 之上）

`main.cjs` 有三处与 Mac 生命周期的改动合并，只做过语法检查：

- macOS 上关窗先走“隐藏到 Dock”，托管照常继续；从菜单或 Dock 退出时才出现“会停止这台电脑的托管”的确认。请在 Mac 上确认两条路径。
- Windows / Linux 上托管运行时关窗转入托盘，不再出现原来的“停止本机运行并退出”三选一；请确认本机 OC（`create` 模式）与托管同时开着时，
  从托盘退出仍会先问托管、再问本机 OC。
- 应用启动时 `hosting.resume()` 与更新检查并行，请确认互不影响。

## 4. 回滚

- 应用回滚到上一版本：页面回到「机器 / 添加机器」，托管组件进程不会被启动。已登记的这台电脑仍在 OC 的机器列表里，
  可在页面上移除。应用状态目录下的 `hosting/` 可以直接删除。
- 服务端无需回滚：这次没有改服务端接口。
- ADR 0164 的删除（唤醒、`ping-agent`）是独立提交 `38b892c3`，与托管无关，可单独处理。
