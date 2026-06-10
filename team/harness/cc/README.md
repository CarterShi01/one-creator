# team/harness/cc — OC 对 Claude Code 这个 harness 的「工作模式」声明层

> **一句话**:CC 端要长成 OC 想要的样子(per-卡收窄的 subagent + `/work` 一键拉卡 + 自动回写 + 接 brain-mcp 手面),
> 这些**不在 CC 本地手写**——按 one-creator 定位(ADR 0005/0007:声明全在大脑 OC),**声明在这里**,projector **一条命令**物化进 CC。
>
> 决策见 **ADR 0013**(subagent=per-卡收窄单元 + 操作路径 + 计费边界)、**ADR 0007**(声明→发现→物化三层)、**ADR 0012**(owns/does_not)。

## 为什么是新建目录、为什么叫 harness
- **harness** = agent 的运行时/CLI(Claude Code、Codex 都是 harness)。本目录 = OC 对**某个 harness 的工作模式适配**,与已有概念正交:
  - `roster.yaml` = 角色 + 能力(owns/does_not/skills) · `engines.yaml` = 模型引擎 · `toolhands.yaml` = 工具端点 · `profiles/` = 角色身份。
  - 这些都不是"CC 该怎么操作"。**"CC 的工作模式(命令/hook/subagent 装配)"是新关注点 → 新目录 `team/harness/<executor>/`**(`cc` 现在,`codex` 将来)。
- 这是 ADR 0007 **③物化层**的 CC 目标声明源(物理 `.claude/` 永不手写,从这里 + roster 派生)。

## 目录内容(声明,不是运行实例)
```
team/harness/cc/
├── README.md                 # 本文 = 设计
├── bootstrap.sh              # 一条命令把 work-mode 装到「任意一台机」(tailnet 自检→pull→--apply→提示登录)
├── tool-policy.yaml          # role→CC 工具类(read_only/read_test/write)最小授权映射(ADR 0013)
├── commands/
│   └── work.md               # /work slash 命令(my_work→按 assignee spawn @<role>→并行→回写)
├── hooks/
│   ├── session-start.sh      # SessionStart:surface 我的队列 + 待审硬门(pull)+ 跨机声明漂移自检
│   └── report-back.sh        # PostToolUse(Task)/Stop:subagent 完成 → 写状态回 board(经 brain-mcp 手面)
└── settings.fragment.json    # 要并进 ~/.claude/settings.json 的 hooks + brain-mcp(手面)mcp 注册
```
> ⚠️ **subagent 角色文件不在此手写**——从 `roster.yaml` 的 `owns/does_not`(→ `tools:` 白名单,ADR 0012/0013)
> + `skills`(→ `skills:`)+ `mcp`/toolhands(→ `mcpServers:`)**派生**。projector 生成 `~/.claude/agents/<role>.md`。

## 一条命令安装(扩展现有 projector)
```bash
team/scripts/project.sh cc --apply
```
它做四件,把 OC work-mode 物化进 **用户级 `~/.claude/`**(装一次,所有 project 的 CC 都有):
1. **subagents**:遍历 roster → 生成 `~/.claude/agents/<role>.md`(`tools` 从 owns/does_not 最小授权;只读角色锁 Read/Grep/Glob,写角色给最小写集;`skills`/`mcpServers` 从 roster/toolhands)。
2. **commands**:`commands/work.md` → `~/.claude/commands/work.md`(于是有 `/work`)。
3. **hooks**:`hooks/*.sh` → `~/.claude/hooks/`,并把 `settings.fragment.json` 的 hooks 段**合并**进 `~/.claude/settings.json`。
4. **brain-mcp 手面**:注册 `claude mcp add --scope user brain-mcp …`(默认 hand persona,ADR 0011 失明)。

→ 之后任意 `cd <project> && claude`:自动带 `/work`、角色 subagent、surface/回写 hook、连 brain-mcp 手面。

## 跨机部署:CC 不在 OC 同机(如另开一台 Mac)

这套设计**天生与「CC 跑在哪台机」无关**——因为三件事走三条不同通道,没有一条绑死同机:

| 面 | 内容 | 传输 | 绑机器吗 |
|---|---|---|---|
| **声明面** | roster / tool-policy / harness 模板 | **git**(one-creator repo) | 否——哪台机 clone 都一样 |
| **协调面** | board / memory / roster 活值 | **brain-mcp over Tailscale**(`OC_TS_IP:8930`) | 否——用 tailnet IP 不是 127.0.0.1 |
| **执行面** | CC 本体 + Max 登录态 | **本地** | 是,但本就该本地 |

`--apply` 是**纯文件生成、零 Claude 交互**,所以它在 Mac 上一样跑;它读 git 同步来的声明,写**那台机自己的 `~/.claude/`**。"声明在脑、物理本地物化"这条原则天生为多机准备。

