"""Infra 域的**操作接口**(ADR 0103)—— 同时是 `infra-manager` profile 的定义。

取代 `infra/domain.yaml` 的 `truth`/`refs`/`manager` 那几段(它们现在由本类反射派生)。

## ⚠️ 这个 Manager **一个操作都没有**,那是对的

`infra` 是全场唯一**既零 mutation、又零 MCP 读面**的公民:

    resources.read: []        没有稳定地址的读资源
    disclosure.l3.tools: []   没有工具
    mutations: []             ADR 0104 裁定:写靠 profile 直编 as-code,刻意无契约

所以本类的职责只有一个 —— **拥有三个公民**(结构闸③:每个 `Citizen` 必须被某个
`Manager` 拥有),让 manifest 能从类反射出 `truth.paths` 与 `refs.schemes`。

> 别因为"它看起来空"就往里加查询工具。加一个 `@read` 就是**加面**,
> 而 infra 今天在手面上的分量恰恰是零 —— 那是 ADR 0104 与 `domain.yaml`
> 共同的裁定,不是遗漏。真要加,按清单 §5 单独一个「补齐」commit + 出处。

## 读走哪里

`infra/api.py` 仍是 `public_read_boundary`:它做的是**跨三张表 + team 引擎闭集**的
合成与校验(`resolve()` / `resources()` / `validation_errors()`),
那不是单个公民说得清的事。见 `infra/model.py` 末段。
"""
from domain import Manager
from infra.model import Component, Hand, Machine


class InfraManager(Manager, owns=[Machine, Hand, Component],
                   profile="infra-manager", domain="infra",
                   manifest={
                       "title": "Infra",
                       "summary": ("Machine、Hand 与 Component 的基础设施 as-code 声明域。"),
                       "truth_kind": "declaration-yaml",
                       "public_read_boundary": "infra/api.py",
                       "hand": "hermes",
                       "skills": ["infra-ops-lifecycle"],
                       # ★ `mutate` 已按 ADR 0104 删除 —— 全仓唯一一处
                       #   「声称 mutate 却零契约」的离群值,那是说了假话。
                       "tasks": ["review", "propose", "validate", "materialize", "doctor"],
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
                   }):
    """OC 的基础设施声明域:节点、执行席位与机制/硬件/账号清单。

    【交付物】machines/hands/components 声明变更 + `infra-ops/validate.py` 的校验报告
    【不做】typed mutation(ADR 0104 刻意不建)/ 碰运行态 / 改 Docker 构建物
    """
