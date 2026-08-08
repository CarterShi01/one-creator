# team/HANDS.md — 执行手标准(尤其:驱动"自带脑"的 agentic 工具 CC/Codex/未来 X)

> Hermes(脑)怎么**统一驱动一类特殊的手——自带 LLM 脑子的大型工具**(Claude Code、Codex、未来的 X)。
> 这类手 ≠ 普通 MCP 工具,需要专门抽象 + 统一调用标准。注册表见 [`bridge/hands.yaml`](../bridge/hands.yaml)。
> 这是用 Hermes 驾驭"会自己思考的下属"的通用抽象——本标准把它显式钉死,新工具照此接入。

> **状态(2026-06,避免过早抽象):单引擎期。** 当前只 1 个活引擎(CC),**实际机制直接用 oh-my-hermes 的 `choose-engine` + `implement-with-claude-code` skill**(已 vendored 在 `reference/oh-my-hermes`)。下面的引擎注册表(`bridge/hands.yaml`)+ Delegation Contract 是**设计标准 + 未来多引擎插槽**;等 Codex 真落地、感到"第二引擎"之痛,再把 `bridge/hands.yaml` 升级为运行时来源。现在它是 note,不是已启用的硬机制。

## 0. 两类手,别混
| 类 | 是什么 | 怎么调 | 例 |
|---|---|---|---|
| **Tool hand(工具手)** | 无脑的能力端点 | **按动作调用**(一次一个工具调用),MCP 协议够用 | MCP/CLI:playwright·lark·n8n·gh |
| **Agent hand(智能体手)** | **自带 LLM 脑 + 上下文 + 自己的 config/skills + 凭证 + 权限模型** | **委派一个任务**(它自己多步推理后交付) | CC·Codex·未来 X |

Tool hand 用 MCP 就够;**Agent hand 需要本标准**——它是"会自己思考的下属",不是函数。

## 1. 抽象:Agent hand = Engine × Role-profile
一个智能体手实例 = **引擎(哪种工具)× 角色档(以谁的身份/能力跑)**:
- **Engine** = 一种 agentic 工具(CC/Codex/…),由 `bridge/hands.yaml` 一条 descriptor 完全定义。
- **Role-profile** = 该引擎为某角色准备的**隔离 config**(config-dir + 能力包 + 凭证)= 你的 per-role CC profile,**推广到任意引擎**。
- 实例落地 = `hermes-home/profiles/<role>/<engine>/`(如 `profiles/dev/claude-code`、未来 `profiles/dev/codex`)。

→ **统一未来工具的关键:新工具 = 往 `bridge/hands.yaml` 加一条 descriptor**,角色/路由/调用契约/install 全部 engine-agnostic,不用动。

## 2. Engine Registry(`bridge/hands.yaml`)
一条 descriptor 装齐"以任意角色身份驱动该引擎"所需:`binary` · `config_dir_env`(per-role 定位,Model B 隔离根)· `profile_root` · `creds`(shared/per-engine)· `config`(kind+source+applied)· `invoke`(local/remote)· `permission_modes` · `routing` · `caveat`。
**加新 agentic 工具 = 加一条,填这几格。** 字段语义见 `bridge/hands.yaml` 顶部。

## 3. Role × Engine 绑定(谁用哪个引擎)
- 角色在 `roster.yaml` 的 `hand` 字段 = **默认引擎**(必须是 `bridge/hands.yaml` 的 key,如 `claude-code`);多引擎角色加 `engines: [claude-code, codex]`。
- 该引擎为该角色的**能力配置**来自引擎的 `config.source`(ADR 0036 后统一为 `capability/core/catalog.yaml`:plugin/marketplace/mcp/skill 都在这一张表;Codex 同走 roster + capability catalog),由 `install-team.sh` 写进 `profiles/<role>/<engine>/`。
- **cto = 脑侧,无 agent hand**(只用 Hermes `kanban`+`memory` toolset)。

## 4. Delegation Contract(L3 → L4 的统一调用标准)
不论哪个引擎、本地还是跨机,Hermes 角色把任务交给 agent hand **都走同一份契约**:
```
brief(入) ──▶ 选引擎 ──▶ dispatch ──▶ result(出) ──(全程)── L6 治理
```
- **brief(入)** = `{goal, acceptance(验收标准), workdir, role(身份), approval_mode, context_refs(memory/spec)}`。
  统一形态:= oh-my-hermes `implement-with-*` 的上下文交接,也 = kanban 卡 / chat-graph brief。
- **选引擎** = 角色默认引擎,或 `choose-engine` skill 路由(复杂多文件→CC;targeted→Codex;ops→Hermes 自己)。
- **dispatch** = 按引擎 descriptor 的 `invoke`:
  - 本地:`<config_dir_env>=profiles/<role>/<engine> <binary> <brief> --permission <mode>`。
  - 跨机:走远程手桥 MCP-over-HTTP(`docs/remote-hand-bridge.md`)。
  - 每引擎的适配细节由 `implement-with-<engine>` skill 承载(= 引擎适配器)。
- **result(出)** = 结构化 checkpoint `{status, result, created[], summary, issues[]}`(= kanban-worker 回执契约)。
- **L6 全程**:风险审批门已于 2026-07-28 整体拆除;现存约束 = 引擎自带 `approval_mode` + 结构性凭证隔离,**与引擎无关的业务门不再存在**(历史见 `../docs/research/hitl-governance.md`)。

## 5. 加一个新 agentic 工具(checklist)
1. `bridge/hands.yaml` 加一条 descriptor(binary/config_dir_env/config/invoke/permission/routing/caveat)。
2. 在 `bridge/hands.yaml` 的 `projection` 块填该引擎落点 + 后端(`projector: ruler|self`);资源仍来自统一的 `capability/core/catalog.yaml`(无需新建 per-engine 表)。
3. 写 `implement-with-<engine>` 适配 skill(承接 §4 dispatch)。
4. `choose-engine` 路由树加该引擎判据。
5. `install-team.sh` 给绑定该引擎的角色写 `profiles/<role>/<engine>/` config。
6. (跨机)远程手桥按 `invoke.remote` 暴露端点。

## 6. 与各层 / 各文件的关系
- **L3 角色**(profile=身份+autonomy)→ **选引擎** → **L4a agent hand 实例**(engine×role)→ 调 **L4b tool hand**。
- 本标准 = **L3→L4a 的接口**;`super-team-map.md` §4 的 L4a("per-role CC profile")是本抽象在 `engine=claude-code` 时的**特例**。
- 真相源:`roster.yaml`(角色元数据 + 引擎绑定 hand)· `bridge/hands.yaml`(引擎 descriptor,草案)· `plugins.yaml`(CC 配置)· `choose-engine`/`implement-with-*`(路由+适配,见 `reference/oh-my-hermes`)。
