# Team resource drafts: 统一候选、审批、晋级

> **状态:设计草案,未落地。** 本文描述的是**提议中的**形态,不是系统现状。
> 系统现状见 [`docs/design/`](../design/README.md);本文落地后其终态描述并入对应枝干章节,本文即废。
>
> **2026-11-04 收口：** Team draft 及其 decide/apply 治理继续成立；Session、Agent 历史和后台来源消费统一由
> [`Agent Source Reconciliation`](agent-source-reconciliation-terminal-spec-and-plan.md) 负责。`/learn` 只作
> 迁移期 preset，终态入口是自然语言“更新到 OC”。本文不再定义独立的 Session 读取或 Coverage 语义。

---

> 📌 **命名换算(ADR 0099,2026-08-08)**:本章旧称的统一资源注册表 `resources.yaml` 已从 team 搬出、升级为**全局能力目录** `team/core/catalog.yaml`(122 条);schema 同步为 `team/core/catalog.schema.json`。语义一字未改 —— Team 从此只留 role/profile/binding。

> **关系**(2026-08-06 建):部分取代 [`learning-lines.md`](learning-lines.md) ——
> 那一章的「`/learn` 人工确认后直入资源中心」被本章的 draft-first 队列收编。
> 相邻章节:[`team-suggestions.md`](team-suggestions.md) · [`learning-loop.md`](learning-loop.md) ·
> [`team-roster.md`](team-roster.md) · [`team-meta-model.md`](team-meta-model.md)。

# Team Resource Drafts

## 1. 背景

现有 team 演化有三类入口,但没有统一成同一个人的待决面:

- `/learn` 是人工策展入口,当前默认直接调用 `learn-skill.py` 写资源中心。
- Line-B 自动学习先写候选 skill,再靠旧 webui/CLI 晋级。
- cockpit/declare 路径已经能直接改 `team/core/catalog.yaml` / `roster.yaml`,但这会绕过“先 draft、后审批”的产品心智。

这三类入口的正确抽象不是“skill promote”,而是:

> 任何会改变 team as-code 真相源的动作,都先生成一个结构化 `team_resource_draft`;人从 `/next` 或 `oc-cockpit` 审批;审批后才由确定性 apply 写真相源。

## 2. 目标

- Reconciliation 可以把已授权、已覆盖的 Session evidence 编译成 Team 资源变更 draft。
- `/next` 是统一 HITL 收件箱:学习候选、团队治理建议、装备变更、角色调整都在这里成为待决项。
- `oc-cockpit` 是同一批 draft 的图形 review 面:看 diff、看影响、批准、驳回、改范围。
- 资源中心仍是 `team/core/*` 的唯一真相源;draft 不是资源中心。
- apply 仍走受控写入口,不允许 UI 或 agent 直接手改 YAML。

## 3. 资源层级

Team 不是只有 skill。draft 必须覆盖下列层级。

| 层级 | 资源对象 | 真相源 | 典型变更 | 审批重点 |
|---|---|---|---|---|
| L0 资源注册 | `skill` / `mcp` / `cc-plugin` | `team/core/catalog.yaml` | 新增、改描述、改 labels、下线 | 是否该成为业务经验;scope 是否过宽;kind payload 是否安全 |
| L1 资源本体 | 自建 skill | `team/core/skills/*.md` | 新增/改正文 | 触发条件、边界、是否泄漏实现细节、是否可移植 |
| L2 角色声明 | role metadata | `team/core/roster.yaml` | 新增角色、改 description/model/labels、下线角色 | 路由边界是否清楚;是否与既有角色重叠 |
| L3 角色人格 | role SOUL | `team/core/roles/<role>.md` | 新增/改角色身份文件 | 是否与 roster description 同源;是否引入越权行为 |
| L4 绑定关系 | `role.bind` / `roster.bindings` | `team/core/roster.yaml` | 给角色或 selector 绑定/移除资源 | 影响范围;是否需要 allow-list;是否污染错误 hand/project |
| L5 外部来源 | reference/source/provenance | `team/reference/*`、`metadata.provenance` | 引入外部 skill/plugin/mcp 来源 | 许可、安全、维护性、是否只是学习源而非运行件 |
| L6 派生视图 | portal/roster | `team/.gen/*` | 由 Team ops 生成 | 不手写;只用于 review diff 和影响面 |

Command、hook 或 target lifecycle 的变更属于 Distribution，不伪装成 Team Resource draft。

注意:

- `toolset` / `cli` 已从资源注册表移出,属于引擎原生底座,不作为 `team_resource_draft` 的资源 kind。
- `project` / `goal` / `area` 不属于 team resource,但可以复用同一套 draft/review 机制;本文只定义 team 侧。

## 4. Draft 类型

`team_resource_draft.kind` 表达业务语义,不是文件路径。

