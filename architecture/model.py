"""Architecture data interface: axes and the open vocabularies.

This citizen has zero mutations, and that is a hard constraint: a writable
whole-system model instantly becomes a source of truth, which makes it a mother
domain. Only the read half of `Citizen` appears here — no `@write`, and the
manager carries only `@read`/`@compile`.

Three classes over two declaring sources:

    Axis      <- core/axes.yaml       the functional axes plus two edge kinds
    NodeKind  <- core/vocabulary.yaml open vocabulary of node types
    EdgeRel   <- same file            open vocabulary of edge types

`vocabulary.yaml` holds two sibling lists in one file, which is why the store
declares `version_key=` and `siblings=`.

All three are `addressable=False`: nothing in the system writes
`axis://declaration`, because these are vocabulary entries, not instances that
can be pointed at. Declaring them addressable would add three schemes to the
manifest's `refs.schemes` that nothing can resolve, which `selftest_ref_schemes`
exists to catch.

Only axes, open vocabulary, and classification edges are declared here;
everything else is derived. Copying any indexed node's facts into this file is
what turns architecture into a mother domain, so `Axis.citizens` and
`Axis.modules` are edges, not node facts — they say which axis owns something,
never what that citizen is.

Dependencies: stdlib + PyYAML.
"""
from domain import Citizen, YamlList, field, invariant, item, nonempty

_ID = r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$"
_MODULE_PATH = r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,127}$"

_AXES = YamlList("architecture/core/axes.yaml", "axes", key="id",
                 version_key="schema_version", siblings=("card_domain_axis",),
                 env="OC_ARCHITECTURE_AXES")
_VOCAB = "architecture/core/vocabulary.yaml"


class Axis(Citizen,
           store=_AXES, key="id", addressable=False,
           key_field=field(nonempty=True, pattern=_ID)):
    """One functional axis — a slice of the system cut by responsibility.

    `ordinal` is load-bearing: it is the display order, and `map()` sorts by it.
    """

    ordinal: int = field(minimum=1, maximum=99)
    name: str = nonempty(maxlen=40)
    name_en: str = nonempty(maxlen=60)
    question: str = nonempty(maxlen=200)
    canon: str = field(pattern=_ID)
    # ── Two kinds of edge, never node facts ─────────────────────────────────
    citizens: list | None = field(maxitems=32, uniqueitems=True,
                                  item=item(pattern=_ID, annotation=str))
    modules: list | None = field(maxitems=64, item=item(
        annotation=dict,
        shape={"path": field(pattern=_MODULE_PATH, annotation=str),
               "role": field(pattern=_ID, annotation=str),
               "note": field(maxlen=800, annotation=str | None)},
        required=("path", "role")))
    note: str | None = field(maxlen=800)

    @invariant(scope="all")
    def ordinals_are_a_dense_sequence(items):
        """`ordinal` must be a dense 1..N sequence: no gaps, no duplicates.

        It is the display order, so a gap means an axis was removed and nobody
        renumbered — which is exactly how the axis count silently drifts.
        """
        got = sorted(item.ordinal for item in items)
        assert got == list(range(1, len(items) + 1)), "ordinal 必须是 1..%d,得到 %s" % (
            len(items), got)


class NodeKind(Citizen,
               store=YamlList(_VOCAB, "node_kinds", key="id",
                              version_key="schema_version", siblings=("edge_rels",),
                              env="OC_ARCHITECTURE_VOCAB"),
               key="id", addressable=False,
               key_field=field(nonempty=True, pattern=_ID)):
    """One node kind. An open vocabulary: adding a kind is adding a row, never a
    schema change.

    `self_declared` is true only for `axis`, the one kind allowed to have no
    external `source` because axes live in `axes.yaml`. Every other kind must
    state where its facts come from.
    """

    what: str = nonempty(maxlen=200)
    source: str | None = field(maxlen=200)
    example: str = nonempty(maxlen=120)
    self_declared: bool | None = field()

    @invariant()
    def non_self_declared_needs_a_source(self):
        """A kind that is not self-declared must say where its facts come from."""
        assert self.self_declared or self.source, \
            "%s 不是自声明的,必须给 source(事实从哪来)" % self.key


class EdgeRel(Citizen,
              store=YamlList(_VOCAB, "edge_rels", key="id",
                             version_key="schema_version", siblings=("node_kinds",),
                             env="OC_ARCHITECTURE_VOCAB"),
              key="id", addressable=False,
              key_field=field(nonempty=True, pattern=_ID)):
    """One edge kind. `from`/`to` are the node kinds at each endpoint.

    `from` and `to` are Python keywords and cannot be attribute names, so
    `source=` separates the attribute from the stored key (`from_` <- `from`).
    The on-disk shape is unchanged.
    """

    what: str = nonempty(maxlen=200)
    from_: list = nonempty(source="from", maxitems=16, uniqueitems=True,
                           item=item(pattern=_ID, annotation=str))
    to: list = nonempty(maxitems=16, uniqueitems=True,
                        item=item(pattern=_ID, annotation=str))
    # Boolean markers, not description strings: an edge is either declared or derived.
    declared: bool | None = field()
    derived: bool | None = field()

    @invariant()
    def endpoints_are_declared_kinds(self):
        """Every endpoint must be a registered node kind.

        Using an unregistered kind is an error — that is the whole point of an
        open vocabulary: adding a kind costs one row, and skipping that row is
        not allowed. Registering a kind nobody uses is only a warning.
        """
        known = set(NodeKind.keys())
        for side, values in (("from", self.from_), ("to", self.to)):
            for value in values or ():
                assert value in known, "%s 的 %s 端 %r 不在 node_kinds 里" % (
                    self.key, side, value)

    @invariant()
    def declared_or_derived(self):
        """An edge is either declared or derived, and must be exactly one.

        Both true means one edge has two sources, which is two truths on one
        axis. Both false means nobody can say where the edge came from.
        """
        assert bool(self.declared) != bool(self.derived), \
            "%s 必须恰好是 declared 或 derived 之一(现在 declared=%r derived=%r)" % (
                self.key, self.declared, self.derived)


__all__ = ["Axis", "NodeKind", "EdgeRel"]
