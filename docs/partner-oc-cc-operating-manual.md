# Partner × OC × CC —— 操作执行手册(给 tseme:零基础上手 OC)

> **读者**:tseme —— 创始人的**对等合伙人**,此前**完全没接触过 OC**,要用 **Claude Code(CC)** 配合 OC 干活。
> **目标**:读完这一份,你不需要懂 OC 的内部架构,就能每天用 CC 把活领下来、干完、回写,和创始人在
> **同一批看板/记忆/团队**上协作。
>
> **你的身份(先记住这一句)**:你和创始人**对等**——连的是**座舱面 `:8932`**,**全部功能都能用**
> (领卡执行 + 规划落卡 + 看整板 + 回流学习 + 给手装备能力)。OC 里那个"失明 thin 面 `:8930`"
> **不是给你的**——它只给**远程/不可信的手**(比如 Windows 上的 Codex)。你永远在座舱,一个身份、全权。
>
> **本手册 = 日常操作**;**首次开机/建账号**(创始人 root 侧的活)在 [`partner-onboarding-runbook.md`](partner-onboarding-runbook.md)。
> 两份配套:那份讲"怎么把你这台手装出来",本份讲"装好之后你怎么用"。

---

## 0. 30 秒心智模型(OC 是什么)

OC(one-creator)= **一人公司的 AI 操作系统**。一句话骨架:

> **一个脑 —— N 只可换的手 —— 一层薄缝。**

- **脑** = Hermes:嘴(对话)+ 记忆 + **看板的唯一写者**。它决定活怎么编排、派给谁。
- **手** = 执行器。**你的 CC 就是一只手**(将来还可能有 Codex 等)。手**被脑派活 → 干 → 把结果报回看板**。
- **缝** = `brain-mcp`:把"手"伸进"脑"的那道薄门(一组 MCP 工具)。你在 CC 里调的 `work_*`/`team_*`/
  `recall_*` 全是它暴露的。

**两条贯穿始终的铁律**(后面反复出现,先混个脸熟):
1. **看板的控制结构只有脑能写。** 你**不直接改卡**(不自己 complete/建子卡/改路由);你只发**信号**,
   由桥(bridge)替你做原生 complete/block。
2. **写/动作类经命令(带策展 + 硬门);只读类(`recall_*`)可以直接调。**

> 想随时在 CC 里复习这套?敲 **`/brain`**(只读手册,见 §3.5)。它是"理解脑"的唯一命令,永不做事。

---

## 1. 你是哪种手(为什么你是座舱、thin 面与你无关)

OC 的 `brain-mcp` 按**信任**分两个面,是**两类手的边界**,不是你要二选一的"两个身份":

| | **座舱 `:8932`(orchestrator)= 你** | thin `:8930`(失明)= 不是你 |
|---|---|---|
| 给谁 | 坐在这台机器上的**全权手**:创始人 + 你 | **远程/不可信**的手:Windows Codex、未毕业外包手 |
| 能干啥 | 领卡执行 **+** 规划落卡(`/team`)**+** 看整板 **+** `cancel` **+** 回流 **+** 装备 | 只能领"派给自己"的卡执行,**看不到整板、不能落卡** |
| 你怎么连 | `OC_BRAIN_PORT=8932`(默认即此) | 你**用不到** |

代码原话(`team/scripts/oc-cc.sh:11`):**"同机的你/partner 用 founder;worker 只给远程/不可信手。"**
→ **你 = 座舱 = 和创始人对等。** 下面所有命令你都能用,不打折。

---

## 2. 一次性接入(装好你这只手)

> **前置(创始人侧已做)**:在这台 Ubuntu 上给你建了隔离 OS 用户 `tseme`、系统级装了 Node 20 + Claude Code、
> 配好 `ssh tx` 免密。这些是 [`partner-onboarding-runbook.md`](partner-onboarding-runbook.md) 的内容,**不在本手册重复**。
> 你只需从你自己的 `tseme` 用户里跑下面 4 步。

### 本机当前值(创始人确认 / 以实际为准)

