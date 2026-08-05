---
doc: runbook
title: "Partner 手册 —— 合伙人上机 + 日常操作(OC × CC)"
status: current
summary: "Partner 手册 —— 合伙人上机 + 日常操作(OC × CC)"
last_reconciled: "2026-07-03"
---

# Partner 手册 —— 合伙人上机 + 日常操作(OC × CC)

> **一份顶两份**:合并了原 `partner-onboarding-runbook`(首次开机/provisioning)+
> `partner-oc-cc-operating-manual`(日常操作)。**首次实施:2026-06-13,用户 `tseme`。**
>
> **读者**:① 创始人(做 Part A 开机);② partner `tseme` —— 创始人的**对等合伙人**,此前**完全没接触过 OC**,
> 要用 **Claude Code(CC)** 配合 OC 干活(做 Part B 接入、读 Part C 日常)。
>
> **partner 的身份(先记这一句)**:你和创始人**对等**——连 `:8932`,**全部功能都能用**。
>
> ⚠️ **ADR 0091(2026-08-05)之后这句话变简单了**:原文还要解释"别去连那个失明的
> thin 面 `:8930`,它只给远程/不可信的手"。**现在没有第二个面了** ——
> `:8930` 与 `:8932` 服务同一个面,`:8930` 只是留给存量注册的兼容别名。
> 认证是唯一的权限边界:通过即全能力;用户之间的隔离在**数据**侧(按归属行级过滤),
> 不在"你连哪个端口"。

> 🔴 **凭证红线(2026-06-18,硬性)**:**partner 必须用自己的 Anthropic 账号**;**绝不拷创始人的
> `.credentials.json`**。跨**用户**共享订阅凭证 = Anthropic 明确的封号触发(见记忆 `oauth-haiku-shim-caused-account-ban`)。
> **若 tseme 历史上被拷过 → 立即收口**:`sudo rm -f /home/tseme/.claude/.credentials.json`,再让 tseme 以自己账号 `claude` 自登。

---

# 目标 / 为什么这么做

让 partner 在**同一台机器**上拥有一个**和创始人能力完全等同**的 CC —— 同一个脑、同一批看板/记忆/团队、
连得通 Windows VPS。本质 = 把 one-creator 的"能力 as-code"在**第二个 principal** 下再实例化一份。
这是一人公司 → 双人协作的第一步:**能力复利共享、执行身份隔离**。

**设计裁决**——拆"一样的大脑"成 4 层,逐层选共享/隔离:
- **能力底座** = one-creator repo(as-code);partner 不必 clone,直接连服务端点即可获得能力。
- **身份+会话** = 各自 OS 用户 + 各自 CC 本地会话上下文(**隔离**)。
- **看板+服务+Windows 桥** = **共享**(= 协作同一批工作)。
- **凭证** = **partner 自有 Anthropic 账号**(跨用户共享订阅 = 封号线,过渡期拷贝法**已退役**)。

**关键机制(核实过)**:
- **brain-mcp = "共享一个脑"的能力面**。**ADR 0091 起只有一个面** —— 两个实例
  (`:8932` 主端点 / `:8930` 兼容别名)挂同一 `hermes-home`,工具清单相同。
  原来那套"persona 按端口绑、thin 手失明"已退役:能力由**认证**统一放行,
  数据由**归属行级过滤**逐请求隔离(`brain-mcp/intent/control/scope.py`)。
  所以 partner 不需要挑面 —— **连哪个都一样,建议 `:8932`**。
- **共用 :8932 vs 单独 :8933**:共用**不会坏**(server 设计为 N 并发会话、board 逐调用从 roots 现算、SQLite 串行化、claim 幂等)。
  代价是**运营层**:看板上都显示 `claude-code` 分不清谁、无法单独收回 partner 权限、偶尔抢卡。**首次选共用 :8932**;
  要可审计/可单独关停时再切独立 :8933(~50MB)。
- **不给 docker**:docker = root 等价,会让 partner 能读创始人的 creds/记忆、动其容器,抹掉隔离。**首次决定:不给。**
  partner 要改 OC 代码 → 自己 clone repo + 走 git 交接,不碰创始人工作树。

## 本机当前值(创始人确认 / 以实际为准)

