"""Owner-scoped operational status Tools for Contexture responsibilities."""

from __future__ import annotations

from contexture import Tool


class ManagedUnitStatus(Tool):
    """Read deployment evidence for units owned by one Role.

    Deployment units remain data returned by a Tool.  They never become a
    fourth Contexture node kind and never leak into normal Disclosure.
    """

    def __init__(self, owner_ref: str, *, name: str = "status", description: str | None = None) -> None:
        self.owner_ref = owner_ref
        super().__init__(
            name=name,
            description=description or f"Read deployed-unit status owned by {owner_ref}.",
            read_only=True,
        )

    async def invoke(self):
        return self.channels.operations_api.status(self.owner_ref)


__all__ = ["ManagedUnitStatus"]