| 项 | 值 | 怎么确认 |
|---|---|---|
| 座舱面 `brain-mcp` | `http://100.80.85.62:8932/mcp` | `100.80.85.62` = 本机 `tailscale ip -4` 的 100.x;**变了就替换** |
| Windows 远程手(可选)| `http://172.17.0.1:{8931,8951,8971}/mcp` | a-browser / a-win / a-cu,各带 `Host: host.docker.internal:<port>` 头 |
| 看板 webui | `http://127.0.0.1:8787` | 本机 loopback,登录口令问创始人 |
| notebook(知识库)| `http://127.0.0.1:3000`(或公网 `notebook.enjoyapier.cloud`)| SilverBullet |
| 飞书通知群 | 「MongoAI讨论群」 | 让创始人**把你拉进群**,你才收得到派卡提醒 |

### 第 1 步 —— 用你自己的 Anthropic 账号登录(🔴 红线)

```bash
claude     # 首次启动走 OAuth,登录【你自己的】订阅
```

> 🔴 **绝不拷创始人的 `.credentials.json`。** 跨用户共享订阅凭证 = Anthropic 明确的**封号触发**。
> 你的 CC 用**你自己**的账号认证;脑/看板/团队是经 `brain-mcp` 共享的**服务端**,与你 CC 用谁的订阅**无关**。

### 第 2 步 —— 注册 brain-mcp 座舱面 + Windows 远程手

```bash
# 座舱面(:8932)—— 你的全权脑入口
claude mcp add --scope user brain-mcp --transport http http://100.80.85.62:8932/mcp

# Windows 远程手(可选,只有你要驱动那台 Windows 机时才需要)
claude mcp add --scope user a-browser --transport http http://172.17.0.1:8931/mcp --header "Host: host.docker.internal:8931"
claude mcp add --scope user a-win     --transport http http://172.17.0.1:8951/mcp --header "Host: host.docker.internal:8951"
claude mcp add --scope user a-cu      --transport http http://172.17.0.1:8971/mcp --header "Host: host.docker.internal:8971"

claude mcp list      # 期望:全部 ✓ Connected
```

> ⚠️ 注册 ≠ 当前会话生效:**重启 CC** 才加载工具。a-browser 驱 Windows 浏览器需能访公网 `enjoyapier.cloud`。

### 第 3 步 —— 把 OC 工作模式装进你的 CC(一条命令)

这一步把 `/work`·`/team`·`/learn`·`/equip`·`/brain` 五个命令、角色 subagent、纪律 hook 物化进你自己的 `~/.claude`。
它**读共享仓库的声明、写你自己的 CC 配置**,零 Claude 交互:

```bash
cd /home/claude-user/workspace/one-creator      # 共享仓库(同机可读)
OC_TS_IP=100.80.85.62 team/scripts/project.sh cc --apply
```

> 默认 `OC_BRAIN_PORT=8932`(座舱)——正合你的身份,**不用设**。
> 装完它会自动幂等注册 brain-mcp(= 第 2 步的座舱那条),之后**任意目录 plain `claude` 就自带 OC**。

### 第 4 步 —— 验证

```bash
claude mcp list                  # brain-mcp(:8932)+(可选)a-* 全 ✓ Connected
cd ~/任意项目目录 && claude       # 进去敲 /brain → 能看到脑的总控手册 = 通了
```

---

## 3. 五个命令(你的日常全部)

OC 给手的能力 = **功能四轴 + 理解一轴**,五个 slash 命令。**记住这五个,你就会用 OC 了。**

| 命令 | 轴 | 一句话 |
|---|---|---|
| `/work` | 执行 | 领"派给我"的卡 → 起收窄 subagent 干 → 回写看板 |
| `/team` | 规划·控制面 | 看团队 / 咨询该派给谁 / 把目标拆成卡**落到看板** |
| `/learn` | 回流 | 把这次学到的高价值结论**回流进可移植的脑记忆** |
| `/equip` | 装备 | 给**当前这只手**按需配 skill/tool(不进看板) |
| `/brain` | 理解(只读)| 脑的总控手册:心智模型 / 它能干啥 / 怎么交互 |

### 3.1 `/work` —— 领卡执行(你最常用)

**什么时候用**:创始人/脑已经把活拆成卡、派到了你名下(你会在**飞书群**收到提醒)。

