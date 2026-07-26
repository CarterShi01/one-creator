# B2 · project-ops/checkup.py 机械脊柱 —— 详细规格 + 实施计划

> **这份文档给谁**:一个**逐步照做、不做设计判断**的实现者。按 §8 顺序做,
> **只实现本文写死的东西**;遇到本文没规定的设计选择,**停下来回问,不要自己发明**。
>
> **权威源**:[ADR 0074](../adr/0074-project-governance-loop-project-learner-three-layer-mismatch.md) ·
> [`design/project-governance-loop.md`](../design/project-governance-loop.md) ·
> [`design/goal-attention-layer.md` §5 错配度](../design/goal-attention-layer.md)
>
> **实现落点**:`one-creator` repo。
>
> **前置**:B1 全绿(需要 goals.yaml 与 `.gen/projects.v1.json` 的 `goals` 键)。
> **S3/S4 的真数字被 B5 阻塞** —— 但本 brief 的 S3/S4 代码**照写**,只是在数据不可用时
> 走 §5.4 的诚实降级(输出 `available: false` + 原因),**绝不填假值**。

---

## 0. 三条不可破的法则

1. **零 LLM。** `checkup.py` 从头到尾不打任何模型。它只**测量**,不判断。
   判断归 `project-learner`(B3)。任何"要不要合并/该不该归档"的语义判断出现在本文件里 = 返工。
2. **纯派生器,不新建采集器。** 信号只能来自三处:①快照(`dumper/snapshot.py::build()`)
   ②声明层(`project/.gen/projects.v1.json` + `goal/core/goals.yaml`)③物化落点。
   **不许**新写任何数据抓取(不查 git、不 ping 服务、不读 kanban.db)。
3. **数据不可用 → 诚实降级,绝不填 0。** `available: false` + `reason` 是正确输出;
   `share: 0` 是**错误输出**(它会让 learner 开出错误的方子)。

---

## 1. ⚠️ 与 `team/team-ops/checkup.py` 的差异(实现前必读)

| | team 侧 | **project 侧(本文)** |
|---|---|---|
| 为什么自建采集 | 路由混淆矩阵**没有现成数据源**,必须 `score_native --repeat N` 打 LLM probe | **不需要** —— 信号已在快照九源里 |
| 是否打 LLM | ✅ 打(做测量) | ❌ **一次都不打** |
| 数据入口 | `materialize.api` 门 + `kanban_tools` | **快照 + `.gen` 派生视图** |
| 治理对象 | 一个名册(同质) | 一个组合(异质) |

> **实现纪律:不要打开 `team/team-ops/checkup.py` 照着抄结构。**
> 可以抄的只有两样:CLI 参数风格、退出码约定。
> 采集方式一旦抄过来,就造出了第二份口径,必然漂移。

---

## 2. 文件与 CLI

```
project/
└── project-ops/
    ├── checkup.py          ← 本 brief 的主体
    ├── sensors.py          ← S1-S4 各一个纯函数
    └── thresholds.yaml     ← 阈值配置(★不写死在代码里)
```

### 2.1 CLI 契约

```
python3 project/project-ops/checkup.py [OPTIONS]

OPTIONS:
  --goal <slug>        只看挂在该目标下的项目(闭集校验:必须在 goals.yaml 里)
  --project <slug>     只看该项目(闭集校验:必须在 .gen/projects.v1.json 里)
  --since <ISO-date>   观察窗起点(默认:今天往前 28 天)
  --no-snapshot        跳过 S3/S4(快照不可达也能跑,只出 S1+S2)
  --json               输出机器可读 JSON(默认输出人读文本)
  --selftest           离线自检:用 fixture 跑一遍全部传感器,不碰真数据
```

### 2.2 退出码

| 码 | 含义 |
|---|---|
| `0` | 体检完成(**有发现也算完成**) |
| `1` | 跑不通(声明层读不到 / 参数非法 / fixture 缺失) |
| `2` | 快照不可达且**未**加 `--no-snapshot`(区别于 1:这是环境问题不是错误) |

> 与 team 侧同约定:**"有发现"不是失败**。checkup 是传感器不是闸,红灯归 CI 的 validate。

### 2.3 参数校验(早失败)

