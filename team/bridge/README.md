# team/bridge — external_bridge:OC 在原生 Hermes 上唯一的特殊 work(ADR 0016)

原生 Hermes 执行一张卡 = `_default_spawn` 起一个**自治 LLM worker**(独立进程、profile-scoped、单卡)。
OC 的**唯一增量**:让"**人驱动的外部 CC**"也能插进这同一套 worker 生命周期(claim/heartbeat/complete/run-id)。
**其余一切与原生对齐**(角色=profile、路由=decompose、技能=skill 库、评测=batch_runner)。
（进化评估:今天无原生路由优化器,暂用模型一次重写描述;darwinian 不适配,见 `docs/learning-routing-eval-evolution.md`。）

## 实际文件(运行时不在本目录,在 brain-mcp,因 import 耦合,勿移)
- `brain-mcp/bridge.py` — bridge worker:非 LLM 进程,替人驱动的 CC 撑住卡的原生 run,人 signal done→原生 complete。
- `hermes-patches/0001-kanban-handoff-worker.patch` — 给原生 `_default_spawn` 加一支:assignee ∈ handoff_roles
  或卡带 `external-bridge` skill → 起 bridge 而非 LLM worker;否则完全走原生。
- `team/scripts/gen-handoff-roles.py` — 从 roster(`hand≠none`)派生 `handoff_roles`(哪些角色走人驱动 bridge)。
- profile 标记:`gen-profiles.py` 给 `hand≠none` 的 profile 写 `external_bridge: true`(profile.yaml)。

## 判定原则(ADR 0016)
一张卡该不该走 bridge,**只看 assignee 角色是不是 external**(`hand≠none`)。是 → 人驱动 CC(bridge);
否 → 原生自治 LLM worker。**这是执行层唯一的 OC 侵入。**