```text
/work            # 领最多 3 张派给我的卡,逐张起对应角色的 subagent 干完,回写
/work 1          # 只领 1 张
/work 3 monge-ai # 领 monge-ai 项目的卡(默认按当前目录自动判定项目)
```

它内部做的事(你**不用管**这些机制细节,敲 `/work` 就行):
1. `work_next` 拉**已被桥代持、正等人干**的卡(每张带 `id`/`title`/`run_id`);
2. 逐卡 `work_context` 读完整上下文 → 按卡的 `assignee` 角色 **spawn `@<角色>` subagent**(已按该角色最小授权)去干**这一张卡**;
3. 干完 `work_signal(done)` 自陈 → **桥替你做原生 complete**;
4. 撞 **7 硬门**(见 §4)→ `work_signal(blocked)`,停下交回创始人 YES,**绝不自动执行**。

> ⚠️ subagent **没有看板工具**——board I/O 归你(driver);它只在卡的 scope 内干活、返回简明结果。

### 3.2 `/team` —— 规划 + 拆卡 + 落卡(座舱专属,你能用)

**什么时候用**:你有一个**目标/任务**,想把它拆成卡、派给合适的角色、**落到共享看板**让大家(含你自己 `/work`)接。

```text
/team                      # 无参:把本项目团队按 division/tier 列成树,谁能干啥
/team 给老人版小程序加录音分享     # 一句话目标:用 Opus 套原生路由契约【dry-run 拆解】,不落卡
/team dev                  # 进 @dev 子 profile(它若是 orchestrator 可再 /team 递归往下)
```

三步走(**落卡永远等你显式点头**):
1. **咨询/拆**:`/team <目标>` 给你一个拆解草案(拆成哪几块、各派给谁)——这步**只在对话里,不写看板**;
2. **改**:你给意见(换角色/合并/拆分),它在同一段对话里改,你的意见不丢;
3. **落**:你说"就这么落 / 落卡" → 它才 `team_commit` 把**定稿**落成真卡(**大脑单写者**)。落完告诉你:落了哪几张卡(id)+ 哪个板。之后走 dispatcher → 桥 → 你 `/work` 接。

> ⚠️ **落卡是对共享 board 的真写**,会被创始人和你都看到。**绝不因为带了参数就自动落**——永远等你点头。

### 3.3 `/learn` —— 把学到的回流进脑(别锁死在本地)

**什么时候用**:这次会话学到了**会改变未来跨任务决策**的结论/教训/创始人偏好/可复用做法。

```text
/learn 老人版录音组件在低端机要降采样到 16k 否则崩    # 一句话结论
/learn <结论> dev                                  # 末尾可带归属角色(默认 general)
```

- 它 `learn_deposit` 落进**当前项目的可移植记忆**(`hermes-home/projects/<slug>/memory.md`,git 备份)+ 排进每周回放(喂活脑的学习闭环)。
- **任何 CC 会话都能用**,包括 plain `claude`(brain-mcp 已用户级常驻)。
- **边界**:跨项目的**全局**事实/创始人偏好**不走这条**(归全局记忆层,另行精选);只是临时细节、或代码已记录的**不用回流**。

### 3.4 `/equip` —— 给当前手配 skill/tool(装备面,不进看板)

**什么时候用**:干当前活发现**缺某个能力**(某个 skill 或 tool)。和 `/team` 正交——`/team` 是控制面(拆卡走脑),`/equip` 只动**你本地这只手**的能力配置。

```text
/equip 处理传统蒙文竖排排版    # 推荐本 scope 内最小 skill/tool 子集 → 你点头才装
/equip                       # 无参:列本项目通常该挂哪些
```

- **推荐 → 你确认 → 装**(默认建议,**绝不静默装**);**宁少勿多**(装多了拖累推理)。
- 它**不进看板、不进 profile、不进拆卡推理**(skill/tool 是"1.5 公民")。

### 3.5 `/brain` —— 脑的总控手册(只读,随时查)

**什么时候用**:任何时候想搞清"这套怎么回事 / 脑能干啥 / 我现在能调什么"。**它只解释,永不做事。**

```text
/brain          # 总览 + 心智模型 + 章节清单
/brain flow     # 一张卡的生命周期(你的操作环)
/brain persona  # 我在哪个面 / 为什么有些东西看不到
/brain tools    # 我【现在】能调的意图工具(从活工具面读,不臆造)
/brain memory   # 脑怎么记(联邦两层)
/brain adr      # 决策怎么记(ADR-as-code)
```

