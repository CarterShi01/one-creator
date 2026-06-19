# Partner 上机 Runbook —— 同一台机器加第二个共享脑的协作者

在**同一台 Ubuntu(腾讯云)**上为 partner 建隔离 OS 用户,让其 CC 具备与 founder 等同的能力
(同一个脑 + 同一批看板/记忆/团队 + Windows 桥),`ssh tx` 免密进。**首次实施:2026-06-13,用户 `tseme`。**

> 📖 **本份 = 首次开机/provisioning(创始人 root 侧)**;partner 装好之后**怎么日常用 OC + CC**,
> 见配套的 [`partner-oc-cc-operating-manual.md`](partner-oc-cc-operating-manual.md)(给 tseme 的零基础操作手册)。

> 🔴 **凭证策略变更(2026-06-18,硬性)**:**partner 必须用自己的 Anthropic 账号**;**绝不再拷 founder 的
> `.credentials.json`**。跨**用户**共享订阅凭证 = Anthropic 明确的封号触发(见记忆 `oauth-haiku-shim-caused-account-ban`)。
> 下面 **Part 1 步骤 4 / Part 2 的"拷 token + 并账号字段"段已作废**,改为 partner 自登(已就地标注)。
> **首次 tseme 当时用的是拷贝法 → 需立即收口**:`sudo rm -f /home/tseme/.claude/.credentials.json`,然后让 tseme 以自己账号 `claude` 登录。

## 目标(为什么做这件事)
让 partner 在**同一台机器**上拥有一个**和我能力完全等同**的 CC——同一个脑、同一批看板/记忆/团队、
连得通 Windows VPS;**凡是我在 `claude-user` 下具备的能力,他都有**。同时他是**隔离用户**、与我**协作同一批工作**。
本质 = 把 one-creator 的"能力 as-code"在**第二个 principal** 下再实例化一份,而不是给他一个我脑里的座位。
这是一人公司 → 双人协作的第一步:**能力复利共享、执行身份隔离**。

## 设计裁决(为什么这么做)
拆"一样的大脑"成 4 层,逐层选共享/隔离:
- **能力底座** = one-creator repo(as-code);partner 不必 clone,直接连服务端点即可获得能力。
- **身份+会话** = 各自 OS 用户 + 各自 CC 本地会话上下文(隔离)。
- **看板+服务+Windows 桥** = 共享(= 协作同一批工作)。
- **凭证** = **partner 自有 Anthropic 账号**(2026-06-18 起;过渡期拷 founder creds 的做法**已退役**——跨用户共享订阅 = 封号线)。

关键机制(核实过):
- **brain-mcp 是"共享一个脑"的能力面**,persona 按实例(端口)绑:`:8930` hand(失明)/`:8932` orchestrator(胖座舱)。两实例挂同一 `hermes-home`,看板/记忆**实例级共享**;persona 只门控工具(persona.py)。
- **共用 :8932 vs 单独 :8933**:共用**不会坏**(server 设计为 N 并发会话,board 逐调用从 roots 现算,SQLite 串行化,claim 幂等)。代价是运营层:看板上都显示 `claude-code` 分不清谁、无法单独收回 partner 权限、偶尔抢卡。**首次选共用 :8932**;要可审计/可单独关停时再切 :8933(~50MB)。
- **不给 docker 组**:docker = root 等价,会让 partner 能读 founder 的 creds/记忆、动其容器,抹掉隔离。**首次决定:不给。** 他要改 OC 代码 → 自己 clone repo + 走 git 交接,不碰 founder 工作树。