| 参数 | 校验 | 失败行为 |
|---|---|---|
| `--goal` | 在 goals.yaml 闭集内 | 退出 1 + `未知目标 '<x>',闭集: [...]` |
| `--project` | 在 `.gen` 项目闭集内 | 退出 1 + `未知项目 '<x>'` |
| `--since` | `^\d{4}-\d{2}-\d{2}$` 且 ≤ 今天 | 退出 1 + `--since 格式应为 YYYY-MM-DD 且不得晚于今天` |

**slug 不做路径拼接** —— 它只用于过滤内存里的列表,不参与任何文件路径构造。
(这条是给 ADR 0075 的 `profile_ask` 打的地基:那条路上 slug 来自公网。)

---

## 3. 输出 JSON schema(`--json`)

```json
{
  "schema_version": 1,
  "generated_at": "2026-07-26T16:07:15+08:00",
  "window": { "since": "2026-06-28", "until": "2026-07-26", "days": 28 },
  "scope": { "goal": null, "project": null },
  "sensors": {
    "s1_declaration": { "available": true,  "reason": null, "findings": [] },
    "s2_drift":       { "available": true,  "reason": null, "findings": [] },
    "s3_runtime":     { "available": false, "reason": "看板未按项目切(B5 未落地)", "findings": [] },
    "s4_portfolio":   { "available": false, "reason": "依赖 s3 的卡动数据", "findings": [] }
  },
  "goals": [
    { "slug": "venture", "budget": 50, "actual_share": null, "mismatch": null,
      "level": null, "horizon": "2026-Q4", "horizon_expired": false }
  ],
  "projects": [
    { "slug": "one-creator", "goals": ["venture","learning"],
      "idle_days": null, "cost_share": null, "findings": ["S1-desc-placeholder"] }
  ],
  "summary": { "total": 0, "high": 0, "warn": 0, "info": 0 }
}
```

### 3.1 finding 条目结构(所有传感器共用)

```json
{
  "code": "S1-desc-placeholder",
  "level": "high|warn|info",
  "target": { "kind": "project|goal", "slug": "monge-ai" },
  "detail": "description 含 TODO(...) 占位",
  "evidence": { "field": "description", "value": "TODO(补描述)" }
}
```

**`code` 是稳定标识符**(learner 与阈值配置都按它引用),格式 `S<n>-<kebab>`。

---

## 4. 四层传感器 spec

### S1 · 声明健康(复用 `validate_projects.py`,不重写)

**实现方式**:import `validate_projects` 并调用它的检查函数,把它的告警**翻译**成 finding。
若该模块目前只有 `main()` 没有可复用函数 → **先把检查逻辑抽成函数**,`main()` 调它。
(这是允许的重构;**不允许**的是在 checkup 里复制一份检查逻辑。)

| code | level | 来源 | 含义 |
|---|---|---|---|
| `S1-desc-placeholder` | high | 既有 W6 | `description` 含 `TODO(...)` → **派发器看不见这个项目,活派不进来** |
| `S1-goal-orphan` | high | 新 E9 | 未挂任何 active 目标 |
| `S1-goal-unknown` | high | 新 E10 | 引用了不存在的目标 |
| `S1-budget-unbalanced` | warn | 新 W11 | active budget 之和 ∉ [95,105] |
| `S1-archived-running` | high | 新 E12 | 挂在已归档目标上 |
| `S1-undeclared-project` | warn | 既有 W8 | `hermes-home/projects/` 有、声明层无 |
| `S1-public-exposure` | info | 既有 W7 | 列出所有 public(单向门常在视野) |

> ⚠️ `S1-undeclared-project` 在 CI 环境因无 `hermes-home` 而跳过 —— 此时
> `s1_declaration.findings` 里**不出现**它,但要在 `reason` 里记 `"部分子检查跳过: hermes-home 不可达"`。

### S2 · 三层漂移(⚠️ 实施期更正:`--drift` **已经实现了**)

> **原规格说"ADR 0069 提了没实现" —— 那是错的。** 2026-07-27 实施时核实:
> `project/materialize/compile/apply.py` 已有 `drift()`(含判读规则与 selftest),
> 且已接进 doctor(`infra/system.yaml` 的 `project-declaration-drift`)。
> 设计文档 `project-declaration-layer.md` §阶段 5 写对了,是本 brief 写错了。

所以 S2 **不需要实现 `--drift`**,只需要给它加一个**结构化出口**:

| 改动 | 理由 |
|---|---|
| 抽出 `drift_findings()` 返回 `(findings, skipped, available, reason)` | S2 按 code 消费,**不解析文案**(文案会改,code 不会) |
| `drift(as_json=False)` 拿它渲染 CLI | doctor 按 rc 用,**行为一字不改** |
| 新增 `--drift --json` | 给 checkup 与未来的 bot 用 |
| `available` 单独一个字段 | **"查不了"与"查了没问题"必须能区分** —— 否则 checkup 会把"不知道"当成"全绿"报上去 |

同理,S1 也**不拷贝** `validate_projects` 的检查逻辑,而是把它的 `main()` 抽成
**带稳定 code 的 `check()`** —— 一份逻辑两个消费方(CI 渲染 + S1 传感器)。
验收时用 `grep` 证明没有复制(§9 B 组)。

比对方向:`project/core/<slug>.yaml`(声明)↔ 各手物化落点。

判读规则(design/project-declaration-layer §阶段 5 已定,照做):

| 情况 | 判 | code |
|---|---|---|
| 未物化 | **跳过** —— 按需物化 = 这只手不参与该项目,不是错 | — |
| 已接入但缺缓存(有 `local_workdir` 却无 `.oc/project.json`) | ❌ 红 | `S2-missing-cache` |
| 缓存 ≠ 声明 | ❌ 红,**点名具体字段** | `S2-field-drift` |
| 缓存读不了(损坏 / 权限) | ❌ 红 | `S2-cache-unreadable` |

`S2-field-drift` 的 `evidence` 必须给出 `{fields, declared, materialized}` 三元组。

| code | level |
|---|---|
| `S2-missing-cache` | high |
| `S2-field-drift` | high |
| `S2-cache-unreadable` | high |

### S3 · 运行态(⚠️ 被 B5 阻塞,代码照写)

数据源:`snapshot.boards`(B5 新增)· `snapshot.projects[].instances`。

> ⚠️ **实施期踩到的坑**:`instances` 住在**快照**的 `projects[]` 里,
> **不在声明层**。而 checkup 传给传感器的 `projects` 是从 `.gen` 读的**声明视图** ——
> 直接 `p.get("instances")` 永远是 `None`,而且**不报错**,只是静默地永远测不到死实例。
> 正确做法:按 slug 从 `snap["projects"]` 建索引再查。
> 这是 ADR-0069 三层分离在代码里的一次具体体现:**声明是慢变的身份,实例是运行态**。

| code | level | 判据 |
|---|---|---|
| `S3-idle` | warn | `idle_days > thresholds.idle_warn`(默认 30) |
| `S3-idle-long` | high | `idle_days > thresholds.idle_high`(默认 90) |
| `S3-instance-dead` | high | 有 `instances[].state == "dead"` |
| `S3-blocked-stale` | warn | `blocked` 卡数 > 0 且最老一张超过 `thresholds.blocked_days`(默认 14) |

`idle_days` 定义:`max(最后卡动日, 最后实例活动日, 最后 memory 写入日)` 距今天数。
三者全不可得 → `idle_days = null`,**不报 `S3-idle`**(不知道 ≠ 停滞)。

**降级条件**:`snapshot.work_pipeline.board` 为 null,或所有项目的 `rec.board != pipeline.board`
→ `available: false`,`reason: "看板未按项目切(B5 未落地),运行态信号不可信"`。

### S4 · 组合层(⚠️ 被 B5 阻塞,代码照写)

公式(design/goal-attention-layer §5,逐字实现):

```python
# ① 每项目权重
w(p) = α * norm(token_cost(p)) + β * norm(card_moves(p))
       α = 0.7, β = 0.3;norm = min-max 归一到 [0,1]

# ② 多对多均分:项目权重在它挂的 active 目标间均分
for p in projects:
    for g in active_goals(p):
        raw[g] += w(p) / len(active_goals(p))

# ③ 份额与错配
actual_share(g) = raw[g] / sum(raw.values()) * 100
mismatch(g)     = abs(actual_share(g) - budget(g))
```