> 它是**人 ↔ 脑的"理解"接口**;"做事"永远是 `/work`·`/team`·`/learn`·`/equip` 的事。

---

## 4. 7 道永久硬门(必背 —— 你的 permission 是放宽的,全靠自觉)

⚠️ **OC 工作模式下,CC 的 permission 是放宽(bypass)的——没有自动拦截兜底。** 这意味着碰到下面这 7 类动作,
**全靠你自觉停手**。撞门 → **不要执行**,改 `work_signal(blocked)`(或在对话里告诉创始人),等创始人 **YES**:

1. **merge / push 主干**
2. **删数据**
3. **花钱**
4. **对外发送 / 发布**(发邮件、发帖、对外承诺……)
5. **改凭证**
6. **民族语言法务**(传统蒙文相关的对外/法务动作)
7. **改运行栈 / 上线部署**

> 这 7 门**永久人工**,不因为"我正坐在 CC 里"就降级。真正的兜底 = **人在 CC 里 + CC 自己的 permission**;
> 手本身也没有 push/钱/prod 的凭证(结构性断掉)。判据细节见 [`inner-outer-loop-contract.md`](inner-outer-loop-contract.md) §门的两分。

**门的两分**(不是所有审批都要惊动看板):
- **就地门** = 改文件 / 跑命令 / 小额可逆、**本卡 scope 内** → CC 原生 permission 当场点,不上 board;
- **升级门** = 跨角色 / 跨项目 / 落卡 / 撞 7 硬门 → `work_signal(blocked)`,交创始人在 webui 仪表盘审。

---

## 5. 一张卡怎么走(机制速览,你不用记细节)

作为**座舱手**,你既是"发起端"(`/team` 拆卡落卡),也是"执行端"(`/work` 领卡干)。一张卡的完整环:

```
你 /team 拆 → team_commit 落卡(脑单写者)
        ↓  dispatcher 自动 promote + 桥代持
你 /work → work_next 领卡(拿 run_id)→ work_context 读上下文
        ↓  起 @<角色> subagent 干(checkpoint 时 work_alive 查存活 / work_report 报跨界发现)
        ↓  撞硬门? → work_signal(blocked) 交创始人 YES
完成 → work_signal(done, run_id) → 桥替你做原生 complete
```

**三个你只需知道"它在保护你"的不变量**:
1. **脑是看板控制结构的唯一写者**;你只投自陈信号。
2. **run-id 守卫**:`work_next` 给你的 `run_id` 全程带着;卡若被 cancel/改计划,你的晚到完成会被**原子弹回**,板永远一致。`work_alive` 返回 `alive=False` = 该停手了。
3. **跨界发现别自己建卡**:发现"需要别的角色/跨项目的活" → `work_report(kind='discovery')` 交脑路由,**你不建卡**。

> `/work` 已经把 `run_id`/`work_signal`/`board` 这些机制**替你处理掉了**——你只敲 `/work`,这些不用你管。

---

## 6. 和创始人协作的纪律(同一批看板,别互相踩)

你和创始人**共享同一个脑 + 同一批看板/记忆/团队**。协作要守的几条:

- **看板是共享的**:你 `/team` 落的卡、`/work` 完成的卡,创始人都看得到,反之亦然。**落卡 = 真写共享 board**,慎重、等点头。
- **项目自动分流(别串项目)**:`brain-mcp` 按你 **CC 启动目录** → repo 根 → slug 自动 scope 到对应项目看板。
  在 `monge-ai` 目录开的 CC 不会动 `one-creator` 的板。要指定别的项目:命令带 `项目名` 参数(如 `/work 3 monge-ai`)。
  跨机/改名对齐:项目根放一个 `.oc-project` 文件(内容 = board slug)。
- **代码走 git 交接,别动对方工作树**:你要改 OC 本身 → **自己 clone 一份 repo**、改、走 git/PR,**不碰创始人的工作树**
  (`/home/claude-user/...`)。共享仓库你**只读**(跑 `--apply` 那种读声明的操作)。