## 本机当前值(替换成你的)
| 项 | 值 |
|---|---|
| brain-mcp 座舱面 | `http://100.80.85.62:8932/mcp`(tailnet IP) |
| a-browser / a-win / a-cu | `http://172.17.0.1:{8931,8951,8971}/mcp`(docker 网关,各带 `Host: host.docker.internal:<port>` 头) |
| SSH 公网入口 | `43.156.82.236`(`PasswordAuthentication yes`,无 AllowUsers 限制) |
| founder 账号源 | `/home/claude-user/.claude/.credentials.json` + `/home/claude-user/.claude.json` |
| 飞书通知群 | 「MongoAI讨论群」`oc_e40b25ffbbf3095c54c91dd5af20c4c7`(`LARK_NOTIFY_CHAT_ID`) |

## Part 1 —— root 端(在 founder 账号下 + sudo,**不切用户**)
```bash
# 1) 建隔离用户(不给 sudo、不给 docker 组)
sudo useradd -m -s /bin/bash <partner>

# 2) 系统级装 node 20(两用户共用;CC 需 ≥18,装 20 兼容 happy)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs        # 会卸 Debian 拆包的 node-*,正常;nodejs 自带 npm

# 3) 系统级装 Claude Code
sudo npm install -g @anthropic-ai/claude-code

# 4) 【已退役,勿用】过渡期拷 founder token —— 跨用户共享订阅 = 封号线,不要这么做。
#    正解:partner 切到自己用户后,用【自己的 Anthropic 账号】登录:
#      su - <partner>            # 切到 partner
#      claude                    # 首次启动走 OAuth,登录 partner 自己的订阅(不碰 founder creds)
#    → partner 的 CC 用自己订阅认证;脑/看板/团队仍经 brain-mcp 共享(那是服务端,与 CC 的 Anthropic 认证无关)。

# 5) SSH key 登录骨架(权限必须对,否则 sshd 拒绝 key)
sudo install -d -m 700 -o <partner> -g <partner> /home/<partner>/.ssh
sudo install -m 600 -o <partner> -g <partner> /dev/null /home/<partner>/.ssh/authorized_keys
# 等 partner 发来公钥后:
echo 'ssh-ed25519 AAAA...partner-pubkey...' | sudo tee -a /home/<partner>/.ssh/authorized_keys
sudo chown <partner>:<partner> /home/<partner>/.ssh/authorized_keys && sudo chmod 600 /home/<partner>/.ssh/authorized_keys
```
> sudo 问的是**当前用户(claude-user)自己的密码**,不是 root、不是 partner 的。

## Part 2 —— partner 端 CC 注册(`sudo su - <partner>` 切进去跑,无需 sudo)
```bash
node -v          # v20.20.2
claude mcp add --scope user --transport http brain-mcp http://100.80.85.62:8932/mcp
claude mcp add --scope user --transport http a-browser http://172.17.0.1:8931/mcp --header "Host: host.docker.internal:8931"
claude mcp add --scope user --transport http a-win     http://172.17.0.1:8951/mcp --header "Host: host.docker.internal:8951"
claude mcp add --scope user --transport http a-cu      http://172.17.0.1:8971/mcp --header "Host: host.docker.internal:8971"
claude mcp list  # 4 个全部 ✓ Connected

# OC work-mode 投影(config-as-code):装 /work 命令 + 角色 subagent + hooks(含 ADR 0021 学习回流纪律,OC-only gate)。
# 读共享仓库声明,写进 partner 自己的 ~/.claude(OC_CC_HOME 默认 = ~/.claude;repo 同机可读)。
bash /home/claude-user/workspace/one-creator/team/scripts/project.sh cc --apply
```
> 注册≠当前会话生效:重启 CC 才加载工具。a-browser 驱 Windows 浏览器需能访公网 `enjoyapier.cloud`。

## ⚠️ Claude 登录态 = 两半(首次踩坑,必做)
**只拷 `.credentials.json` 不够。** Claude 的"已登录"由两部分构成:
1. `~/.claude/.credentials.json` —— OAuth **token**(Part 1 第 4 步拷了);
2. `~/.claude.json` 顶层的**账号字段**:`oauthAccount` + `userID` + `hasCompletedOnboarding`。