| code | level | 判据 |
|---|---|---|
| `S4-mismatch-warn` | warn | `mismatch > thresholds.mismatch_warn`(默认 15) |
| `S4-mismatch-high` | high | `mismatch > thresholds.mismatch_high`(默认 30) |
| `S4-underinvested` | (同上 level) | `actual_share < budget` 时给 finding 加 `"direction": "under"` |
| `S4-overinvested` | (同上 level) | `actual_share > budget` 时 `"direction": "over"` |
| `S4-horizon-expired` | high | `horizon` 已过期 —— **不是"你做得不好",是"续/改配额/归档三选一"** |

**降级条件**:`snapshot.cost` 无 per-project 维度 → `available: false`,
`reason: "cost 未按项目聚合(B5 未落地)"`。
`S4-horizon-expired` **不依赖快照**(只看 goals.yaml + 今天),
故即使 S4 降级,它也**照常输出**,挂在 `s1_declaration` 下。

### 4.1 `thresholds.yaml`

```yaml
# project/project-ops/thresholds.yaml
# ⚠️ 第一版必然要么太吵要么太哑。跑 4-6 周后按实际噪声率调一次(ADR 0074 §五代价 3)。
version: 1
window_days: 28          # 小于 4 周会被单周波动主导
idle_warn: 30
idle_high: 90
blocked_days: 14
mismatch_warn: 15        # 15pt ≈ 一个小目标的整个配额
mismatch_high: 30        # 30pt = 配额与现实差了一半以上
weight_cost: 0.7         # α — 成本是最诚实的注意力代理
weight_cards: 0.3        # β
```

**阈值必须从这个文件读,不许写死在 .py 里。**

---

## 5. 数据获取

### 5.1 快照怎么拿

```python
# 优先:直接调 dumper 的 build()(私域内跑,零网络)
sys.path.insert(0, os.path.join(REPO, "dumper"))
import _bootstrap  # noqa
from snapshot import build
snap = build()
```

**不走 HTTP**、不读 bus 文件。checkup 跑在私域(cron 或被 learner 调用),`build()` 直接可用。

`build()` 抛异常或 import 失败 → S3/S4 降级(§5.4),**不退出**。

### 5.2 声明层怎么拿

```python
import json
gen = json.load(open("project/.gen/projects.v1.json", encoding="utf-8"))
projects, goals = gen["projects"], gen["goals"]
```

**只读 `.gen`,不读 `core/`**(与 `projects_registry` 同一条零依赖纪律)。
`.gen` 不存在或缺 `goals` 键 → 退出 1 + `请先跑 gen-projects-view.py(B1)`。

### 5.3 物化落点怎么拿

只经 `apply.py --drift --json`,**subprocess 调用**,不 import 它的内部函数。
理由:`apply.py` 有自己的手/路径解析逻辑,复制会漂。

### 5.4 诚实降级模板

```python
def _degrade(name, reason):
    return {"available": False, "reason": reason, "findings": []}
```

**绝不返回 `{"available": True, "findings": [], ...}` 来假装没问题**,
也**绝不**把不可得的数值填 0 —— `null` 是唯一正确的"不知道"。

---

## 6. 人读输出格式(默认,非 `--json`)

```
project 体检 · 窗口 2026-06-28 → 2026-07-26(28 天)· 作用域 全部

【S1 声明健康】 3 条
  ❌ high  monge-ai        description 含 TODO(...) 占位 —— 派发器看不见这个项目
  ⚠️ warn  (全局)          active budget 之和 = 70(应 ≈100)
  ℹ️ info  one-creator     exposure: public(单向门)

【S2 三层漂移】 全绿

【S3 运行态】 ⏭️ 不可用 —— 看板未按项目切(B5 未落地),运行态信号不可信

【S4 组合层】 ⏭️ 不可用 —— cost 未按项目聚合(B5 未落地)
  ❌ high  venture         horizon 2026-Q4 已过期 —— 续 / 改配额 / 归档,三选一

合计:high 2 · warn 1 · info 1
```

---

## 7. `--selftest`

用 fixture 跑一遍全部传感器,**不碰真数据**(CI 与裸 host 都能跑)。

```
project/project-ops/fixtures/
├── projects.v1.json     ← 6 个项目、3 个目标,刻意埋下每种 finding 各一条
├── snapshot.json        ← 一份精简快照(含 cost/pipeline/instances)
└── expected.json        ← 期望的 findings code 全集
```

`--selftest` 断言:实际产出的 `code` 集合 **== `expected.json` 的集合**(全等,不是包含)。