- **不给你 docker**:docker = root 等价,会抹掉隔离。所以"改 OC 容器/读对方记忆"这类不通过你——要改 OC 自己 clone + git。
- **飞书提醒是群发**:派给手的卡提醒发到「MongoAI讨论群」(非点对点)。**让创始人把你拉进群**,你才收得到。群里所有人收到同样的提醒。

---

## 7. 看板 / 仪表盘 / 知识库(脑的几个"面")

webui、CLI、你的 CC **跑的是同一个脑**(都共享 `./hermes-home`)。换入口,不换脑。

- **看板 webui**:`http://127.0.0.1:8787` —— 看卡 + DAG 依赖图、审升级门(创始人的仪表盘;你也能看)。登录口令问创始人。
- **notebook(冷知识库)**:`http://127.0.0.1:3000` 或公网 `notebook.enjoyapier.cloud` —— 跨项目蒸馏的知识/教训。在 CC 里召回用 `recall_notebook`。
- **脑记忆分两层**(联邦,引用不吞并):
  - **全局层**(`MEMORY.md`/`USER.md`):你是谁 / 偏好 / 跨项目约定 —— **精选有界**,只读;
  - **每项目层**(`hermes-home/projects/<slug>/memory.md`):项目记忆 —— 你 `/learn` 回流的落点。
  - 召回:`recall_memory`(搜/读/列你的记忆)。

---

## 8. 验证 + 排障速查

| 症状 | 多半原因 | 怎么办 |
|---|---|---|
| `claude mcp list` 里 brain-mcp 不是 ✓ | IP/端口不对,或服务没起 | 确认 `OC_TS_IP`(`tailscale ip -4`)、端口 `:8932`;让创始人 `docker compose ps brain-mcp-orchestrator` |
| 注册了工具但 CC 里没有 | 注册 ≠ 当前会话生效 | **重启 CC** |
| `/team`/`/work` 命令不存在 | 没跑 `project.sh cc --apply`,或装到了别的 `~/.claude` | 重跑第 3 步;确认 `OC_CC_HOME` 没被改 |
| a-browser 连不上 / 驱动不了 Windows | 缺 `Host` 头,或 Windows 侧没开/访不了公网 | 注册必须带 `--header "Host: host.docker.internal:<port>"`;Windows 要能访 `enjoyapier.cloud` |
| 收不到派卡提醒 | 没在飞书群里 | 让创始人把你拉进「MongoAI讨论群」 |
| `claude` 启动弹登录 | 你自己的账号没登 | 跑 `claude` 走 OAuth 登**你自己**的订阅(🔴 别拷创始人 creds) |
| 卡落错了项目板 | 项目 scope 判定错 | 在项目根放 `.oc-project`(=board slug);或命令显式带项目名 |

**一句话自检**:`cd <项目> && claude` → 敲 `/brain` 能出手册 + `/work` 能跑 = 你这只手通了。

---

## 9. 速查卡(贴墙上)

```
身份      你 = 座舱 :8932,和创始人对等,全部功能(thin :8930 与你无关)
登录      claude（你自己的 Anthropic 账号；🔴 绝不拷创始人 creds）
五命令    /work 领卡执行 · /team 拆卡落卡 · /learn 回流学习 · /equip 配能力 · /brain 看手册
铁律一    看板只有脑能写——你只发信号,桥替你 complete,绝不直接改卡
铁律二    写/动作经命令(带硬门);只读 recall_* 可直调
7 硬门    push主干·删数据·花钱·对外发送·改凭证·民族语言法务·上线 → 停,交创始人 YES
协作      共享看板/记忆;改 OC 自己 clone 走 git;不动对方工作树;落卡=真写,慎重
排障      mcp list 不是✓ → 查 IP/端口/重启 CC；命令没了 → 重跑 project.sh cc --apply
```

---

> **维护**:本手册随 OC 演进更新。命令/persona/硬门若变,真相源在
> `team/bridge/commands/*.md`(命令)、`brain-mcp/persona.py`(persona 面)、
> [`inner-outer-loop-contract.md`](inner-outer-loop-contract.md)(环 + 门);本页是它们的操作视图,改了就同步本页。
> 配套首次开机见 [`partner-onboarding-runbook.md`](partner-onboarding-runbook.md)。
