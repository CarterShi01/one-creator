# 阶段 1A 后续：个人执行台入口、部署与用户验收

日期：2026-09-05。状态：已部署，等待用户 review；没有推送或合并远端 master。

## 本步解决什么

把“进入我自己的 Agent 工作现场”和“管理员检查后台机器”分开。后台配置凭据看不到机器、返回 401 或服务不可用，不应该阻止用户进入其自己的 Omnigent。

连接页保留安装 → 连接 → 个人执行台三个阶段。个人执行台通过已有 OC → Omnigent OIDC 建立浏览器登录；不使用后台 Provider token，也不新建 OC token 代理。后台诊断折叠且按需读取，不再冒充个人列表。frontend-design 技能用于延续原有布局并区分两类入口；没有重做全站视觉。

代码证据：

- `hands/providers/omnigent/provider.py` 的 configured provider 是部署身份，不是浏览器用户。
- `cockpit/panel/src/oidc-provider.ts` 是已有 OC issuer；现网 Omnigent 已配置 OIDC，无需再做账号迁移。
- 上游 `server/routes/auth.py` 的登录入口会发起 OIDC。上游当前以配置的 email claim 查找账号；不能宣称已切成 immutable sub 映射。
- 上游 `web/src/shell/NewChatDialog.tsx` 才是机器/Agent 选择入口，没有独立 `/hosts` 页面。
- `provider-handoff.ts` / `provider-boundary.ts` 将返回提示按 OC principal + Provider origin 区分，pending 5 分钟、ready 30 分钟；外部返回地址、裸 completion 参数和旧全局缓存不能生成有效 scoped hint。

这些缓存只是导航提示，不是认证证据。Provider Cookie/ACL 仍由 Omnigent 管理；跨标签页更换原生 Provider 账号、统一撤销与 Cookie 生命周期需要后续专项验证。连接页每次“进入我的执行台”都会清理提示并重新走 SSO。iframe load 也不代表 Agent 可用。

## 改动目录与影响范围

| 范围 | 作用 | 本步情况 |
| --- | --- | --- |
| `cockpit/web-next/src/surfaces/system/` | 连接页三步引导、独立个人入口、折叠诊断 | 本步修改 |
| `cockpit/web-next/src/surfaces/workbench/` | 执行台不再受后台 inventory 失败阻挡；返回连接页 | 本步修改 |
| `cockpit/web-next/src/platform/` | SSO 返回地址与按用户/origin 区分的导航缓存 | 本步修改 |
| `cockpit/web-next/src/query/`、`cockpit/contract/` | 单独读取连接配置，不先查询 Provider | 本步修改 |
| `cockpit/frontend-core/` | 注册连接页来源，保留返回路径 | 本步修改 |
| `cockpit/panel/` | `/api/runtime/connection-setup`；后台接口缺部署时明确失败 | 本步修改并部署 |
| `distribution/cli/`、`distribution/client/`、`distribution/.gen/releases/client.*` | Pi-only 安装及安全 connect 编排 | 上一步修改，本次补部署 |
| `hands/control/application/`、`oc_app/http_api/` | 后台 Agent readiness 读取接口 | 上一步修改，本次补部署 |
| 各模块 tests、`cockpit/web-next/ui-contract/`、`tools/verification/`、`docs/` | 回归、审计和证据 | 不改变运行权限 |

保留现网已发布的 `85353baa` 自适应详情改动，未用旧前端覆盖它。原始工作目录里的其他未提交 Team 改动不在发布范围。本步不改 Prefect、Task、Team、Memory、Git 协作逻辑、Omnigent 上游、隧道或 Host 登录。

## 已部署与回退物

- worktree：`/home/claude-user/workspace/one-creator-workflow-integration`。
- 分支：`codex/cockpit-two-workflow-integration`；发布源码 `960998b9`（包含已上线基线及本步）。
- URL：<https://oc-next.enjoyapier.cloud/?v=onboarding>。
- 北京静态版本：`/var/www/oc-cockpit-next/releases/workflow-review-960998b9`，current 已原子切换。
- 之前的静态指针：`releases/adaptive-detail-85353baa`，旧目录保留。
- 北京构建目录：`/home/deploy/oc-workflow-review.37PPht/cockpit`，从上述提交 archive 构建，不读取原目录的未提交工作。
- Panel 新镜像：`oc-cockpit-panel:workflow-review-960998b9`；旧镜像备份：`oc-cockpit-panel:before-workflow-960998b9`。生产 compose 仅重建 panel，未重启 gateway / tailscale / Omnigent Host。
- Panel 源文件备份：`/home/deploy/oc-workflow-review.37PPht/panel-before.tar`。发布目录只同步本次变更的 server、新 helper、contract、测试；之前已用 checksum 确认其余 Panel/contract/shared 一致。
- 核心部署目录原基线 `fdc49e0d` 且干净；仅同步 6 个运行文件并重启 `oc-app`。备份：`/home/claude-user/.local/share/oc-onboarding-backup.13WeME/core-runtime.tar`。未动数据库、凭据、安装收据或 Agent session。

