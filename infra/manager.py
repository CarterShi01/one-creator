"""Infra 域的**操作接口**(ADR 0103)—— 同时是 `infra-manager` profile 的定义。

取代 `infra/domain.yaml` 的 `truth`/`refs`/`manager` 那几段(它们现在由本类反射派生)。

## ⚠️ 零 mutation 不变;读面从「零」变成「**恰好一个**」(ADR 0114)

    mutations: []             ADR 0104 裁定:写靠 profile 直编 as-code,刻意无契约 —— **不变**
    @compile infra_query      ★ 唯一的 agent 面

原先这里写着"别因为它看起来空就往里加查询工具……真要加,按清单 §5 单独一个
「补齐」commit + 出处"。**出处 = [ADR-0114](../docs/adr/0114-reflection-mode-per-domain.md)**,
本文件的改动就是那个补齐 commit。

### 为什么是**一个** `@compile` 而不是 N 个 `@read`

ADR 0114 的判据:**有写口 ⇒ 反射成 typed 工具**(强类型保障值钱);
**零写口 + 图结构 + 类型多 ⇒ 反射成一个 query + 可查询的 ontology 元数据**
(常驻成本值钱)。infra 三条全中:

  · `mutations` 恒为空 ⇒ typed 工具最大的价值(写路径的强类型保障)对它等于零
  · 价值 ~100% 在**边**上("core-host 挂了炸什么"是四跳遍历,不可能为每种问题预写一个方法)
  · 类型还在长(节点三类 + 断言 + 规程,外加 17 个功能槽)

⇒ **加一个节点类型,常驻 +0。** 若按 N 个 `@read` 反射,infra 一个域就能把 L1 挤爆,
而 `citizen-object-model.md` §10.10 立的「常驻 = O(域数)」会在域**内部**退化成 O(类型数)。

**明确不推广**:另外六个公民高频且有写路径,typed 工具在那里是对的。

## 读走哪里

`infra/api.py` 仍是 `public_read_boundary`:它做的是**跨三张表 + team 引擎闭集**的
合成与校验(`resolve()` / `resources()` / `validation_errors()`),
那不是单个公民说得清的事。见 `infra/model.py` 末段。
"""
from domain import CitizenError, Manager, compile
from . import api
from .model import Component, Expectation, Hand, Machine, Procedure


def _overview(edges):
    """这个域有什么 —— L1 的自描述(名词与边,不是动词清单)。"""
    counts, rels = {}, {}
    for scheme, cls in (("machine", Machine), ("hand", Hand), ("infra", Component)):
        counts[cls.__name__] = {"scheme": scheme, "count": len(cls.rows())}
    counts[Expectation.__name__] = {"scheme": None, "count": len(Expectation.rows())}
    for edge in edges:
        rels[edge["rel"]] = rels.get(edge["rel"], 0) + 1
    return {
        "types": counts,
        "edges": rels,
        "procedures": [{"name": p["name"], "title": p["title"],
                        "subject_hint": p["subject_hint"]} for p in api.procedures()],
        "how_to": {
            "遍历": "infra_query(start='machine://core-host')",
            "怎么做": "infra_query(goal='onboard-http-mcp', subject='<短名>')",
        },
        # 图上现存的问题 —— 与"有什么"同框给出,省一次往返。
        "findings": api.graph_findings(),
    }


def _traverse(edges, start, follow, depth, direction):
    """从 `start` 沿边走 `depth` 跳。**方向必须显式,不许混。**

    ⚠️ **别改成双向。** 实测:`lark-mcp` 双向走 2 跳会经 `runs_on` 撞进
    `core-host` 这个 hub,再从 hub 反弹到全部 43 个对象 —— 答案变成"整个系统",
    等于没答。方向一混,任何两点都在 2 跳内连通,遍历就失去意义。

    两个方向对应两个**不同的问题**,各自单向:

        impact  谁指向我 → **"我挂了炸什么"**(默认;这是问得最多的那个)
        needs   我指向谁 → **"我要能工作,需要什么在"**
    """
    wanted = set(follow) if follow else None
    seen, frontier, hops = {start}, [start], []
    for _ in range(max(1, int(depth))):
        nxt = []
        for edge in edges:
            if wanted and edge["rel"] not in wanted:
                continue
            here, there = ((edge["dst"], edge["src"]) if direction == "impact"
                           else (edge["src"], edge["dst"]))
            if here in frontier and there not in seen:
                seen.add(there)
                nxt.append(there)
                hops.append({"from": here, "rel": edge["rel"], "to": there,
                             "via": edge["via"]})
        if not nxt:
            break
        frontier = nxt
    return {"start": start, "direction": direction, "depth": depth,
            "follow": follow or "全部",
            "reached": sorted(seen - {start}), "hops": hops}