| 项 | 值 | 备注 |
|---|---|---|
| 座舱面 `brain-mcp` | `http://100.80.85.62:8932/mcp` | `100.80.85.62` = 本机 `tailscale ip -4` 的 100.x;**变了就替换** |
| thin 面(partner 不用)| `http://100.80.85.62:8930/mcp` | 只给远程/不可信手 |
| Windows 远程手(可选)| `http://172.17.0.1:{8931,8951,8971}/mcp` | a-browser / a-win / a-cu,各带 `Host: host.docker.internal:<port>` 头 |
| 看板 webui | `http://127.0.0.1:8787` | 本机 loopback,登录口令问创始人 |
| notebook(知识库)| `http://127.0.0.1:3000`(公网 `notebook.enjoyapier.cloud`)| SilverBullet |
| SSH 公网入口 | `43.156.82.236` | `ssh tx` 经 pubkey 免密 |
| 飞书通知群 | 「MongoAI讨论群」`oc_e40b25ffbbf3095c54c91dd5af20c4c7`(`LARK_NOTIFY_CHAT_ID`)| 把 partner 拉进群才收得到派卡提醒 |

---

# Part A —— 首次开机(创始人 root 侧,**不切用户**)

在创始人账号下 + sudo 跑。一次性。

```bash
# 1) 建隔离用户(不给 sudo、不给 docker 组)
sudo useradd -m -s /bin/bash <partner>

# 2) 系统级装 node 20(两用户共用;CC 需 ≥18,装 20 兼容 happy)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt-get install -y nodejs        # 会卸 Debian 拆包的 node-*,正常;nodejs 自带 npm

# 3) 系统级装 Claude Code
sudo npm install -g @anthropic-ai/claude-code

# 4) SSH key 登录骨架(权限必须对,否则 sshd 拒绝 key)
sudo install -d -m 700 -o <partner> -g <partner> /home/<partner>/.ssh
sudo install -m 600 -o <partner> -g <partner> /dev/null /home/<partner>/.ssh/authorized_keys
# 等 partner 发来公钥后:
echo 'ssh-ed25519 AAAA...partner-pubkey...' | sudo tee -a /home/<partner>/.ssh/authorized_keys
sudo chown <partner>:<partner> /home/<partner>/.ssh/authorized_keys && sudo chmod 600 /home/<partner>/.ssh/authorized_keys
```
> sudo 问的是**当前用户(创始人)自己的密码**,不是 root、不是 partner 的(Ubuntu sudo 验调用者身份)。
> **不拷任何 creds**——partner 在 Part B 用自己账号登录。

## SSH `ssh tx` 免密(partner 在自己 Mac 上跑,经典 pubkey)

