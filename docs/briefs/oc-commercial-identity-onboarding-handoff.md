# OC 身份与 Onboarding 重构：实现交接（给部署测试机）

Date: 2026-11-20

设计：[oc-commercial-identity-and-onboarding-terminal-design.md](oc-commercial-identity-and-onboarding-terminal-design.md)（§21 为 review 与调整）
决策：[ADR 0162](../adr/0162-one-account-four-authorizations-and-no-declared-sign-in.md)

## 1. 提交

基于 `master@f00021d3`，线性追加，均已推送到 `origin/master`：

| SHA | 内容 |
| --- | --- |
| `5616c57f02fcc7f2a34d1afbab004b6d7b35f762` | Official Home：回调分阶段日志、换码超时与重试、地址族窗口、上游可达性；账户页认领确认、认领后提示、“连接我的 OC”选择页 |
| `b8e4e0bb15ad2b3aa77ff09fe64deec4de2c43c1` | 私有实例：设备批准页、拒绝/失败回送、阶段日志、`server-info` 增补；官方非 Owner 说明页；Linux `finish-setup`；认领安全码 |
| `32c458408ef8cda2eb84cdbfb397c371a307709c` | Client：删除假登录页，新首屏，认领与设备授权自动衔接，四个 phase，宿主阶段日志 |
| 本文件所在提交 | ADR 0162、设计文档同步、review 记录、本交接 |

提交信息都带 `[skip ci]`，没有触发 GitHub Actions。没有构建安装包，没有签名产物，没有改动任何生产环境。

## 2. Authority 影响

- **Official Home**：不新增任何对实例的调用。新增只读的上游可达性探测（对身份提供方 origin 的无凭据 `HEAD`）。
  handoff 的签发规则未变（仍只给 Owner）；被拒绝时的响应由 JSON 改为 HTML 说明页。
- **私有实例**：设备授权的签发条件未变（浏览器会话 + 明确批准 + PKCE + 单次 code）。新增“不允许”和失败回送，
  二者都只会结束流程，不会签发任何东西。
- **Client**：不再有任何本地“已登录”标记。新增两个 IPC：`oc:owner-claim`（只打开本机 OC 自己报告且形状匹配的认领页）
  和 `oc:chosen-oc`（单次读取宿主记住的“刚在账户页选中的 OC”）。页面仍看不到设备凭据。
- **Agent**：未改动。一次性验证码流程保留，回归检查通过。

## 3. 数据、schema 与回滚

- 无迁移。Home state、实例数据库、绑定文件、设备与 Agent 凭据格式均未变。
- 回滚任一组件到上一版本都安全：新增字段均为增量，旧读者忽略它们。
- Client 回滚到 0.4.18 会重新出现旧的“先登录”页；它不构成安全绕过（它从来不授予任何东西），但会恢复本次要
  消除的体验问题，因此只应作为临时措施。
- 新环境变量（均可不设）：`OC_IDENTITY_FAMILY_ATTEMPT_TIMEOUT_MS`（默认 2500）、
  `OC_IDENTITY_EXCHANGE_TIMEOUT_MS`（默认 12000）、`OC_IDENTITY_UPSTREAM_PROBE_INTERVAL_SEC`（默认 300，0 关闭）。

## 4. 本机实际运行的检查

开发机为无 root、无 Electron、无真实 WorkOS 的 Linux arm64。

| 命令 | 结果 |
| --- | --- |
| `official/identity`: `npm test` | 44/44 通过 |
| `official/site`: `npm test` | 52 通过，1 失败：`tests/update-metadata.test.mjs`，在 `f00021d3` 上同样失败，与本次无关 |
| `official/site`: `npm run build` + `npm run test:browser` | 12 组全部通过（含认领确认、认领后提示、连接选择页、上游不可达提示） |
| `official/site`: `tsc -p account/tsconfig.json --noEmit` | 通过 |
| `python -m oc_app.tests.check_http_session` | 通过（含批准页内容、拒绝、失败回送、阶段日志无秘密） |
| `check_account_credentials / check_account_device_authorizations / check_account_http_session / check_mcp_oauth_http / check_human_single_facade / check_account_identity` | 全部通过（Agent 与账号回归） |
| `python -m unittest deployment.tests.test_native_runtime` | 48/48 通过（含新增的 `ServerFinishSetupTest` 3 项） |
| `python -m unittest desktop.runtime_tests.test_account_service desktop.runtime_tests.test_runtime desktop.runtime_tests.test_native_center` | 通过 |
| `frontend/client`: `tsc -b`、`npm run lint` | 通过 |
| `frontend/client`: `playwright test --config playwright.ui-contract.config.ts` | 全量跑过一次：81 通过，3 跳过，3 失败。其中 `diagnostics.spec` 是本次改动所致（仍在找旧的登录标题），已修复并与 `first-run.spec`（14/14）、`entry.spec`、`operation-logging.spec` 一起重跑通过；另两项为环境原因且未重跑全量：`primitives.spec`（性能阈值）、`resource-stream.spec`（本地夹具进程起不来） |
| `frontend/client/host`: `node --test tests/*.test.cjs` | 114 通过，11 失败：全部因本机缺 `lowdb` / `app-builder-lib`（未安装 host 依赖），在 `f00021d3` 上同样失败 |
| `docs/adr/scripts/validate-adr.py`、`check_current_system_docs.py` | 通过 |
| `tools/architecture/check_oc_app_architecture.py` | 失败 2 条，均为既有问题（`http_api/changes.py`、`bootstrap/graph_admin.py`），与本次无关 |