class InfraManager(Manager, owns=[Machine, Hand, Component, Expectation, Procedure],
                   profile="infra-manager", domain="infra",
                   manifest={
                       "title": "Infra",
                       "summary": ("Machine、Hand 与 Component 的基础设施 as-code 声明域。"),
                       "truth_kind": "declaration-yaml",
                       "public_read_boundary": "infra/api.py",
                       "api_bindings": ["brain-mcp/app/infra_api.py"],
                       "mutation_api_binding": "brain-mcp/app/infra_api.py",
                       "hand": "hermes",
                       "skills": ["infra-ops-lifecycle"],
                       # ★ `mutate` 已按 ADR 0104 删除 —— 全仓唯一一处
                       #   「声称 mutate 却零契约」的离群值,那是说了假话。
                       "manager_note": (
                           "本域的写 = infra-manager profile 直编 as-code YAML,"
                           "刻意无 typed mutation(ADR 0104)。审计边界是 git commit"
                           "(带 author 与 diff),不是 mutation_contract;approval 边界是"
                           " commit review + ops.validate + CI。故 mutations 恒为空、"
                           "tasks 不含 mutate —— 这是被声明的选择,不是遗漏。"
                           "重开此裁决的三条判据见 ADR 0104 末节。"),
                       "ops": {
                           "validate": ["python3 infra/infra-ops/validate.py"],
                           "checkup": ["python3 infra/infra-ops/doctor.py"],
                           "materialize": ["python3 infra/infra-ops/gen-system-view.py"],
                           "activate": ["bash infra/infra-ops/up.sh"],
                       },
                       "profile_ask": {"enabled": True, "tasks": ["manage"]},
                       # `@compile` 不改 truth ⇒ 进不了反射出的 `mutations[]`,
                       # 但它**确实在手面上**。不给这一格,manifest 就会说
                       # "infra 有零个工具" —— 那是撒谎,而且是本域此前唯一的实话
                       # 变成假话的那一刻。同 workitem 的 `workitem_get/list`。
                       "extra_l3_tools": ["infra_query"],
                   }):
    """OC 的基础设施声明域:节点、执行席位、机制/硬件/账号,以及它们之间的边。

    【交付物】声明变更 + `infra-ops/validate.py` 的校验报告 + 图查询/规程差集
    【不做】typed mutation(ADR 0104 刻意不建)/ 碰运行态 / 改 Docker 构建物
    """

    # ── @compile ─────────────────────────────────────────────────────────
    @compile()
    def infra_query(self, start: str | None = None, direction: str | None = None,
                    follow: list | None = None, depth: int | None = None,
                    goal: Procedure | None = None, subject: str | None = None) -> dict:
        """查基建图,或算一件事还差什么。**infra 唯一的工具**(ADR 0114)。

        三种用法,按参数自动分派:

          1. **不给参数** → 类型图 + 边清单 + 规程清单 + 现存问题(这个域有什么)
          2. `start` → 从一个对象沿边遍历
             `direction="impact"`(默认)谁指向我 → **"我挂了炸什么"**
             `direction="needs"`          我指向谁 → **"我要能工作,需要什么在"**
             例:`start="machine://core-host"` → 挂了会炸的 43 个对象
          3. `goal` + `subject` → **「我要做这件事,现在差什么」**
             例:`goal="onboard-http-mcp", subject="xiaohongshu"`
             返回缺口逐条 + 每条的理由 + **可照抄的已完成实例** + 硬门

        `start` 形如 `machine://<name>` / `hand://<name>` / `infra://<name>` /
        `capability://<name>`;`follow` 是边名列表(不给 = 全部边);`depth` 默认 2。
        `goal` 的取值见用法 1 返回的 `procedures`。

        ⚠️ 方向不许混:两个方向一起走的话,任何两点都会在 2 跳内经 `runs_on` 的
        hub 连通,遍历失去意义(实测:`lark-mcp` 双向 2 跳 = 整个系统)。

        **服务端只做 join,不下判断**:它把素材(缺口 / 邻居 / 实例)整理好交给手,
        "该套哪个规程 / 要不要新开一个"是模型的活。
        """
        # 反射器在调用前把字符串强制成 `Procedure`(citizen_reflect:326),
        # 直接 Python 调用时仍是字符串 —— 两种都收。
        goal_name = getattr(goal, "name", goal)
        if goal_name:
            if not subject:
                raise CitizenError(
                    "goal 要配 subject(这件事的短名,见规程的 subject_hint)")
            return api.procedure_diff(goal_name, subject)
        edges = api.edges()
        if start:
            if direction not in (None, "impact", "needs"):
                raise CitizenError(
                    "direction 只能是 impact(我挂了炸什么)或 needs(我需要什么)")
            return _traverse(edges, start, follow, depth or 2, direction or "impact")
        return _overview(edges)
