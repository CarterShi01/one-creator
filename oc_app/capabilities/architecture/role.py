from contexture import Role, Skill, Tool


class ArchitectureSearch(Tool):
    def __init__(self):
        super().__init__(
            name="search",
            description="Search responsibilities and capabilities in the live compiled OC object graph.",
            read_only=True,
        )

    async def invoke(
        self, query: str, *, kind: str | None = None,
        under: str | None = None, limit: int = 12,
    ):
        return self.channels.architecture_api.search(
            query, kind=kind, under=under, limit=limit,
        )


class ArchitectureInspect(Tool):
    def __init__(self):
        super().__init__(
            name="inspect",
            description="Inspect one exact Contexture ref, including ownership and dependency impact.",
            read_only=True,
        )

    async def invoke(self, ref: str):
        return self.channels.architecture_api.inspect(ref)


class Brain(Skill):
    def __init__(self) -> None:
        super().__init__(
            name="brain",
            description="Orient a peer Agent in OC before unfamiliar, cross-domain, or system-changing work.",
            instructions=(
                "Brain is a read-only orientation method, never a master Agent. "
                "1. If the owning responsibility is already known, open its ref directly; otherwise search. "
                "2. Inspect the exact candidate to confirm parent, members, uses, and dependents. "
                "3. Open the owner Role and follow its instructions. "
                "4. When current state matters, call the read-only status Tool owned by that responsibility. "
                "5. Before a cross-responsibility change, inspect affected dependents. "
                "6. Act only through the chosen owner Role's Tool or workflow Skill. "
                "7. Report the refs and live Tool evidence used; never answer from a memorized system inventory."
            ),
            uses=("architecture/search", "architecture/inspect"),
        )


class ArchitectureRole(Role):
    def __init__(self):
        super().__init__(
            name="architecture",
            description="Search and inspect the same compiled Role, Skill, and Tool graph OC is serving.",
            instructions=(
                "Use normal discover/open for progressive navigation. Use Architecture only when global "
                "search, exact ownership, or dependency impact is needed; it is never a second truth model."
            ),
            skills=[Brain()],
            tools=[ArchitectureSearch(), ArchitectureInspect()],
        )


__all__ = ["ArchitectureRole"]