**没有运行**（必须由部署测试机完成）：

- Electron 旅程 `frontend/client/host/ui-tests/*.spec.cjs`、`test:packaged`、`test:lifecycle`、`test:local-update`。
  其中 `onboarding.spec.cjs` 为本次改写，**一次都没有执行过**，请先把它当作未验证代码审阅：
  新增用例“connect my OC”“a refused approval”和改写的 owner 用例依赖 `runtime-fixture.cjs` 的新行为
  （第一次 `owner-continue` 仍返回待认领，第二次才就绪）。
- `host` 依赖安装后的完整单元测试。
- 任何真实 WorkOS、真实 Chrome、真实 Windows/Linux 机器上的旅程。
- 安装包构建与签名。

## 5. 部署测试机验收清单

顺序按 authority 从外向内（设计 §17）。每一步失败即停。

### A. Official Home（北京官网机，候选环境优先）

1. 部署 `official/identity` 与 `official/site`。确认启动日志无配置错误。
2. `curl /api/health` 应含 `identity_upstream.state`；等一个探测周期后应为 `reachable`，并记录 `latency_ms`。
   如为 `unreachable`：这是本次故障的同一条链路，先解决网络，再继续。
3. 真实 Chrome 完整登录一次。在服务日志里按 `flow_id` 找到同一次登录的 `begin` 与 `redirect_complete`。
   在 WorkOS Events 里核对同一时间的 `authentication.oauth_succeeded` 与 `session.created`。
4. 失败注入：临时把 `WORKOS_AUTHENTICATION_ENDPOINT` 指向不可达地址，登录应以 `sign_in_failed` 结束，日志阶段为
   `code_exchange_network`、`upstream_status_class` 为 `network` 或 `timeout`，且总耗时不超过约 25 秒。恢复配置。
5. 取消登录（在 Google 页面取消）→ `auth_error=cancelled`，阶段 `provider_authorization`。
6. 检查日志里没有 authorization code、state、邮箱、Cookie、API key（可用 grep 抽查）。
7. 账户页：`/account?intent=connect` 未登录时提示登录且登录后仍停在选择页；已登录时只列出装在服务器上的 OC。

### B. Linux 私有云中心（干净服务器）

1. 官方安装命令。终端应显示认领链接、安全码，以及“认领后这里会自动继续”。
2. 在另一台电脑的浏览器打开链接：页面显示名称、位置、访问地址、版本、安全码、有效期；安全码与终端一致。
3. 点“认领这个 OC”。**不在服务器上输入任何东西**，终端应在数秒内自行显示完成与访问地址。
4. 中断与恢复：重装一台，在等待认领时 Ctrl+C（退出码 130），随后 `contextoctopus finish-setup` 能继续同一个认领。
5. 过期：等认领链接过期，终端应播报一次新链接，旧链接在账户页显示已失效。
6. 第二个账号尝试认领已认领的实例 → 失败关闭。

### C. Windows 11 Client（干净机器，真实 NSIS 安装包）

1. 首屏只有“本地启动 / 连接我的 OC”，没有登录页；此时浏览器没有被打开。
2. **连接我的 OC → 从我的账户选择**：浏览器打开选择页；选中 B 中的中心；浏览器询问是否打开 OC；Client 直接开始连接
   （不再要求点“连接”）；浏览器显示“允许这台电脑连接”，内容为目标地址、设备名、邮箱、范围；点允许后自动回到
   Client 并进入“连接第一个 Agent”。
