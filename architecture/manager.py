"""Architecture domain operations — three read-only query verbs.

The domain has zero write verbs, and that is a hard constraint rather than a
current state: a writable whole-system model instantly becomes a source of
truth, which makes it a mother domain. To change the system, change the
declaring source — citizen facts in the compiled DomainSurface catalog, concepts in
semantic cards, canon in a design chapter's frontmatter.

This imports `architecture/api.py` directly instead of going through a port,
unlike the other citizens' read surfaces. That api is pure stdlib (`json` + `os`)
and is a pure function joining scattered declarations into a graph: no runtime
state, no network, and no egress trimming to apply — the whole-system model is
identical for every surface because it is signposting, not anyone's private data.

Dependencies: stdlib + PyYAML.
"""
from domain import DomainDefinition, Manager, compile, read
from architecture import api as _api
from architecture.model import Axis, EdgeRel, NodeKind


class ArchitectureManager(
        Manager, owns=[Axis, NodeKind, EdgeRel],
        definition=DomainDefinition.declare(
            "architecture", title="Architecture",
            summary="系统全景模型:六根功能轴的定义、概念图与模块边界;把散在各处的声明 join 成一张可查询的图。",
            truth_kind="declaration-yaml",
            truth_paths=("architecture/core/axes.yaml",
                         "architecture/core/vocabulary.yaml",
                         "architecture/core/model.schema.json"),
            operator_id="system-architect")):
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
        leaving the operation out of the DomainSurface entirely.
        """
        raise NotImplementedError


__all__ = ["ArchitectureManager"]