```bash
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub        # 把这一整行发给创始人装到远端(Part A 第 4 步)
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
→ 创始人装好公钥后,partner `ssh tx` 直接进,免密。

## 飞书(让 partner 收到派卡提醒)
卡派到 CC 侧的提醒发到**群**(`LARK_NOTIFY_CHAT_ID` =「MongoAI讨论群」),非点对点。
**让 partner 收到 = 把他加进那个飞书群**(服务端零改动)。群里所有人收到同样的提醒。

---

# Part B —— partner 端接入(`ssh tx` 进去、切到自己用户跑,无需 sudo)

partner 从自己的 `tseme` 用户里跑。**接入就一条命令** `oc-init.sh`(装五命令 + 角色 subagent + hooks +
**自动注册 brain-mcp 座舱 :8932**),跑完只剩登录。

### 第 1 步 —— 一条命令初始化(脑 + work-mode)
```bash
cd /home/claude-user/workspace/one-creator                      # 共享仓库(同机只读)
OC_TS_IP=100.80.85.62 bash team/bridge/cc/oc-init.sh            # 只接脑(最常见)
# 要顺带接 Windows 远程手就加 OC_WIN_HANDS=1:
# OC_TS_IP=100.80.85.62 OC_WIN_HANDS=1 bash team/bridge/cc/oc-init.sh
```
> 它内部 = `project.sh cc --apply`(装命令/角色/hook)+ **自动 `claude mcp add brain-mcp :8932`**
> (apply.sh 内置,不必再手敲)+ 可选 Windows 手。默认 `OC_BRAIN_PORT=8932`(座舱)正合你身份,不用设。
> 共享只读仓库会**自动跳过 git pull**(由创始人维护,不碰其工作树)。

### 第 2 步 —— 登录你自己的 Anthropic 账号(🔴 红线)
```bash
node -v        # 期望 v20.x
claude         # 首次启动走 OAuth,登录【你自己的】订阅
```
> 🔴 **绝不拷创始人的 `.credentials.json`。** 你的 CC 用**你自己**的账号认证;脑/看板/团队是经 `brain-mcp` 共享的
> **服务端**,与你 CC 用谁的订阅**无关**。自有账号后 token 过期由官方自动刷新,无"重拷"问题。

### 第 3 步 —— 验证
```bash
claude mcp list                  # brain-mcp(:8932)+(可选)a-* 全 ✓ Connected
cd ~/任意项目目录 && claude       # 重启后敲 /brain 出手册 + /work 能跑 = 通了
```
> ⚠️ 注册 ≠ 当前会话生效:**重启 CC** 才加载工具。a-browser 驱 Windows 浏览器需能访公网 `enjoyapier.cloud`。

## Part B 踩坑(首次 tseme 实测,按重要性)
1. **node 版本**:happy 要 node≥20;`apt install nodejs`(nodesource)会卸一堆 Debian `node-*` 包,正常(nodejs 自带 npm)。
2. **桥工具要 Host 头**:a-browser/a-win/a-cu 注册必须带 `--header "Host: host.docker.internal:<port>"`,否则 socat 中转路由不到。
3. **注册 ≠ 生效**:重启 CC 才加载新工具。
4. **sudo 密码 = 创始人自己的**(若你帮 partner 在 root 侧做事),不是 root、不是 partner 的。
5. ~~登录态两半 / token 重拷~~ —— 拷贝法已退役;自登后由官方流程自然生成,无此坑。

---

# Part C —— 日常操作(partner:零基础用 OC + CC)

## C.0 30 秒心智模型(OC 是什么)

OC = **一人公司的 AI 操作系统**。骨架:**一个脑 —— N 只可换的手 —— 一层薄缝。**
- **脑** = Hermes:嘴 + 记忆 + **看板的唯一写者**。决定活怎么编排、派给谁。
- **手** = 执行器。**你的 CC 就是一只手**。手被脑派活 → 干 → 把结果报回看板。
- **缝** = `brain-mcp`:把手伸进脑的薄门(你调的 `work_*`/`team_*`/`recall_*` 全是它)。

**两条铁律**:
1. **看板的控制结构只有脑能写。** 你**不直接改卡**;只发**信号**,由桥(bridge)替你做原生 complete/block。
2. **写/动作类经命令(带策展);只读类(`recall_*`)可以直接调。**

> 随时复习这套:敲 **`/brain`**(只读手册,见 C.3.5)。

## C.1 你是哪种手(为什么你是座舱、thin 与你无关)

| | **座舱 `:8932`(orchestrator)= 你** | thin `:8930`(失明)= 不是你 |
|---|---|---|
| 给谁 | 同机**全权手**:创始人 + 你 | **远程/不可信**手:Windows Codex、未毕业外包 |
| 能干啥 | 领卡执行 **+** 拆卡落卡(`/team`)**+** 看整板 **+** `cancel` **+** 回流 **+** 装备 | 只领"派给自己"的卡执行,**看不到整板、不能落卡** |

代码原话(`team/scripts/oc-cc.sh:11`):**"同机的你/partner 用 founder;worker 只给远程/不可信手。"**
→ **你 = 座舱 = 和创始人对等。** 下面命令你都能用,不打折。

## C.2 你的日常 = 五个命令

| 命令 | 轴 | 一句话 |
|---|---|---|
| `/work` | 执行 | 领"派给我"的卡 → 起收窄 subagent 干 → 回写看板 |
| `/team` | 规划·控制面 | 看团队 / 咨询派给谁 / 把目标拆成卡**落到看板** |
| `/learn` | 回流 | 把学到的高价值结论**回流进可移植的脑记忆** |
| `/equip` | 装备 | 给**当前这只手**按需配 skill/tool(不进看板) |
| `/brain` | 理解(只读)| 脑的总控手册:心智模型 / 它能干啥 / 怎么交互 |

### C.2.1 `/work` —— 领卡执行(最常用)
创始人/脑把活拆成卡、派到你名下后(你会在**飞书群**收到提醒):
```text
/work            # 领最多 3 张派给我的卡,逐张起对应角色 subagent 干完,回写
/work 1          # 只领 1 张
/work 3 monge-ai # 领 monge-ai 项目的卡(默认按当前目录自动判定)
```
内部:`work_next` 拉桥代持的卡(带 `run_id`)→ 逐卡 `work_context` 读上下文 → 按 `assignee` spawn `@<角色>` subagent 干**这一张卡** → 干完 `work_signal(done)`,桥替你做原生 complete。
机制细节(`run_id`/`board`)`/work` **替你处理掉**,你只敲 `/work`。

### C.2.2 `/team` —— 规划 + 拆卡 + 落卡(座舱专属,你能用)
```text
/team                          # 无参:把本项目团队按 division/tier 列成树,谁能干啥
/team 给老人版小程序加录音分享   # 一句话目标:Opus 套原生路由契约【dry-run 拆解】,不落卡
/team dev                      # 进 @dev 子 profile(它若是 orchestrator 可再 /team 递归)
```
三步(**落卡永远等你显式点头**):① `/team <目标>` 给拆解草案(只在对话里,不写看板)→ ② 你给意见改 → ③ 你说"就这么落"才 `team_commit` 落成真卡(脑单写者),之后走 dispatcher → 桥 → 你 `/work` 接。
> ⚠️ **落卡 = 对共享 board 的真写**,创始人也看得到。**绝不因为带了参数就自动落。**

### C.2.3 `/learn` —— 把学到的回流进脑
```text
/learn 老人版录音组件在低端机要降采样到16k否则崩    # 一句话结论
/learn <结论> dev                                  # 末尾可带归属角色(默认 general)
```
落进**当前项目的可移植记忆** + 排进每周回放。**任何 CC 会话都能用**(含 plain `claude`)。
边界:跨项目**全局**事实/创始人偏好**不走这条**(归全局记忆层);临时细节/代码已记录的**不用回流**。

### C.2.4 `/equip` —— 给当前手配 skill/tool(不进看板)
```text
/equip 处理传统蒙文竖排排版    # 推荐本 scope 内最小子集 → 你点头才装
/equip                       # 无参:列本项目通常该挂哪些
```
**推荐 → 你确认 → 装**(默认建议,**绝不静默装**);**宁少勿多**。和 `/team` 正交(它只动你本地这只手)。

### C.2.5 `/brain` —— 脑的总控手册(只读,随时查)
```text
/brain          # 总览 + 心智模型 + 章节清单
/brain flow     # 一张卡的生命周期(你的操作环)
/brain persona  # 我在哪个面 / 为什么有些东西看不到
/brain tools    # 我【现在】能调的意图工具
/brain memory   # 脑怎么记(联邦两层)
/brain adr      # 决策怎么记(ADR-as-code)
```
**只解释,永不做事。**

## C.3 什么时候停下来问人

**没有风险审批门**(旧的「7 道永久硬门」已于 2026-07-28 整体拆除)。能自己判断的就自己干,
撞到边界情况选保守方案、在结果里列一条 `Deviations:`,**继续干,不停下等人**。

只有一种情况停:**你真干不下去了** —— 缺信息 / 环境不对 / 依赖拿不到 / 要创始人选方向。
此时 `work_signal(blocked, reason=…)`(或对话里说清卡在哪),这是“我需要你给个东西”,不是“请批准我”。

**门的两分**:**就地门**(改文件/跑命令、本卡 scope 内)→ CC 原生 permission 当场点,不上 board;
**升级门**(跨角色/跨项目/落卡)→ `work_signal(blocked)`,交创始人在 webui 仪表盘看。

## C.4 一张卡怎么走(机制速览)
```
你 /team 拆 → team_commit 落卡(脑单写者)
        ↓  dispatcher 自动 promote + 桥代持