3. 完全退出 Home 登录后重复第 2 步：应先经过 Google/邮箱登录，其余相同，且只登录一次。
4. 在批准页点“不允许”：Client 应在一两秒内显示“你在浏览器里选择了不允许”，按钮变为“再试一次”。
5. 用**不是该 OC Owner 的账号**登录后连接：浏览器显示“这个 OC 不属于当前登录的账号”说明页；Client 仍在等待，
   可取消。（一个 OC 只属于认领它的人，这是产品定义的行为。）
6. 从未在 Client 发起选择时，直接在浏览器点账户页的“在 OC 应用中打开”：Client 只显示目标并等待用户点“连接”。
7. **输入一个 OC 地址**：填一个不是 OC 的 HTTPS 地址 → 提示“这个地址上没有找到 OC”，且没有留下连接。
8. **本地启动**（另一台干净机器或断开后）：创建完成后浏览器自动打开认领页，无“是否打开外部页面”询问；
   Client 显示安全码且与页面一致；认领后 Client 无需点击即自动打开设备批准页；允许后进入 Agent 步骤。
   全程没有“我已确认”“我已登录”。
9. 认领等待时点“取消”：OC 继续运行、未认领；之后可点“在浏览器中认领”重新开始。
10. 重启 Client：直接进入工作区，不打开浏览器。断开 Official Home（hosts 屏蔽）后重启：仍可进入并正常工作。
11. 在实例的“账号与安全”里撤销这台设备 → Client 回到连接页，重新批准后恢复。
12. Windows 凭据管理器 / safeStorage 中存在该设备凭据；`localStorage` 里没有 `oc.client.first-run.signed-in`。
13. 从 0.4.18 升级：升级后直接进入工作区，连接、凭据、数据都在；不重新认领。
14. 导出诊断日志，确认 `device-auth` 事件只有 `stage / result / code`，没有地址、code、token、账号。

### D. Agent（设计 §4.6、§15）

1. Claude Code 与一个不支持自动回调的 Agent（或 SSH 场景）各接入一次：浏览器审批 → 页面显示一次性验证码 →
   粘贴回同一段对话 → 已连接。
2. 验证码重放、过期各一次 → 失败。
3. 撤销该 Agent 不影响 Client 设备会话；撤销 Client 设备不影响 Agent。

### D2. Agent 接入的三处改动（ADR 0163，在第一次黑盒验收之后追加）

1. `curl <OC>/api/setup`：前几个键依次是 `connect`、`direct_mcp`；`software.state` 为 `not_offered`，
   `platforms` 为空数组，`connect/direct_mcp/software/platforms/agents` 里除 `software.version` 外没有 null。
2. 不装 OC 客户端，在一台只有 Claude Code 的机器上执行 `claude mcp add --transport http oc <OC>/mcp`，
   `/mcp` 授权。浏览器点允许后，**不做任何别的事**，在另一台电脑的客户端「Agent 与连接」里应立刻看到一张
   “已连接”卡片（名称为 Claude Code，标注尚未登记，没有“叫一声”）。
3. 让该 Agent 调用一次 `work/claim/register-agent`：同一张卡片变为已登记（显示种类与唤醒方式，出现“叫一声”），
   列表里不出现第二条。
4. 在「成员与凭证」撤销这个连接：卡片消失。
5. 客户端「连接 Agent」一步：默认选中 Claude Code 并直接显示那一行命令；切到 Codex 显示两行；
   “其他 Agent”才显示一句话。
6. 网页 `<OC>/setup`：命令在最上方；没有“不可用”“尚未发布”字样。

### E. 发布

仅在 A–D 全部通过后：部署 Carter 中心 → 官网 Windows 版本与更新元数据。发布前备份 Home state 与实例，记录
source SHA、产物摘要、版本和恢复点。Mac 继续冻结。

## 6. 已知问题与限制

1. Electron 旅程未运行（见 §4）。这是本次交接里最大的未验证面。
2. 只有 Owner 能登录自己的 OC。这是产品定义（2026-11-20 裁决：OC 是个人专属工具账号），不是缺陷；分享与企业版将来另行设计。
3. 同机创建仍是“认领”“允许这台电脑”两次点击、两个自动打开的浏览器页。
4. 回环端口被安全软件阻断时没有手工兜底：表现为等待后超时，文案提示重试。
5. 旧 Client 连接新实例时，“不允许”不会立即结束等待（旧 Client 不认识错误回送）。
6. `official/site/tests/update-metadata.test.mjs` 与 `check_oc_app_architecture.py` 的既有失败未在本次处理。