**这正是已立的「跨机协作标准」(`docs/cc-codex-collab-standard.md`)**:Mac 跑 CC = "工作/执行机"(同 Windows/Codex,只是手换成 CC)——
- Ubuntu/OC = **设计 + repo 权威**(Hermes、kanban_db、单写者编排、push 声明),**全部不动**。
- Mac = 执行机:对**大脑 repo(one-creator)只读/pull**(皇冠明珠不给 push);对**它开发的 project repo 可读写 push**(那是它的活)。"只读"针对**大脑 repo**,不是所有 repo。
- Mac CC 在 Hermes 视角 = **又一只外部手(report-only 异步 subagent)**,位置无关(契合 Hermes-中心 pivot)。
- **认证**:Mac 用它自己的 Max **交互登录**(`claude`),**不需要 Ubuntu 容器那套 copy 凭证黑魔法**——那是容器没法交互登录的 workaround。本机登录反而是更正的 ② 路径,无 headless、无封号。

### 一条命令上新机
```bash
tailscale up                                              # 入网(同一 tailnet 才够得着 brain-mcp)
git clone git@github.com:CarterShi01/one-creator.git && cd one-creator   # 取声明(对此 repo 只读)
OC_TS_IP=100.80.85.62 bash team/harness/cc/bootstrap.sh  # tailnet 自检 → pull → --apply → 提示后续
# 之后按提示手跑(碰 Claude CLI / 需登录,脚本不替你做):
#   claude mcp add --scope user brain-mcp --transport http http://100.80.85.62:8930/mcp   # --apply 已打印此行
#   claude        # 首次交互登录
```

### #1 board 按「repo 身份」寻址,不按主机路径(brain-mcp/project.py)
跨机的命门:同一项目在两台机的**绝对路径不同**(Ubuntu `/home/.../one-creator` vs Mac `/Users/x/dev/one-creator`),
若按路径寻址就会**裂成两个 board**。解法 = 按 **repo 身份**解析 canonical slug(= board 名),优先级:
1. **`.oc-project` marker**(repo 根放一行 = 规范 slug)——显式、离线、与主机/clone 目录名都无关,override 之选。
2. **git `remote.origin.url` 仓库名**——身份派生;一个 repo 的**所有 clone/worktree 无论本地目录叫什么**都归一(跨机关键)。
3. **repo 根目录名**——无 remote/marker 的本地仓库回退(向后兼容)。

→ 同一 repo 在任意机器/路径/改名 clone 都解析成**同一 board**。顺带修了老 basename 的真问题:`git worktree` 各有自己的
toplevel 名,basename 并**没真的**让多 worktree 共享 board(老 docstring 的承诺),身份寻址才真正做到。验证:`brain-mcp/selftest_project.py`(17/17)。
> 还有一道前置要求(另记、梳理 team 时落实):**每张卡必须带 `role/assignee`**(=roster 角色名),`/work` 才能自动 spawn 对应最小权限 subagent。

### #2 版本戳 + 漂移自检,杜绝「Mac 声明陈旧」
多机最常见坑:你在 Ubuntu 改了 roster,Mac 还按旧角色/旧工具跑。机制:
- `--apply` 物化时写 **`~/.claude/.oc-harness-version`**(记 `sha`=本次声明的 git HEAD、`repo`=仓库路径、`agents`=生成的角色)。
- **session-start hook** 每次开场读它,比对仓库当前 HEAD(**纯本地、不联网**):落后就在 surface 里加一句
  `⚠️ OC 声明已变…先 git pull 再 --apply 重新物化`。便宜、自动、不烦人。验证:`selftest_projector.py`(18/18,含漂移用例)。

## 计费安全(ADR 0013)
本工作模式**全程交互式 ②(flat Max)+ shell hook(非 Claude)+ Hermes ①**,**不含任何 `claude -p`/Agent-SDK/headless** →
**不掉 6-15 的 API 计量池**。审批走 **Hermes chat(① LKEAP,pull)**,不强制飞书。详见 ADR 0013「计费安全边界」「审批面」。

## 现状 / 待落地
- ✅ 本目录 = 声明 + 命令/hook 模板 + `tool-policy.yaml`(role→CC tools 最小授权)。
- ✅ **`project.sh cc --apply` 已实现**:生成 `agents/<role>.md`(tools 从 tool-policy 最小授权、skills/mcp 从 roster;
  只读角色锁 Read/Grep/Glob、写角色最小写集、hand=none 跳过)+ 装 `/work` + hooks + 合并 settings(幂等)+ 打印
  brain-mcp 手面注册命令。验证:`python3 brain-mcp/selftest_projector.py`(14/14)。subagent **不带看板工具**(board I/O 归 driver,失明最大化)。
- ✅ **跨机就绪**(CC 可跑在另一台机如 Mac):`bootstrap.sh` 一键上新机;**#1** board 按 repo 身份寻址
  (`project.py`:marker>remote>basename,17/17);**#2** 版本戳 `.oc-harness-version` + session-start 漂移自检(18/18)。详见上「跨机部署」。
- ⬇ **装好后你还需手动跑一次**输出里的 `claude mcp add --scope user brain-mcp …`(注册手面),并设 `OC_TS_IP`;首次本机 `claude` 登录。
- Codex 对等 = 未来 `team/harness/codex/`(其隔离/工具收窄机制另核,ADR 0013)。
