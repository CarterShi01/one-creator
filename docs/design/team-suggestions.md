---
doc: design
title: "团队定期治理体检 → 优化建议(team-builder 产 + webui 浮现)"
status: current
adrs: ["0019", "0025"]
last_reconciled: "2026-08-08"
---

# 团队定期治理体检环(team-suggestions)

> 场景(创始人定):**定期扫团队 → 评估 → 出优化建议**(skill 合并/下线、scope 调整、角色合并/sharpen/下线…),
> 全在 team-builder profile 下做,**并复用 webui Line-B 候选 skill 的同款配套**把建议浮到 Team 面板给创始人 review。
> 代码已落地、待 review,不上 master。

## 1. 论证:谁产 vs 谁浮现(纠正前一版的过度工程)

**前一版错在"产建议"那层**:写了 `recommend.py` —— 机械把 checkup 信号映射成建议。这是**把 LLM agent 该干的判断硬编码成 Python 规则**:既蠢(只能抓"描述一字不差"的重复,抓不到"research↔deep-research 语义重叠该合")又多余(team-builder 本就是会判断的自主 agent)。**→ `recommend.py` 删,team-builder 的 LLM 替它。**

**前端浮现那层是对的、该留**:webui Team「Health」视图显示建议卡 + 导航红点 + 「复制给 team-builder」按钮 —— 这是 Line-B 候选 skill 的同款配套,让创始人不进 chat 也能看见 + 一键处理。**→ 保留 `gen-portal-view._suggestions()` + `team.js` 渲染。**

**正确分工**:
```
team-builder(LLM 判断,产)  →  写台账 .oc-suggestions.json  →  gen-portal-view._suggestions()(读)  →  webui team.js(浮现)
   ▲ 不是 recommend.py 机械产                                        ▲ 前端配套,只读不判断
```

## 2. 立意:cron = 把"创始人整队形对话"pipeline 化

**本质**:创始人平时在 team-builder chat 座舱里,通过对话一步步整顿团队结构(整队形)——
盘现状 → 逐维度找问题 → 综合出整改。这个 cron 就是**把那个真实对话过程自动化**,
所以 workflow 的节点 = 对话的自然阶段,节点 prompt = 创始人那几句问话的"系统化"。

### 整队形的真实流程(workflow 据此设计)
| 阶段 | 创始人开口 | workflow 节点 |
|---|---|---|
| 盘现状 | "团队现在啥样?" | `survey` |
| 逐维体检 | "哪不对?"(挨个维度查)| `diagnose`(D1–D5)|
| 综合开方 | "那该改啥?按轻重缓急"| `prescribe` |

### 分哪些维度查(D1–D5,内嵌在 diagnose 节点)
| 维度 | 创始人问的话 | 用什么查 |
|---|---|---|
| **D1 完整性** | 缺人吗?有冗余/空转吗?| 缺口(`team_project_context` 看项目要干的活有没有人)+ 冗余(checkup usage 0派工 / resource 孤儿)|
| **D2 边界** | 谁和谁分不清?谁吸走别人的活?描述清楚吗?| `team_checkup("roster")` 快测;`roster-full` 才判稳定混淆/磁铁 |
| **D3 装备** | 该装的装了?重复 skill 该合?配得对?| `team_checkup("resource")`(重复/缺描述)+ 座位匹配判断 |
| **D4 编制/scope** | division 平衡吗?某项目 scope 膨胀吗?| division 分布 + checkup resource(scope 膨胀)|
| **D5 执行** | 手够吗?活派给对的手了?项目 squad 够用?| `team_hands()` + `team_project_context()` |

```
cron(周一 9:00)→ instantiate workflows/team-builder-checkup-weekly.yaml → kanban DAG
  ├─ [survey]    team-builder:roster + resources + hands + projects → 团队全景底图
  ├─ [diagnose]  team-builder:逐维 D1-D5 查问题(checkup/roster/hands/project_context)→ 诊断清单
  └─ [prescribe] team-builder:跨维度综合 + 排优先级 → 建议
                   ├─ (a) 写 .oc-suggestions.json + gen-portal-view → webui Team/Health 浮现
                   └─ (b) 写 notebook 报告 + lark 推飞书
```