你 /work → work_next 领卡(拿 run_id)→ work_context 读上下文
        ↓  起 @<角色> subagent 干(checkpoint:work_alive 查存活 / work_report 报跨界发现)
        ↓  干不下去? → work_signal(blocked) 说清卡在哪
完成 → work_signal(done, run_id) → 桥替你做原生 complete
```
三个"它在保护你"的不变量:① 脑是看板控制结构唯一写者,你只投自陈信号;② **run-id 守卫**:卡被 cancel/改计划,你的晚到完成被原子弹回,`work_alive` 返回 `alive=False` = 停手;③ 跨界发现 `work_report('discovery')` 交脑路由,**你不建卡**。

## C.5 和创始人协作的纪律
- **看板共享**:你落的卡、完成的卡,创始人都看得到,反之亦然。**落卡 = 真写共享 board**,慎重、等点头。
- **项目自动分流**:`brain-mcp` 按你 **CC 启动目录** → repo 根 → slug 自动 scope 到对应项目看板,不串项目。要指定别的项目:命令带 `项目名`;跨机/改名对齐:项目根放 `.oc/project`(内容 = board slug)。
- **改代码走 git**:要改 OC 本身 → **自己 clone 一份 repo**、改、走 git/PR,**不碰创始人工作树**(`/home/claude-user/...`)。共享仓库你**只读**(跑 `--apply` 那种读声明的操作)。
- **不给你 docker**(= root 等价,会抹掉隔离)→ 改 OC 自己 clone + git。
- **飞书群发**:派卡提醒发到「MongoAI讨论群」(非点对点)。**让创始人把你拉进群**才收得到。

## C.6 脑的几个"面"(看板 / 知识库 / 记忆)
webui、CLI、你的 CC **跑的是同一个脑**(共享 `./hermes-home`)。换入口,不换脑。
- **看板 webui**:`http://127.0.0.1:8787` —— 看卡 + DAG、审升级门(登录口令问创始人)。
- **notebook**:`http://127.0.0.1:3000` / 公网 `notebook.enjoyapier.cloud` —— 跨项目蒸馏知识;CC 里召回 `recall_notebook`。
- **脑记忆两层**(联邦,引用不吞并):全局层(`MEMORY.md`/`USER.md`:你是谁/偏好,精选只读)+ 每项目层(`hermes-home/projects/<slug>/memory.md`:`/learn` 的落点);召回 `recall_memory`。