| kind | 含义 | 可能触达层级 |
|---|---|---|
| `skill_candidate` | 新增或更新一个 team skill | L0 + L1 + L4 |
| `mcp_candidate` | 注册或调整 MCP server | L0 + L4 |
| `plugin_candidate` | 注册或调整 Claude Code plugin | L0 + L4 |
| `command_candidate` | 新增或调整手命令 | L0 + L1 |
| `hook_candidate` | 新增或调整手侧 hook/ambient 指令 | L0 + L1 |
| `role_candidate` | 新增/拆分/合并/调整角色 | L2 + L3 + L4 |
| `binding_change` | 只调整资源绑定关系 | L4 |
| `scope_change` | 只调整 labels / selector scope | L0 / L2 / L4 |
| `retirement_candidate` | 下线或合并资源/角色 | L0 / L1 / L2 / L3 / L4 |
| `team_suggestion` | team-builder 产出的治理建议,尚未展开成可 apply patch | 任意 |

`team_suggestion` 是上游诊断项;一旦准备落地,应转成一个或多个具体 draft。

## 5. Draft Schema

最小结构:

```json
{
  "draft_id": "trd_20260806_xxxxxxxx",
  "kind": "skill_candidate",
  "title": "沉淀 do/next 人工操作准则",
  "status": "pending",
  "source": "learn_session|reflux_reflect|team_builder|do_planning|cockpit|manual",
  "created_at": "2026-08-06T12:00:00+08:00",
  "created_by": "codex|claude-code|hermes|cockpit|founder",
  "project": "one-creator",
  "role": "team-builder",
  "reason": "为什么需要这次 team 资源变更",
  "effect": "批准后会改变哪些角色/手/项目的行为",
  "targets": [
    {
      "layer": "resource_registry",
      "path": "team/core/catalog.yaml",
      "object_ref": "resource://skill/do-next-manual-flow"
    }
  ],
  "patches": [
    {
      "path": "team/core/catalog.yaml",
      "mode": "upsert_entry",
      "anchor": "resources",
      "object_key": "do-next-manual-flow",
      "content": "labels:\\n  kind: skill\\n  hand: '*'\\n  project: '*'\\n  division: meta\\ndescription: ...\\n"
    }
  ],
  "artifacts": [
    {
      "path": "team/core/skills/do-next-manual-flow.md",
      "content": "---\\ndescription: ...\\n---\\n..."
    }
  ],
  "bindings": [
    {
      "op": "add",
      "target": "role://team-builder",
      "give": {"skill": "do-next-manual-flow"}
    }
  ],
  "checks": [
    {
      "name": "validate_roster",
      "status": "not_run"
    }
  ],
  "review": {
    "question": "是否晋级这项团队资源变更?",
    "options": [
      {"id": "approve", "label": "批准晋级", "effect": "apply patches, run checks, refresh generated views"},
      {"id": "revise", "label": "要求修改", "effect": "keep pending with reviewer note"},
      {"id": "dismiss", "label": "驳回", "effect": "mark dismissed; do not apply"}
    ],
    "recommended": "approve"
  },
  "decision": null
}
```

状态机:

```text
pending -> approved -> applying -> applied
pending -> revision_requested -> pending
pending -> dismissed
applying -> failed
failed -> pending | dismissed
```

## 6. Apply 规则

所有 draft apply 必须满足:

- 对 `team/core/catalog.yaml` / `roster.yaml` 的条目 upsert 走保注释文本手术,不能 `safe_dump` 整文件。
- 写资源中心统一经过后端 apply primitive,不能让 cockpit 直接写 repo 文件。
- skill 晋级仍复用 `learn-skill.py`,保留 metadata、ack、安全闸与用量漏斗。
- role/resource/binding 变更走 `_apply_team` 同等级能力,但必须从 draft approval 触发,不能由普通 cockpit intent 直接触发。
- 每次 apply 后跑 `validate_roster.py`;失败必须整文件回滚,draft 进入 `failed` 并保留错误。
- 有 L1 artifact 的 draft 要先写本体,再写 registry/binding;失败回滚全部 touched files。
- 需要外部安装、联网、凭证、迁移、扩大 MCP allow-list 的 draft,必须额外生成 `approval` HITL 子项,不能在 apply 中静默执行。

## 7. Reconciliation 到 Team draft

这条线路的核心不是“写一条 skill”,而是:

> 把指定 Scope 内的 Session evidence 编译成一个可审查的 Team 资源变更 draft。

默认流程:

1. Reconciliation Source Adapter 按 Scope/Coverage 读取 evidence，不由 Team 重读 Session。
2. target compiler 判断资源层级:可能是 skill、command、role 边界、binding、MCP allow-list 或 hook 提醒,
   不默认 skill。
3. 生成一个或多个 draft operation，但默认只推荐最小必要集合并冻结 exact plan digest。
4. 用户看到为什么、影响哪些角色、会改哪些声明、风险是什么。
5. 用户确认后创建 draft ledger；Reconciliation 只保存 owner receipt，不写真相源。
6. 用户批准 draft 时仍走 Team 自有 decide/apply；成功 receipt 返回 Reconciliation 后才提交 Coverage。

迁移 release 中 `/learn` 只是 `current session + Team target` preset；终态删除别名。用户无需理解
`promote-learned.py`、Team 声明路径或 Reconciliation 内部 saga。

