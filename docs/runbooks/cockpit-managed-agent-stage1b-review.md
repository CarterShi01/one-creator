# 阶段 1B：显式启动受管 Agent 现场

日期：2026-09-05。分支：`codex/cockpit-two-workflow-integration`。

## 用户合同

普通用户只需要理解 OC：

```text
oc connect
oc agent pi
oc agent codex
oc agent claude
oc agent <name> --resume
```

`oc agent <name>` 是稳定的多 Agent 入口。底层调用锁定版本 Omnigent 的原生终端启动器，但产品页、
连接输出和 OC 主帮助不暴露该实现名。Pi、Codex、Claude 使用同一个 allow-list 和参数透传路径；
`claude-code` 仅作为兼容输入归一到 `claude`。

本步明确不扫描裸进程，也不把历史导入冒充实时 Session。直接运行 `pi` / `codex` / `claude`
仍然可用，但只有通过 `oc agent` 创建的现场从出生起具备同一个 Provider Session 身份，才能可靠地
在终端与 Cockpit 之间往返。

## 安全与边界

- `oc connect` 保存受保护的运行地址；`oc agent` 每次显式把该地址交给底层，不依赖可能漂移的默认值。
- Agent 名只能来自本地显式 allow-list，远端 inventory 字符串不能变成可执行子命令。
- Agent 参数可以透传，但 `--server` 被拒绝，避免绕开 OC 后意外创建另一个本地或外部 Session。
- 不读取、复制或展示底层 token；登录仍使用同一个 OC 账号。
- 原 `oc omnigent ...` 暂时保留为兼容/运维接口，不在普通用户页面和主帮助中展示。

## 代码影响范围

| 目录 | 影响 |
| --- | --- |
| `distribution/cli/oc` | 新增公开的 `connect`、`agent` 入口，旧运行组件命令降为内部兼容入口 |
| `distribution/client/omnigent_host.py` | Agent allow-list、固定运行地址、原生 TUI 启动与参数边界 |
| `distribution/.gen/releases/` | 重新生成包含新 Client adapter 的确定性发布包 |
| `cockpit/contract/`、`cockpit/panel/` | 公布无凭据的 Pi/Codex/Claude 启动命令合同；连接命令改为 `oc connect` |
| `cockpit/web-next/` | 接入流程改为安装、连接、终端启动、执行台继续四步；桌面/手机命令卡 |
| `distribution/tests/`、`cockpit/*/tests`、`cockpit/web-next/ui-contract/` | allow-list、地址覆盖拒绝、命令合同、路由、响应式和 a11y 回归 |

本步不修改 Task、Prefect、Team、Memory、ProjectWorkspace、Runner 或 Git 项目内容。

## 已完成的本地验证

- Distribution Bash 语法与公开帮助通过；连接、通用 Agent 映射、别名、未知 Agent、`--server`
  覆盖拒绝及未连接负例共 13 项通过。
- Panel build 与 8 项测试通过。
- Next lint、架构边界、CSS token 与生产 build 通过。
- 连接页专项 smoke 1 项、桌面/390px axe 2 项通过。
- Playwright CLI 使用 Firefox 实际渲染桌面和 390px 页面；三张命令卡在手机纵向排列，无横向溢出。

## 部署与机上验证

- OC 启动器已从 OC App 实时安装入口发布；北京和新加坡二号机安装文件的 SHA-256 均为
  `7e3b23cd65e08faae7cffcb8bf9dc635fe784488c25928cc944da8d4b92f48a0`。
- 两台机器的 OC Client release 均为
  `sha256:a614a2e0f2d3f67cfa8b51cb2f5c4c6d5ba26df668909d9d3403aa354ad71c89`；原 Host
  服务 PID 未改变，历史 Session 未重启。
- Cockpit Next 当前不可变发布为 `stage1b-oc-54fbe317`；Panel 使用
  `sha256:99b94fcb7d1fc642ce6fe150e616f10c092ad8292bc4f8b594e58d854869c472`，健康检查通过。
  旧 Next 发布和 `oc-cockpit-panel:before-stage1b-0723145a` 均保留用于回滚。
- 新加坡二号机从 `~/algorithm_practice` 通过 `oc agent pi` 创建 Session
  `48a1a1cfc7cf48abb5f8f056d721ec6b`，已返回 `SG-OC-SESSION-OK`，状态回到 idle。
- 北京机没有 `algorithm_practice` checkout，因此没有伪造项目绑定；从 `~` 通过同一入口创建 Session
  `df60c226fc23469bb4b467e7361719ea`，首次工具预热完成后已返回 `BJ-OC-SESSION-OK`，状态回到 idle。

## 用户 review

1. 强制刷新 Cockpit Next，进入「系统 → 连接 → 开发机接入」。原「已连接」历史列表应仍在相邻子页。
2. 第 3 步应显示 Pi、Codex、Claude 三张卡片，公开命令只能是 `oc agent ...`；点击复制并检查提示。
3. 点击「进入我的执行台」，找到尾号 `721ec6b`（新加坡）和 `1719ea`（北京）的两个 Session。
4. 分别在网页发送 `WEB-SG-ROUNDTRIP` 与 `WEB-BJ-ROUNDTRIP`；回到终端时应进入各自原 Session，不能串机。
5. 检查执行台外层只展示 OC 语言，返回开发机接入后仍处于原来的连接子页。

固定上游原生 TUI 当前没有受支持的品牌参数，其内部状态栏和扩展调试名仍可能显示上游引擎名；
OC 不要求用户输入或理解任何对应命令。本步没有篡改未受 OC 所有权管理的上游安装。若验收标准是终端内部
也零出现上游名，需要作为独立的运行时白标合同推进，并随上游锁定版本重新部署。

用户 review 通过前不推送远端 `master`，也不开始 Task 自动化层。
