from contexture import Role, Tool

from oc_app.capabilities.access import services

class ListMachines(Tool):
    def __init__(self):
        super().__init__(name="list", description="List stable OC Machine declarations.", read_only=True)

    async def invoke(self):
        return services(self).infrastructure_api.machines()


class GetMachine(Tool):
    def __init__(self):
        super().__init__(name="get", description="Read one stable OC Machine declaration.", read_only=True)

    async def invoke(self, ref: str):
        return services(self).infrastructure_api.machine(ref)


class ValidateMachines(Tool):
    def __init__(self):
        super().__init__(
            name="validate",
            description="Validate infrastructure declarations and return concrete gaps.",
            read_only=True,
        )

    async def invoke(self):
        return services(self).infrastructure_api.validate()


class Machines(Role):
    def __init__(self):
        super().__init__(
            name="machines",
            description="Own stable Machine identity, platform, trust boundary, and recovery declarations.",
            instructions="Machine declarations are desired identity; live Agent Host state belongs to Runtime.",
            tools=[ListMachines(), GetMachine(), ValidateMachines()],
        )


class InfrastructureRole(Role):
    def __init__(self):
        super().__init__(
            name="infrastructure",
            description="Read Machine identity, platform, trust and recovery; live Hosts are hands.",
            instructions="Machine identity is declared by Substrate; live Hand Host state remains in Hands.",
            children=[Machines()],
        )


__all__ = ["InfrastructureRole"]
