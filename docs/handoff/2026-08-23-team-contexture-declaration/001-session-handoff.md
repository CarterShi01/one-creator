# Team 声明 Contexture 化：会话交接

日期：2026-08-23

## 当前提交点

- 分支：`master`（已推）
- 起点：`e4b724e6 fix(deploy): reload applied Hermes profiles`
- 终点：`63e8f1c2 chore(team): drop the migration generators, keep the evidence`
- 规模：13 个提交 · 185 文件 · +5094 / −3721

## 这次做完了什么

Team 域的声明从「四份 YAML + 两组 markdown + 四层代码」变成「一个 profile 一个类」。

```
oc_app/domains/team/
├── team.py         Team(Role) —— 域的根，只做组装
├── profile.py      Profile(Role) —— 只持标签，不发装备
├── hands.py        CLAUDE_CODE · CODEX · HERMES
├── profiles/       37 个类 + 同名 .md 正文
├── skills/         14 个类 + bodies/<name>.md
├── tools/          34 个外部能力包装，经 gateway
├── ops.py          维护声明本身（11 个工具）
├── squad.py        项目运行时选择 —— 唯一还是数据的东西
├── selectors.py    selector 语法（现在只用于查询，不再用于绑定）
├── gateway.py      外部能力的出口句柄
└── public_api.py   给 Distribution / capability manifest 的读投影
```

删除：`controllers/` `use_cases/` `models/` `infrastructure/`（含 `declaration_data/`）、
根目录死壳 `team/`、三个只测旧层的测试。

树：**159 节点**（39 role · 37 skill · 83 tool），建树约 6 ms。
`open("team")` 5693 字符 = 37 张身份卡，这就是路由面。

## 三个必须分清的词

| 概念 | 词 | 是什么 |
|---|---|---|
| Contexture 节点类型 | `Role` | 框架类型：责任边界 |
| Team 声明的业务身份 | **Profile** | 一份 agent 配置 |
| Profile 在树里的落点 | 一个 `Role` 实例 | **投影，不是继承** |

`slug` 属于 Project，Team 不借用。「skill」两边同义，不换词。

## 一条纪律（改代码前先读这条）

**`Profile` 基类只持标签，不发装备**（`oc_app/domains/team/profile.py:35`）。

每个技能、每个工具都写在子类自己的 `skills=` / `tools=` 里。
理由是**读一个 profile 的类必须能知道它全部能干什么**——一个悄悄注入共享技能的
基类会毁掉这个性质。原来 `roster.yaml` 顶部 `bindings:` 批发的装备，现在在每个
子类里写全。要复用就用**显式函数**在子类里可见地调用。

**继承传标签，组合传装备。**

## 什么变、什么不变

| | 变更方式 | 生效方式 |
|---|---|---|
| **roster**（队伍池子） | 改代码，走 PR | 重启 oc-app（重编译约 6 ms） |
| **squad**（这项目开了谁） | 运行时写 `projects/<slug>/squad.yaml` | 下一次调用即生效，不重启 |

`decide-draft` 批准后**不再写文件**：声明是代码，批准授权一次代码变更并这么说。
`upsert-role` / `upsert-resource` 随 YAML 一起退役。

## 怎么验证

```bash
export PYTHONPATH=<contexture 路径>:.
python3 oc_app/tests/migration/check_team_translation.py     # 37 个 profile 对冻结基线
python3 oc_app/tests/check_team_selectors.py
python3 oc_app/tests/check_team_drafts.py
python3 oc_app/tests/check_team_squad.py                     # 需 jsonschema
python3 external/gateway/agentgateway/gen-gateway-config.py --selftest
python3 external/gateway/agentgateway/gen-gateway-config.py --check
python3 tools/migration/check_oc_app_layers.py               # team 应为 0 条
```

CI 的 `oc-app-selftest.yml` 已接上前六条。

---

## ⚠️ 待办（按紧急度）

### 1. 网关配置已重生成但未部署

`external/gateway/agentgateway/config.yaml` 现在是 **16 条路由**，
但**需要 `restart oc-agentgateway` 才生效**。变更：