**两个设计点(都是 prompt/配置,不是机械代码):**
- **① node pipeline**(`workflows/team-builder-checkup-weekly.yaml`):3 节点 `survey→diagnose→prescribe`,对齐整队形的真实流程,都 `role: team-builder`。
- **② 系统 prompt = 内嵌在三节点的 prompt 里**(workflow 自包含,**不改通用的 team-ops-lifecycle skill**):survey 盘现状;diagnose 逐维 D1–D5;prescribe 综合判断 + 只产建议不自改 + 写台账刷门户 + 报告飞书。治理逻辑随 workflow 走,不污染通用 playbook。

**前端配套(只读浮现,不产判断):**
- `gen-portal-view.py::_suggestions()`:读 team-builder 写的台账 → `portal.json` `suggestions[]` + `stats.pending_suggestions`。
- `team.js::_teamRenderHealth()`:Health 视图建议卡(优先级/标题/动作/理由/涉及)+「复制给 team-builder」按钮(复制 `handoff`)+ rail 红点。

## 3. 台账 schema(team-builder 写,前端读)

team-builder 在 prescribe 节点把建议写成 JSON 数组到 **`$HERMES_HOME/.oc-suggestions.json`**(规范路径,= gen-portal 读台账的同一路径)。
> ⚠️ 全链路测试踩过坑:写台账的路径必须**与读方同源、不可让 agent 自行拼**——首测时给的是 glob 片段,team-builder 改写后写进了 `$HERMES_HOME/home/` 子目录,gen-portal 读不到 → portal 0 条。已统一锚到 `$HERMES_HOME`(prescribe 节点 + `gen-portal-view._suggestions()` 都先认 `HERMES_HOME`)。
```json
{
  "id": "sug-01",
  "type": "merge|disable|sharpen|scope|describe|…",   // 建议动作
  "priority": "high|medium|low",
  "title": "research 和 deep-research 语义重叠,建议合并",
  "targets": ["research", "deep-research"],
  "reason": "<team-builder 的判断:为什么>",
  "handoff": "<复制给 team-builder 处理这条的指令>"
}
```

## 4. 诊断维度 → 建议 type(prescribe 节点产;对应 §2 的 D1–D5)

| 诊断到的问题(D1–D5)| 怎么判(LLM,不是字面规则)| 建议 `type` |
|---|---|---|
| skill/资源 语义重叠(D3)| 读两个 `does` 判**是不是同一件事** | `merge` |
| 孤儿 + 0 派工 + 无价值(D1)| 真没用上 vs 还没启用 | `disable` |
| 某项目 scope 膨胀 / labels 过窄宽(D4)| 编制是否合理 | `scope` |
| 角色稳定混淆 / 磁铁(D2)| 结构债 → 先合并/重切,sharpen 次选 | `merge` |
| 角色描述 空/薄(D2)| 空必补;薄先看是否该合并 | `describe`/`sharpen` |
| 项目缺人(D1)/ 手覆盖缺(D5)| 项目要干的活没人能干 / 缺某类手 | `add` |

prescribe 节点【综合】纪律:同一根因合一条(别把一个磁铁拆 5 条)· 真结构债=high,噪声(单轮混淆/纯措辞)=低或忽略 · 按"影响 × 紧迫"排序。

## 5. 改了什么

| 文件 | 改动 | 性质 |
|---|---|---|
| `workflows/team-builder-checkup-weekly.yaml` | 新:3 节点 workflow(survey→diagnose→prescribe),**治理系统 prompt 内嵌在 survey/diagnose/prescribe 三节点** | node pipeline + 系统 prompt(核心)|
| `team/materialize/compile/views/gen-portal-view.py` | +`_suggestions()`(读台账)+ portal `suggestions[]`;`_candidates`/`_suggestions` 改经 oc_paths(见 §8)| 前端数据(只读)|
| `vendor/hermes-webui/static/team.js` | Health 建议卡 + 红点 + `_teamSuggestCopy` | 前端浮现 |
| `team/materialize/state/oc_paths.py` | 新:OC 母项目台账规范路径单一真相源(见 §8)| glue |
| `brain-mcp/offline/sourcing/oc-reflux-reflect.py` · `promote-learned.py` · `e2e/cases/learn-lines.sh` | 候选台账一并经 oc_paths 收敛(见 §8)| glue |
| `docs/design/team-suggestions.md` | 本文 | — |

