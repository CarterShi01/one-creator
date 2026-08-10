"""Architecture 域的**操作接口**(ADR 0103 · A-4)—— 三个只读查询动词。

取代 `architecture/domain.yaml` 的 `resources`/`manager`/`disclosure`,
以及 `brain-mcp/app/architecture_api.py` 里三个手写的工具注册。

## 全域**零写口**,这是硬约束不是现状

`domain.yaml` 那句「它是只读模型,没有 mutations」的理由:
**一个能写的全景模型会立刻变成真相源,那就是母域**(本仓已犯过三次 ——
team 装过全系统能力、context 装过 domain 协议、capability 半套骨架)。

所以这里一条 `@write` 都没有,而且**不该有**。改系统去改对应的声明源:
公民事实在 `<citizen>/domain.yaml`、概念在语义卡、canon 在设计章 frontmatter。

## 为什么直接 import `architecture/api.py` 而不走端口

前四个公民的读面都要端口(出境裁剪 / kanban 运行态 / 路由渲染)。这个不要:
`architecture/api.py` **只 import `json` + `os`**(纯 stdlib),它是把散在各处的
声明 join 成图的**纯函数**,没有运行态、没有网络、没有出境裁剪
(全景模型对三面都是同一份 —— 它本来就是路标,不含任何人的私有数据)。

依赖面:stdlib + PyYAML。
"""
from domain import Manager, compile, read
from architecture import api as _api
from architecture.model import Axis, EdgeRel, NodeKind


class ArchitectureManager(Manager, owns=[Axis, NodeKind, EdgeRel],
                          profile="system-architect", domain="architecture",
                          manifest={
                              "title": "Architecture",
                              "summary": "系统全景模型:六根功能轴的定义、概念图与模块边界;"
                                         "把散在各处的声明 join 成一张可查询的图。",
                              "truth_kind": "declaration-yaml",
                              "truth_paths": ["architecture/core/axes.yaml",
                                              "architecture/core/vocabulary.yaml",
                                              "architecture/core/model.schema.json"],
                              "public_read_boundary": "architecture/api.py",
                              "owns": ["axis-definition", "node-vocabulary",
                                             "edge-vocabulary"],
                              # ★ 出生控制:下面每一样都由**它自己**声明,
                              #   architecture 只是 join 进来。
                              "does_not_own": ["citizen facts",      # <citizen>/domain.yaml
                                                     "concept definitions",  # 语义卡
                                                     "canon chapters"],      # 设计章 frontmatter
                              "providers": [],
                              "api_bindings": ["brain-mcp/app/architecture_api.py"],
                              "mutation_api_binding": "brain-mcp/app/architecture_api.py",
                              "hand": "hermes",
                              "skills": ["system-architecture"],
                              "tasks": ["review", "propose", "validate", "materialize"],
                              "commands": [],
                              "ops": {"validate": [
                                  "python3 architecture/architecture-ops/validate_model.py",
                                  "python3 architecture/architecture-ops/validate_model.py --selftest",
                                  "python3 architecture/materialize/compile/model.py --check"],
                                  "materialize": [
                                      "python3 architecture/materialize/compile/model.py"]},
                              # 三个只读查询动词,**三面都给** —— 手/座舱/公网 panel
                              # 都可能需要先问「这属于哪根轴、谁管」再决定下一步。
                              "extra_l3_tools": ["architecture_map", "architecture_locate",
                                                 "architecture_impact"],
                              "manager_note":
                                  "与 roster 里的 `architect` 是两回事:那个是写代码那条线的"
                                  "系统架构师(选型/接口契约/技术路线),这个是 meta role,"
                                  "管的是「系统模型本身」。前者产出一次具体设计,"
                                  "后者产出「系统怎么组织」的真相。",
                          }):
    """系统全景模型 —— 六根功能轴、概念图与模块边界。"""

    @read(visibility="scoped", name="architecture-map", title="六轴全景")
    def architecture_map(self):
        """这个系统由什么组成 —— 六根功能轴,每根挂着哪些一级公民 / 模块 / 概念 / canon 章节。

        先调它再调别的:它给的是路标,`architecture_locate` 才是下钻。
        六轴 = 声明面(有什么)· 上下文面(产生了什么)· 控制面(怎么操作)·
        命令面(怎么触达)· 存储面(住哪)· 治理面(谁管)。"""
        return {"axes": _api.map()}

    @read(visibility="scoped", name="architecture-locate", title="定位")
    def architecture_locate(self, query):
        """一次答清 5 个问题:X 是什么 · 归哪根轴 · canon 章节在哪 · 谁管 · 声明源在哪。

        `query` 可以是概念名(carrier / WorkItem)、别名、目录路径
        (`brain-mcp/kernel/oc_store.py`)、或节点 id(`axis.storage`)。
        **认不出就说认不出**,不做模糊猜测 —— 猜错一个节点比说「没找到」更坏。"""
        return _api.locate(query)

    @read(visibility="scoped", name="architecture-impact", title="影响面")
    def architecture_impact(self, query):
        """改 X 要动哪些地方 —— 同轴的邻居 · 该更新的 canon 章节 · 谁管它 · 依赖关系。

        给的是**该看的清单**,不替你判断改不改。只走一跳:两跳之后几乎连通全图,
        那等于没有信息。"""
        return _api.impact(query)

    @compile(status="planned")
    def review(self):
        """给 system-architect 编译一次模型审查的素材(轴的完整性 · 孤儿节点 · 词汇漂移)。

        **状态是 planned** —— 迁移不发明新动词。它在 `tasks` 里有名字(`review`),
        但今天没有实现;声明出来是为了让「manager 声称能做什么」与
        「它真的能做什么」对得上,而不是让 manifest 少说一件。
        """
        raise NotImplementedError


__all__ = ["ArchitectureManager"]
