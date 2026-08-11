"""Architecture domain operations — three read-only query verbs.

The domain has zero write verbs, and that is a hard constraint rather than a
current state: a writable whole-system model instantly becomes a source of
truth, which makes it a mother domain. To change the system, change the
declaring source — citizen facts in `<citizen>/domain.yaml`, concepts in
semantic cards, canon in a design chapter's frontmatter.

This imports `architecture/api.py` directly instead of going through a port,
unlike the other citizens' read surfaces. That api is pure stdlib (`json` + `os`)
and is a pure function joining scattered declarations into a graph: no runtime
state, no network, and no egress trimming to apply — the whole-system model is
identical for every surface because it is signposting, not anyone's private data.

Dependencies: stdlib + PyYAML.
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
                              # Each of these is declared by the thing itself;
                              # architecture only joins them in.
                              "does_not_own": ["citizen facts",      # <citizen>/domain.yaml
                                                     "concept definitions",  # semantic cards
                                                     "canon chapters"],      # design chapter frontmatter
                              "providers": [],
                              "api_bindings": ["brain-mcp/app/architecture_api.py"],
                              "mutation_api_binding": "brain-mcp/app/architecture_api.py",
                              "hand": "hermes",
                              "skills": ["system-architecture"],
                              "commands": [],
                              "ops": {"validate": [
                                  "python3 architecture/architecture-ops/validate_model.py",
                                  "python3 architecture/architecture-ops/validate_model.py --selftest",
                                  "python3 architecture/materialize/compile/model.py --check"],
                                  "materialize": [
                                      "python3 architecture/materialize/compile/model.py"]},
                              # Read-only, granted to all three surfaces: hand,
                              # cockpit, and public panel all may need to ask
                              # which axis owns something before acting.
                              "extra_l3_tools": ["architecture_map", "architecture_locate",
                                                 "architecture_impact"],
                              "manager_note":
                                  "与 roster 里的 `architect` 是两回事:那个是写代码那条线的"
                                  "系统架构师(选型/接口契约/技术路线),这个是 meta role,"
                                  "管的是「系统模型本身」。前者产出一次具体设计,"
                                  "后者产出「系统怎么组织」的真相。",
                          }):
    """Whole-system model: six functional axes, concept graph, module boundaries."""

    @read(visibility="scoped", name="architecture-map", title="六轴全景")
    def architecture_map(self):
        """What this system is made of: six axes, and the citizens, modules,
        concepts, and canon chapters hanging off each.

        Call this first — it gives signposts, and `architecture_locate` drills in.
        The axes are declaration (what exists), context (what was produced),
        control (how to operate), command (how to reach), storage (where it
        lives), and governance (who owns it)."""
        return {"axes": _api.map()}

    @read(visibility="scoped", name="architecture-locate", title="定位")
    def architecture_locate(self, query):
        """Answer five questions at once: what X is, which axis owns it, where
        its canon chapter is, who governs it, and where it is declared.

        `query` may be a concept name (carrier / WorkItem), an alias, a path
        (`brain-mcp/kernel/oc_store.py`), or a node id (`axis.storage`).
        Say "not found" rather than guessing — a wrong node is worse than none."""
        return _api.locate(query)

    @read(visibility="scoped", name="architecture-impact", title="影响面")
    def architecture_impact(self, query):
        """What changing X touches: same-axis neighbours, canon chapters to
        update, who governs it, and dependencies.

        Returns a list to look at, not a judgement about whether to change.
        One hop only — two hops reaches nearly the whole graph, which is no
        information at all."""
        return _api.impact(query)

    @compile(status="planned")
    def review(self):
        """Compile material for a model review: axis completeness, orphan nodes,
        vocabulary drift.

        Status is planned and there is no implementation yet. It is declared so
        that what the manager claims to do matches what it can do, rather than
        leaving the capability out of the manifest entirely.
        """
        raise NotImplementedError


__all__ = ["ArchitectureManager"]
