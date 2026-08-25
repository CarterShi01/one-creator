from contexture import Role, Tool


class ArchitectureMap(Tool):
    def __init__(self):
        super().__init__(name="map", description="Read the six-axis architecture map.", read_only=True)
    async def invoke(self):
        return self.channels.architecture_api.map()


class ArchitectureLocate(Tool):
    def __init__(self):
        super().__init__(name="locate", description="Locate architecture ownership and declarations.", read_only=True)
    async def invoke(self, query: str):
        return self.channels.architecture_api.locate(query)


class ArchitectureImpact(Tool):
    def __init__(self):
        super().__init__(name="impact", description="Read a one-hop architecture impact surface.", read_only=True)
    async def invoke(self, query: str):
        return self.channels.architecture_api.impact(query)


class ArchitectureRole(Role):
    def __init__(self):
        super().__init__(name="architecture", description="Read-only whole-system declaration map.",
                         instructions="Architecture is a derived signpost, never a writable truth authority.",
                         tools=[ArchitectureMap(), ArchitectureLocate(), ArchitectureImpact()])


__all__ = ["ArchitectureRole"]