回退由操作者执行：核对当前版本仍是本步后，原子将 Next current 指回旧 release；将 Panel 旧备份镜像重新标为 `oc-cockpit-panel:latest`，用现有 compose `up -d --no-deps --no-build panel`；核心仅还原上述 archive 的 6 个文件并重启 oc-app。Panel 同时恢复原 server、移除本次新加的 helper/contract/test，避免下次重建回到新版本。不要回退整个仓库或覆盖后续他人的发布。回退后重复健康、匿名权限、静态 hash 核验。

## 已完成验证

- Next build、lint、架构边界、CSS token 校验通过；Panel build 与 8 项测试通过。
- 后台 onboarding 7 项测试、Distribution connect 10 项测试通过。
- 浏览器回归选中 18 项：首跑 17 项通过，跨页面 M6 旧测试 30 秒超时；单独给予 60 秒上限复跑，16.6 秒通过。未修改断言掩盖失败。
- 包括桌面/手机连接页、执行台、运行中心 axe 检查；原有 Task → Session → 返回链保持回归。
- Playwright CLI 模拟链：连接页 → SSO start → completion → 无 Task 执行台 → 返回连接页；后台 503 后入口仍启用；390px 无横向溢出。截图在忽略目录 `output/playwright/stage1b/`。这不是生产账号登录证据。
- 生产：Next 公网页面与目标 index SHA256 一致；Panel 与 oc-app healthy；匿名新配置接口、后台诊断接口、SSO start 均 401；OIDC discovery 200。没有代用户登录。
- 发布后下载实检发现缺口：`https://oc-next.enjoyapier.cloud/oc` 和 `/bundle/client/manifest` 都返回 **SPA HTML**（200，hash 与 index 相同），不是安装脚本/manifest。已部署的 Client 文件不能因此算公网交付成功；不能仅用 HTTP 200 判断下载可用。本轮不执行页面中的新机器安装命令。

## 请你作为用户体验一遍

1. 打开上述 URL，使用你自己的 OC 账号登录，必要时强制刷新。看到“安装 → 连接 → 我的执行台”；无需创建 Project 或 Task。
2. 本轮先不在已有北京 Host 上重装或重启。直接点第三步“进入我的执行台”。应经过登录跳转回到 Cockpit 内的 Omnigent，并保留“返回机器连接”。若卡住，记下卡在哪一页、页面提示和地址（不要发送 token）。
3. 在 Omnigent 中打开“新会话 / New Chat”，查看机器和 Agent 选择；不要寻找不存在的独立机器管理页。核对是否看到你自己的机器，而不是依据下方后台诊断判断。
4. 如果已有在线可用机器，选择它、已登录的 Agent 和一个测试目录，发送“只回复当前工作目录，不修改文件”。可继续已有对话；不要要求接管任意裸 CLI。若没有机器，停在这里反馈，不重装、不换管理员账号绕过。
5. 点击“返回机器连接”，再展开“管理员排障 · 后台机器诊断”。即使这里为空或报错，第三步个人入口也应能点击。
6. 手机重复打开与返回。反馈：入口是否清楚、跳转是否顺畅、看到哪些机器/Agent、是否成功进行一次无 Task 对话。

## 不能签收为完成的部分

- 之前北京 Host 管理查询为 401；本步没有更新其登录，也没有证明它今天能完成对话。
- Next 公网安装路由缺失：`/oc`、`/bundle/...` 落到 SPA fallback，安装包公网交付未通过。下一步要联合 Distribution 的公开下载、设备授权、回跳验证设计，而不是单独改一条域名就宣布完成。
- 现网 Omnigent 公网入口仍屏蔽 `/oauth/device/authorize`。因此不能要求新机器直接复制当前公网 connect 命令就一定成功；首次接入的安全授权/隧道体验是下一小步的设计议题。不要为了体验擅自开放该端点。
- 从任意终端裸跑 Pi/Codex 后的发现、双端聊天、批准、文件操作、恢复未完成验收。
- Prefect 消费 Task、Team/Memory/Git 上下文协作、今日决策回路尚未实施。

本次只请 review 个人入口增量。收到问题就继续修这一小步；通过后按用户约定提交远端 master，再讲下一小步设计并等待“开始”。
