"""What a business identity is, on top of a Contexture Role.

A **Profile** is one business identity: who it is, which Hand it runs on, what
procedures it knows, and what it can reach.  A Contexture **Role** is the
framework's responsibility-boundary node.  They are not the same word and are
deliberately not spelled the same: a Profile *is declared*, and the node it
becomes *is a Role*.

**This base class holds labels and never hands out equipment.** Every skill and
tool a profile has is written in its own subclass, because the property this
whole domain is refactored for is that reading one profile's class tells you
everything it can do.  A base that quietly injected a shared skill would take
that away, and no amount of convenience is worth it.

Group-level equipment — what `roster.yaml`'s top-level `bindings:` used to
distribute — is therefore written out in each subclass.  Where a genuinely
shared set is worth naming, name it with a function the subclass calls
visibly. Inheritance carries labels; composition carries equipment.

`name` is passed explicitly to `super().__init__()`, the way every other
Contexture node names itself. It is deliberately not a class attribute called
``slug``: that word belongs to Project (`oc_slug()` and the `.oc/` anchor), and
borrowing it here would give one word two meanings.
"""
from __future__ import annotations

from typing import ClassVar

from contexture import Role

from .external_mcp.binding import McpBinding
from .hands import Hand


class Profile(Role):
    """A declared business identity. Subclasses state labels, then compose."""

    #: Which runtime this identity runs on. Required.
    hand: ClassVar[Hand]
    #: Organisational grouping, for queries and routing display. Free-form.
    division: ClassVar[str] = ""
    #: Which projects this identity applies to; ``*`` means every project.
    #: This is `labels.project` — an applicability scope, not a project slug.
    project: ClassVar[str] = "*"
    #: Preferred model, consumed by Distribution when it writes a hand-side stub.
    model: ClassVar[str] = ""
    #: Ordered runtimes to place work on when `hand` cannot take it.
    fallback_hands: ClassVar[tuple[Hand, ...]] = ()
    #: External connectors this identity needs, named whether or not this
    #: process serves them. Most arrive as Tools through the gateway; the ones
    #: that have to run beside the working tree stay registered on the hand,
    #: and a profile still has to say it needs them.
    connectors: ClassVar[tuple[str, ...]] = ()
    #: Centrally managed external MCP implementations used by this Role or
    #: one of its child Roles.  Unlike ``connectors``, these never get
    #: installed on the Hand and never become Team Resources.
    mcp_bindings: ClassVar[tuple[McpBinding, ...]] = ()
    #: Native plugins this identity works better with. Team recommends; it does
    #: not install. Whoever provisions a hand reads this and decides.
    plugins: ClassVar[tuple[str, ...]] = ()

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        # The retired writer enforced this as `Team Role labels.hand is required`
        # at write time. As a class-level rule it fails at import instead, which
        # is the earliest moment it can be known.
        if not getattr(cls, "hand", None):
            raise TypeError(
                f"{cls.__name__} must declare `hand` — an identity has to know "
                "which runtime it runs on."
            )


__all__ = ["Profile"]
