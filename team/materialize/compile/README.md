# team/bridge — 外部执行层:OC 接外部执行器/手的所有粘合(ADR 0016)

> **本目录 = 执行器关注点的家**,三块:
> - `hands.yaml` / `plugins.yaml` — 引擎注册表 + CC 插件来源(声明)。
> - `cc/`(`codex/` 将来)— 某个执行器的**工作模式投影**(`/do` `/next` · hooks · tool-policy;←原 `team/harness/cc`)。详见 `cc/README.md`。
> - `bridge.py`(实体在 brain-mcp)+ 下文 = **external_bridge**:让人驱动的外部 CC 插进原生 worker 生命周期。
>
> ⚠️ 这里只管"**怎么接执行器**";组队**方法论**(seat-validator/模式/team-architect)在 `team/team-ops/`。

## external_bridge(本目录核心)

原生 Hermes 执行一张卡 = `_default_spawn` 起一个**自治 LLM worker**(独立进程、profile-scoped、单卡)。
OC 的**唯一增量**:让"**人驱动的外部 CC**"也能插进这同一套 worker 生命周期(claim/heartbeat/complete/run-id)。
**其余一切与原生对齐**(角色=profile、路由=decompose、技能=skill 库、评测=batch_runner)。
（进化评估:今天无原生路由优化器,暂用模型一次重写描述;darwinian 不适配,见 `docs/research/learning-routing-eval-evolution.md`。）

## 实际文件(运行时不在本目录,在 brain-mcp,因 import 耦合,勿移)
- `brain-mcp/bridge.py` — bridge worker:非 LLM 进程,替人驱动的 CC 撑住卡的原生 run,人 signal done→原生 complete。
- `infra/build/patches/0001-kanban-handoff-worker.patch` — 给原生 `_default_spawn` 加一支:assignee ∈ handoff_roles
  或卡带 `external-bridge` skill → 起 bridge 而非 LLM worker;否则完全走原生。
- `team/scripts/gen-handoff-roles.py` — 从 roster(`hand≠none`)派生 `handoff_roles`(哪些角色走人驱动 bridge)。
- profile 标记:`gen-profiles.py` 给 `hand≠none` 的 profile 写 `external_bridge: true`(profile.yaml)。

## 判定原则(ADR 0016)
一张卡该不该走 bridge,**只看 assignee 角色是不是 external**(`hand≠none`)。是 → 人驱动 CC(bridge);
否 → 原生自治 LLM worker。**这是执行层唯一的 OC 侵入。**
