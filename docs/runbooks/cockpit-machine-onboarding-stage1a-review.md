# 阶段 1A：机器安装与可见性增量验收

日期：2026-09-05。分支：`codex/cockpit-two-workflow-integration`。
机器可读回执：[本轮证据](../evidence/cockpit-machine-onboarding-stage1a-2026-09-05.json)。

## 本次结论

后续更新：本文保留首次交付时的状态；2026-09-05 用户追加部署要求后，1A 代码连同个人入口后续小步已经部署。当前状态、影响范围和验收路线以 [后续小步回执](cockpit-personal-workbench-stage1a-followup-review.md) 为准。实机完整闭环仍未签收。

**安装与检查页面的代码增量已完成，实机闭环尚未通过。** 没有部署到线上，没有重装北京 Host、刷新北京登录、改隧道、创建 Session 或 Task。1B 的 CLI 会话接入没有开始。

已补上的体验：

1. 「系统 → 连接」以安装 OC Client、连接 Host、检查 Agent 三步为主入口。旧访问钥匙管理折叠到高级区域，不再称为机器在线台账。
2. 仅有 Pi、没有 CC/Codex 的机器也能完成 Client 安装；不会伪造 Pi MCP adapter。重复 bootstrap 保留已选择的 Host desired state。
3. `oc omnigent connect --server URL` 组合官方安装/登录/启动/状态命令。已有 CLI 不覆盖、不补写 OC 所有权；已有在线 Host 不调用会中断进程的 `host enable`。其他运行中连接、未知状态会报错停下。
4. Agent 的缺程序、需认证、低版本、未知与真正可用分开显示；离线时历史通过结果不变成当前可用。接口读取失败不能显示为空列表或保留绿色机器。
5. 无 Task、Project、Runner 前提；可选 Machine 关联仅用于后续自动化，并继续使用已有权限与声明校验。

界面沿用现有字体、颜色和布局组件。frontend-design 技能用于把真实接入顺序做成主结构、分离钥匙与运行状态；未重做全站视觉。

## 两个不能跳过的验收缺口

### 1. OC 后台身份不等于浏览器用户身份

代码证据：`hands/providers/omnigent/provider.py` 的 `configured_hands_provider()` / `_token_from_environment()` 使用部署配置的 Provider credential。当前新接口明确返回 `inventory_scope=oc_configured_provider`，页面始终提示这个范围，提供直接打开 Omnigent 核对的入口。

只有 HostLink 的 OC 记录按 `owner_ref` 查询；没有把它冒充为 Provider inventory 的用户隔离。用户用自己的账号连上 Host，不保证固定服务账号能看到它。这个问题不应该通过让所有人共用管理员登录来解决。

下一小步应先确认：手动链使用用户自己的 Provider 身份；自动链保留独立执行身份并显式获得资源授权。需要核对已有 OIDC/Workbench 能力和最小改动方案后，再由用户批准实施。不在本次偷渡 token 转发、跨账号代理或新的凭据保管。

### 2. 北京今天的只读核验没有通过认证

SSH 目标：`beijing-idea-factory`，系统用户 `deploy`。

- 用户级 `omnigent-host.service` 为 active。
- 官方 CLI `host status --json`：进程 online，但 Host 状态读取 HTTP **401**。
- `http://127.0.0.1:16767/` 返回 HTTP 200；不是简单的地址不可达。
- CLI 报告 `0.12.0.dev0`，构建日期 2026-08-30。
- 非交互 SSH 的 PATH 没找到 Node/Pi/Omnigent；显式 `.local/bin/omnigent` 可执行。此项不能推断服务自身 PATH 缺程序。

没有输出/复制任何 Provider token、登录文件、服务 Environment 或会话正文。401 仅说明**本次 CLI 管理查询**认证未通过，不足以断言后台运行中的 Session 已经失败，也不能用 8 月 30 日 Pi 实验成功代替今天的验收。

## 本地验证

- Distribution 实际 HTTP bootstrap 测试：临时 OC App、隔离 HOME、下载包/安装/凭据索引/MCP 流程；另用仅有 Pi 的隔离 PATH 验证无 Task 安装成功及重复安装保持 Host desired state。
- Host 连接编排 10 项单元测试：已有安装、缺失安装、非交互、显式 Machine、非法输入、登录失败、在线复用、不同/未知 Host 保护、关联失败重试、可执行文件不在 PATH。
- Onboarding 7 项测试：真假可用、离线与未知、Machine 可选、数据源故障/空列表区分、权限、真实 HTTP 路由及拒绝 Client/bootstrap credential。
- 既有 Host lifecycle、Runtime Center、Host-link HTTP 检查通过。
- Panel 构建与 8 项测试通过；Next 构建、lint、架构边界、CSS tokens 检查通过。
- 既有连接/手机导航 smoke 与桌面/390px axe 用例保持回归；浏览器专项另通过 playwright CLI 操作 mock 接口检查混合可用性状态。Mock 页面不是北京实机证据。
- 全仓 hygiene 仍因基线已有的 `.gen/oc-app-goal-declarations.v1.json` 被标为 retired 而失败；本轮未删除它。

可复现的命令（在新 worktree 根目录）：

```bash
PYTHONPATH=. /home/claude-user/workspace/one-creator/.venv/bin/python -m oc_app.tests.check_runtime_onboarding
PYTHONPATH=. /home/claude-user/workspace/one-creator/.venv/bin/python distribution/tests/selftest_omnigent_connect.py
PYTHONPATH=. /home/claude-user/workspace/one-creator/.venv/bin/python distribution/tests/selftest_single_facade_bootstrap.py
npm --prefix cockpit/panel test
npm --prefix cockpit/web-next run build
npm --prefix cockpit/web-next run lint
```

## 请怎样 Review

1. 先看「系统 → 连接」入口是否讲清“安装、连接、可用”三件事；是否接受将旧钥匙管理放到高级区。
2. 看已有 Host 的保护：重复操作不重启现场；不同地址/认证未知不会被自动覆盖。
3. 确认**暂不签收实机闭环**，先处理身份对齐与北京认证，再验收“新机器连接后可见”，最后进入 CLI 双端会话。

本地浏览器截图放在 `output/playwright/stage1a/`，样例中明确标注了模拟数据；运行期文件不作为发布包提交。

## 发布与支持范围

发布需同一版本的 OC App HTTP 路由、Panel、Next、Distribution launcher 和 client release；本次仅重建受影响的 client release，未更新 CC/Codex/Hermes adapter 包。未执行线上发布。

当前引导需要 Linux/macOS、Node.js 22+，首次安装 Omnigent 需要 uv；本阶段当时的 Windows 范围仅为 WSL，且未做 Windows/macOS 实机验收。2026-10-15 已补充 Windows Claude VS Code 的一句话 MCP 接入：自动使用已有 WSL 并写入 Windows 用户级 Claude MCP 配置。Windows 与 Linux 共用 Client 与能力模型，首次接入不把 Session 作为完成门。不自动安装 Agent 本体或模型凭据。