> 🔴 **本段(拷 token + 并账号字段)已退役(2026-06-18)** —— 跨用户共享 founder 订阅 = 封号线,别再用。
> **正解:partner 用自己账号登录** —— `su - <partner>` 后跑 `claude`,走 OAuth 登录 **partner 自己的订阅**;
> token、`oauthAccount`/`userID`、onboarding 三样全由官方登录流程自然生成,**不拷任何 founder 文件**。
> partner 已注册的 MCP(`~/.claude.json` 的 mcpServers)不受影响,登录只补账号字段。
> **若 tseme 已被拷过:先 `sudo rm -f /home/tseme/.claude/.credentials.json`,再让他自登。**(自有账号后,token 过期由官方自动刷新,不再有"重拷"问题。)

## SSH `ssh tx` 免密(经典 pubkey,非 Tailscale SSH)
> 注:founder 自己的 `ssh tx` 免密其实是**本地 ControlMaster 复用**撑着(远端无 authorized_keys、底层回落密码);给 partner 配的是**真 pubkey**,更稳。

**partner 在自己 Mac 上跑(可作为 Codex prompt 整段交付):**
```bash
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub        # 把这一整行发给 founder 装到远端(Part 1 第 5 步)
```
`~/.ssh/config` 加:
```
Host tx
    HostName 43.156.82.236
    User <partner>
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
    ControlMaster auto
    ControlPath ~/.ssh/cm-%C
    ControlPersist 10m
```
→ founder 装好公钥后,partner `ssh tx` 直接进,免密。

## 飞书通知(让 partner 也收到)
卡派到 CC 侧的飞书提醒发到**群**(`LARK_NOTIFY_CHAT_ID` = 「MongoAI讨论群」),非点对点。
**让 partner 收到 = 把他加进那个飞书群**(服务端零改动)。群里所有人都收到同样的提醒。

## 验证(✅ 首次 tseme 实测通过)
- partner 下 `claude mcp list` → brain-mcp(:8932)+ a-browser/a-win/a-cu 全 ✓ Connected。
- `claude` 启动不再弹登录(账号字段并好后)。
- `ssh tx` 免密进。

## 踩坑与经验(首次 tseme,按重要性)
> 注:1/2/6 是**拷贝法**时代的坑;拷贝法已退役(partner 自登),它们已不适用,保留作历史。
1. ~~**登录态两半**:拷 `.credentials.json` 还要并账号字段~~ —— 自登后由官方流程自然生成,无此坑。
2. ~~**token 会过期需重拷**~~ —— 自有账号后官方自动刷新,无此坑。
3. **node 版本**:happy 要 node≥20;`apt install nodejs`(nodesource)会卸一大堆 Debian `node-*` 包,正常(nodejs 自带 npm)。
4. **桥工具要 Host 头**:a-browser/a-win/a-cu 注册必须带 `--header "Host: host.docker.internal:<port>"`,否则 socat 中转路由不到。
5. **sudo 密码 = claude-user 自己的**,不是 root、不是 partner 的(Ubuntu sudo 验的是调用者身份)。
6. ~~**持久化盲点**:可做 root cron 同步 founder creds 给 partner~~ —— **绝不要**(那是把跨用户共享自动化,封号线加重)。自登后无此需求。

## 两个挂起项(实施时盯)
1. **docker**:默认**不给**(给=co-root、隔离作废)。要"改 OC 本身"=他自己 clone repo + git 交接,或上 rootless Docker。
2. **凭证(2026-06-18 收口,不再是"挂起项")**:partner **必须用自有 Anthropic 账号**;拷 founder creds 已退役。
   **tseme 立即收口动作**:`sudo rm -f /home/tseme/.claude/.credentials.json` → tseme `claude` 自登自己订阅。
   **两条红线**:① 不跨用户共享订阅凭证(=本次封号线);② 任何订阅 token 都别喂 headless/cli-proxy 当 API 后端(见记忆 oauth-haiku-shim-caused-account-ban)。
