"""Architecture's three read-only Controller operations."""

from contexture import Role, Tool

from ..use_cases import impact, locate, map_architecture


class ArchitectureMap(Tool):
    def __init__(self) -> None: super().__init__(name="map", description="Read the six-axis architecture map.", read_only=True)
    async def invoke(self) -> dict: return map_architecture(self.channels.architecture_repository)


class ArchitectureLocate(Tool):
    def __init__(self) -> None: super().__init__(name="locate", description="Locate architecture ownership and declarations.", read_only=True)
    async def invoke(self, query: str) -> dict: return locate(query, self.channels.architecture_repository)


class ArchitectureImpact(Tool):
    def __init__(self) -> None: super().__init__(name="impact", description="Read a one-hop architecture impact surface.", read_only=True)
    async def invoke(self, query: str) -> dict: return impact(query, self.channels.architecture_repository)


class ArchitectureRole(Role):
    def __init__(self) -> None:
        super().__init__(name="architecture", description="Read-only whole-system declaration map.",
                         instructions="Architecture is signposting, never a writable truth authority.",
                         tools=[ArchitectureMap(), ArchitectureLocate(), ArchitectureImpact()])