**没碰**:brain-mcp(0)· 团队核心真相源 roster/resources/roles/bridge(0)· **通用 `team-ops-lifecycle.md` skill(0,治理 prompt 内嵌 workflow 节点,不污染通用 playbook)**· **没有 `recommend.py`**(机械生成器删,team-builder 的 LLM 替)。

## 8. OC 母项目状态收敛到 `projects/one-creator/`(根目录去污染)

**问题**:OC 把自己的元工作台账(`.oc-candidates.json` 学习候选、`.oc-suggestions.json` 整队形建议)写在 `$HERMES_HOME/` **全局根**,污染了全局层 —— 全局根应只放 Hermes 原生、跨所有项目通用的状态(USER/MEMORY/sessions/config…)。

**收敛**:one-creator 是「母项目」,这些是**项目层**状态,落到 Hermes 原生的 per-project home **`$HERMES_HOME/projects/one-creator/`**(该目录已存在,含 project.yaml/squad.yaml/memory.md)。对齐 CLAUDE.md「全局层 vs 项目层,冲突项目层优先」。

**单一真相源 `team/materialize/state/oc_paths.py`**:读写四方(reflux-reflect 写候选 · promote-learned 读删候选 · gen-portal 读两台账 · 整队形 workflow 写建议)都经它解析路径,**任何一方自拼路径 = 漂移**(= §3 那个写错层 bug 的根因)。顺手统一了 `_candidates`/`_suggestions` 此前不一致的 `HERMES_HOME` 解析。

> **放对了、不在本次收敛范围**:`<repo>/.oc-project`、`<repo>/.oc-skills`(每项目标记,本就在各项目 repo)· `~/.claude/.oc-squad`、`~/.oc-gate-*` 等(手侧本地缓存,在手自己的 $HOME)。

**Deploy 一次性迁移**(合并部署时跑一行,把存量候选搬到新位置;之后 reflux 自动写新位置):
```bash
H="$HERMES_HOME"; [ -f "$H/.oc-candidates.json" ] && mkdir -p "$H/projects/one-creator" && \
  git -C "$H" mv .oc-candidates.json projects/one-creator/.oc-candidates.json 2>/dev/null || \
  mv "$H/.oc-candidates.json" "$H/projects/one-creator/.oc-candidates.json"
```
> ⚠️ 未部署前**别提前搬** live `.oc-candidates.json`:线上仍跑旧码(读根),搬了 webui 候选红点会暂时归零,直到部署新码。
> cruft 已清:`config.yaml.bak-handoff-v2` / `config.yaml.bak-oc-inbound-*`(一次性手动备份)+ `.oc-learned.jsonl`(全仓无写它的代码=遗留),备份后删。

## 6. 定期触发 + 处理闭环

注册 cron(HITL,创始人跑):
```bash
hermes cron create --schedule "0 9 * * 1" --no-agent \
  --script "python3 /one-creator/workflows/scripts/workflow.py instantiate /one-creator/workflows/team-builder-checkup-weekly.yaml"
```
处理:创始人读飞书报告 / 看 webui Team「Health」红点 → 点某条「复制给 team-builder」→ 去 team-builder chat 粘贴 → team-builder 走 §5→§7(`team_apply`;push 由创始人在宿主做 —— 容器无 push 凭证)。

## 7. 与 Line-B 学习的关系(同款配套,不同产法)

| | Line-B 学习 | 本设计(治理体检)|
|---|---|---|
| 产物 | 候选 skill | 优化建议 |
| **谁产** | 机器自学(reflux 脚本聚合 deposit)| **team-builder LLM 判断**(非脚本)|
| 台账 | `.oc-candidates.json` | `.oc-suggestions.json` |
| webui 浮现 | portal.json `candidates[]` + 红点 + promote | portal.json `suggestions[]` + 红点 +「复制给 team-builder」|

→ **前端配套同款复用**(都是 portal + Health 视图 + 红点);**产法不同**:学习候选来自跨会话 deposit 需脚本聚合,治理建议该交 team-builder 的脑判断、不该硬编码。