## 8. `/next` 新语义

`/next` 不领取“学习任务”,而是展示人的待决项:

- 待批准的 `team_resource_draft`。
- runner/subagent 上浮的 HITL decision。
- workitem/card acceptance。
- takeover/打回/澄清。

对 team draft,`/next` 应显示:

- 标题与资源类型。
- 来源: Reconciliation / 固定 reviewed taskset optimizer / team-builder checkup / cockpit。
- 影响:新增或改变哪些角色、资源、绑定、hand/project scope。
- 建议动作:批准、要求修改、驳回。
- apply 后会跑哪些校验。

`/next` 和 `oc-cockpit` 调同一组后端 action;只是入口不同。

当前接线(2026-08-13):`/next` 在只读 inbox 阶段分别调用 `team_draft_list` 读取
`pending` 与 `failed`,只消费有界摘要;聚焦后才 `team_draft_get`。批准时先落
`approval_prepare(source=command:/next)`,再把回执传给 `team_draft_decide(approve)`;
返修/驳回也只改同一条 draft。Draft 不转成 WorkItem/Card,runner 不消费,
`team_draft_apply` 只留作后端/兜底能力,不是 `/next` 正常路径。

## 9. `oc-cockpit` Review 面

cockpit 应新增或扩展 Team 面:

- `候选/晋级` lens:展示所有 `pending` / `failed` draft。
- Draft detail:结构化字段、文件级 patch、生成后的 portal impact、近似重复资源、消费者影响。
- 操作:批准晋级、要求修改、驳回、修改 scope、拆成多条 draft。
- 审计:显示 created_by/source/decision/applied_at/check results。

cockpit 的原则:

- cockpit 是 review surface,不是写 YAML 的地方。
- cockpit 按钮调用 brain-mcp draft action。
- 对公网入口,默认只能 create draft;apply 需要 founder/private principal 或显式权限。

## 10. 与现有候选/建议台账的关系

短期兼容:

- `.oc-candidates.json` 中的旧 skill candidate 在读时适配成 `team_resource_draft(kind=skill_candidate)`。
- `.oc-suggestions.json` 中的 team suggestion 在读时适配成 `team_resource_draft(kind=team_suggestion)`。
- 旧 `promote_cmd` 只作为兼容提示;新 UI 不复制命令,而是调用 draft approval action。

中期收敛:

- 新增统一台账: `projects/one-creator/.oc-team-drafts.json`。
- 旧 `.oc-candidates.json` / `.oc-suggestions.json` 可继续作为 producer-local cache,但 cockpit 和 `/next` 只读统一 draft projection。
- `gen-portal-view.py` 输出 `drafts[]` 与 `stats.pending_drafts`,并保留旧 `candidates[]` / `suggestions[]` 一段过渡期。

## 11. 后端工具面

建议新增 brain-mcp 工具:

| 工具 | 用途 |
|---|---|
| `team_draft_create` | 创建 draft;供 Reconciliation target compiler、team-builder、cockpit 使用 |
| `team_draft_list` | 列待决 draft;供 `/next`、cockpit 使用 |
| `team_draft_get` | 取详情、patch、影响面 |
| `team_draft_update` | 修改 scope、title、reason、patch content 或 review note |
| `team_draft_decide` | approve / revise / dismiss |
| `team_draft_apply` | 只允许由 approve 后触发;执行确定性 apply 与校验 |

可以把 `team_draft_decide(approve)` 设计为同步调用 apply,也可以先标 approved 再异步 apply。第一版建议同步,失败直接把错误回到 draft,用户体验更清楚。

## 12. 迁移步骤

1. 文档层:把 `learning-lines.md` 的 Line A 从“直入资源中心”改为“默认生成 draft,批准后晋级”。
2. 数据层:新增 `team_drafts` ledger 与旧 candidates/suggestions adapter。
3. MCP 层:新增 `team_draft_*` 工具;保留 `learn_deposit` 不变。
4. 接入层:Reconciliation Team target compiler 判断资源层级并创建 draft；`/learn` 暂时只转发 preset。
5. `/next`:把 `pending team_resource_draft` 放进人的待决项。
6. cockpit:Team 面新增候选/晋级 lens,按钮打到 `team_draft_decide/apply`。
7. 收口:将 cockpit/panel 现有 team direct apply 降级为 create draft;只有私域受控 principal 可直接 apply。

## 13. 不变式

- 任何 LLM 只能产 draft,不能自己晋级 team 真相源。
- 所有 team 真相源写入都必须可 diff、可校验、可回滚。
- Draft 必须表达影响面,不能只有“blocked reason”文本。
- 同一条 draft 只能有一个最终 decision。
- `/next` 与 cockpit 等价:同一条 draft 在任一入口批准,另一入口应立即消失或显示已处理。
- 资源本体和资源注册必须同生共死:不能有孤儿 `team/core/skills/*.md` draft applied 了但 `team/core/catalog.yaml` 没有登记,反之亦然。