- **新增 7 条**，含 dev / code-reviewer / devops / pm 的 GitHub 授权（8/8/7/7 个操作）——
  **这四份精确授权此前从未被执行过**（github-mcp 走 stdio，生成器只服务 http 叶子）。
- **收紧 7 条**：从「全放」变成精确清单。
- **删除 5 条**：其中 `/info-interaction-officer`(lark) 与 `/mcp-canary`(dify-canary)
  是下面第 2 条的后果。

部署纪律见 `external/gateway/README.md`：**必须从 master worktree 起**，
否则它会挂到别的 worktree 的 config 上（2026-07-01 踩过）。

### 2. 十个连接器没有工具包装

`a11y-mcp` · `figma-context` · `chrome-devtools` · `shadcn-ui` · `lark` ·
`notion` · `dify-canary` · `mcp-k6` · `mcp-scan` · `trivy`

各被 1–3 个 profile 绑，原来都是 allow-all，**它们的操作名无法从本仓核实**。
我没有为无法核实的上游发明签名——那会在树里放进首次调用就失败的东西。

后果：`info-interaction-officer` 与 `mcp-canary` 暂时失去外部能力。

补的做法：查上游或问网关拿 `tools/list`，在 `oc_app/domains/team/tools/` 下按
现有三个模块的写法手写包装，并在 `tools/__init__.py` 的 `ROUTES` 里加 endpoint。
写几个就是收窄到几个，不需要另设 allow 清单。

### 3. 两份正文没有 profile

- `_HUMAN` —— 真人角色的组织图注记（founder-ceo / legal / accounting），不是 agent。
- `context-manager` —— 写了但从未进花名册，只被 ADR 0105 等文档引用。

两份都随 `declaration_data/` 一起删了（在 git 历史里）。**去留待定**：
要保留就分别落成文档或一个真正的 profile 类。

### 4. infra 对连接器 transport 的期望模型要重想

`infra/api.py` 原来按每条 catalog 记录的 `transport: http` 决定"这个能力需要
一个 infra 对象"。Team 不再声明 transport——**所有可集中连接器现在经一个网关**，
需要期望态的是网关本身，不是每个叶子。

我把那个投影改成「没有显式文档就返回空」并写了注释，**没有猜**。
怎么把网关纳进 infra 模型是 infra 自己的问题。

### 5. `oc_app/tests/migration/` 是一次性脚手架

`baseline.json` 是重构前声明的快照，`check_team_translation.py` 拿它对账。
**review 完就该整个删掉**——基线是一份已不存在的东西的快照，roster 正常演进后会失真。

---

## 这次挖出来的五个事实

1. **20/39 份角色正文带着逐字节相同的一段。** 「OC Hand 执行纪律」在 20 份里完全一样——
   它说的是「任何一只手怎么干一张卡」，对每个 profile 都成立，因此没有描述任何一个。已剥离。

2. **31 个被绑定的技能里，14 个根本没有正文。** `software-development`（9 个 profile 绑）、
   `kanban-orchestrator`（cto 拆卡的凭据）都只有 catalog 里一句话。
   Contexture 强制 `Skill` 非空 instructions，这条硬闸把它们全逼了出来：
   7 个写出来、6 个降级进 remit、1 个摘掉（`github` 有真 Tool，技能层重复没有意义）。

3. **四份 GitHub 精确授权此前从未生效。** 整份声明里唯一精确声明最小权限的地方，
   因为 github-mcp 走 stdio 而没有网关路由。现在第一次落进 CEL 规则。

4. **旧的标签闭集已经漂了。** `labels.yaml` 声明了 `division: gtm` 与
   `project: one-creator`，没有任何 profile 使用。改成从 profile 派生后自动消失。

5. **「allow-all」这个状态不存在了。** 够到一个操作意味着有人为它写了包装，
   所以「绑了连接器但没给清单」这个状态在结构上没有了。

## 相关文档

- 决策：`docs/adr/0118-team-roster-as-contexture-subtree-and-foreign-mcp-through-gateway-channel.md`（accepted）
- 执行计划：`docs/briefs/team-contexture-refactor-execution.md`
- 现状：`docs/design/2-citizens/team.md`（本次重写，零违规）