## C.7 验证 + 排障速查

| 症状 | 多半原因 | 怎么办 |
|---|---|---|
| `claude mcp list` brain-mcp 不是 ✓ | IP/端口不对,或服务没起 | 确认 `OC_TS_IP`(`tailscale ip -4`)、端口 `:8932`;创始人 `docker compose ps brain-mcp-orchestrator` |
| 注册了工具但 CC 里没有 | 注册 ≠ 当前会话生效 | **重启 CC** |
| `/team`/`/work` 命令不存在 | 没跑 `project.sh cc --apply`,或装错 `~/.claude` | 重跑 Part B 第 3 步;确认 `OC_CC_HOME` 没被改 |
| a-browser 连不上/驱不动 Windows | 缺 `Host` 头,或 Windows 侧没开/访不了公网 | 注册带 `--header "Host: host.docker.internal:<port>"`;Windows 要能访 `enjoyapier.cloud` |
| 收不到派卡提醒 | 没在飞书群里 | 让创始人把你拉进「MongoAI讨论群」 |
| `claude` 启动弹登录 | 自己账号没登 | 跑 `claude` 走 OAuth 登**你自己**订阅(🔴 别拷创始人 creds) |
| 卡落错项目板 | 项目 scope 判定错 | 项目根放 `.oc/project`(=board slug);或命令显式带项目名 |

**一句话自检**:`cd <项目> && claude` → `/brain` 出手册 + `/work` 能跑 = 你这只手通了。

## C.8 速查卡(贴墙上)
```
身份      你 = 座舱 :8932,和创始人对等,全部功能(thin :8930 与你无关)
登录      claude(你自己的 Anthropic 账号；🔴 绝不拷创始人 creds)
接入      一条命令:OC_TS_IP=… bash team/bridge/cc/oc-init.sh → claude 登录 → 重启
五命令    /work 领卡执行 · /team 拆卡落卡 · /learn 回流学习 · /equip 配能力 · /brain 看手册
铁律一    看板只有脑能写——你只发信号,桥替你 complete,绝不直接改卡
铁律二    写/动作经命令(带策展);只读 recall_* 可直调
停手      只有一种:真干不下去(缺东西/要人选方向)→ work_signal(blocked) 说清卡在哪
协作      共享看板/记忆;改 OC 自己 clone 走 git;不动对方工作树;落卡=真写,慎重
排障      mcp list 不是✓ → 查 IP/端口/重启 CC；命令没了 → 重跑 project.sh cc --apply
```

---

> **维护**:本手册随 OC 演进更新。真相源:命令 = `team/bridge/commands/*.md`;persona 面 = `brain-mcp/persona.py`;
> 环 + 门 = [`inner-outer-loop-contract.md`](inner-outer-loop-contract.md)。本页是它们的操作视图,改了就同步本页。
> **两挂起项**:① docker 默认不给(给=co-root、隔离作废);② 凭证只用 partner 自有账号(跨用户共享=封号线)。