> 全等而非包含是刻意的:漏报和误报都要被抓到。

---

## 8. 实施顺序

| 步 | 做什么 | 验收 |
|---|---|---|
| 1 | `thresholds.yaml` + `sensors.py` 骨架 + CLI 参数与退出码 | §9 A |
| 2 | S1(抽 `validate_projects` 的检查为函数并复用) | §9 B |
| 3 | `apply.py --drift` 实现 + S2 | §9 C |
| 4 | S3 + S4 代码(含降级路径) | §9 D |
| 5 | fixture + `--selftest` | §9 E |

---

## 9. 验收

### A · CLI 与早失败

```bash
python3 project/project-ops/checkup.py --goal nonexistent; echo "rc=$?"
# 期望:rc=1,输出 "未知目标 'nonexistent',闭集: [venture, growth, learning]"

python3 project/project-ops/checkup.py --project ../../etc/passwd; echo "rc=$?"
# 期望:rc=1,"未知项目"(且**不得**出现任何文件系统错误 —— 证明 slug 没被拼进路径)

python3 project/project-ops/checkup.py --since 2099-01-01; echo "rc=$?"
# 期望:rc=1,"不得晚于今天"

python3 project/project-ops/checkup.py --no-snapshot --json | python3 -m json.tool > /dev/null; echo "rc=$?"
# 期望:rc=0,合法 JSON
```

### B · S1

```bash
python3 project/project-ops/checkup.py --json | python3 -c "
import json,sys; d=json.load(sys.stdin)
s1=d['sensors']['s1_declaration']
assert s1['available'], s1['reason']
print([f['code'] for f in s1['findings']])
"
```

**反例**:临时把 `monge-ai.yaml` 的 description 改成 `TODO(待补)`,
期望出现 `S1-desc-placeholder` 且 `level == "high"`;改回后消失。

**反重复验证**:

```bash
grep -rn "TODO(" project/project-ops/*.py
# 期望:0 行 —— 证明 S1 没有复制 validate_projects 的占位检测逻辑,是复用的
```

### C · S2

```bash
python3 project/materialize/compile/apply.py --drift --json | python3 -m json.tool
# 期望:合法 JSON;未物化的项目不出现在 findings 里(跳过,不是红)
```

**反例**:手动改一个 `.oc/project.json` 里的 `title`,
期望 `S2-field-drift` 且 `evidence` 含 `{field: "title", declared: ..., materialized: ...}`。

### D · S3/S4 的降级路径(**这条最重要**)

```bash
python3 project/project-ops/checkup.py --json | python3 -c "
import json,sys; d=json.load(sys.stdin)
for k in ('s3_runtime','s4_portfolio'):
    s=d['sensors'][k]
    if not s['available']:
        assert s['reason'], f'{k} 不可用却没给 reason'
        assert s['findings']==[], f'{k} 不可用却有 findings'
# 关键断言:不可用时数值必须是 null,不是 0
for g in d['goals']:
    if d['sensors']['s4_portfolio']['available'] is False:
        assert g['actual_share'] is None, 'S4 不可用时 actual_share 必须是 null,不是 0'
        assert g['mismatch'] is None
print('降级路径 OK')
"
```

**`horizon_expired` 必须在 S4 降级时照常工作**:

```bash
# 把某个 goal 的 horizon 改成 2020-Q1
python3 project/project-ops/checkup.py --json | grep -q "S4-horizon-expired" && echo "OK: 到期检测不依赖快照"
```

### E · selftest

```bash
python3 project/project-ops/checkup.py --selftest; echo "rc=$?"
# 期望:rc=0,输出 "✅ selftest: 12/12 code 全等"
```

**反例**:临时从 `expected.json` 删一条 code,期望 selftest 红并列出差集。

---

## 10. 明确不做

- ❌ 不打任何 LLM
- ❌ 不新建采集器(不查 git / 不 ping 服务 / 不直读 kanban.db)
- ❌ 不做语义判断(合并?归档?→ 那是 B3 的 learner)
- ❌ 不写建议台账(`.oc-suggestions.json` 归 B3)
- ❌ 不推飞书(归 B3 的 cron 哨兵)
- ❌ 不在数据不可得时填 0 或猜测值
- ❌ 不把阈值写死在 .py 里
- ❌ 不碰 `oc-cockpit`
