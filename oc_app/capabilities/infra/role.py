from contexture import Role, Tool

class ListMachines(Tool):
    def __init__(self):
        super().__init__(name="list", description="List stable OC Machine declarations.", read_only=True)

    async def invoke(self):
        return self.channels.infra_api.machines()


class GetMachine(Tool):
    def __init__(self):
        super().__init__(name="get", description="Read one stable OC Machine declaration.", read_only=True)

    async def invoke(self, ref: str):
        return self.channels.infra_api.machine(ref)


class ValidateInfra(Tool):
    def __init__(self):
        super().__init__(
            name="validate",
            description="Validate infrastructure declarations and return concrete gaps.",
            read_only=True,
        )

    async def invoke(self):
        return self.channels.infra_api.validate()


class Machines(Role):
    def __init__(self):
        super().__init__(
            name="machines",
            description="Own stable Machine identity, platform, trust boundary, and recovery declarations.",
            instructions="Machine declarations are desired identity; live Agent Host state belongs to Runtime.",
            tools=[ListMachines(), GetMachine()],
        )


class InfraAssurance(Role):
    def __init__(self):
        super().__init__(
            name="assurance",
            description="Validate Infra-owned declarations and report concrete declaration gaps.",
            instructions="Validation never repairs physical state.",
            tools=[ValidateInfra()],
        )


class InfraRole(Role):
    def __init__(self):
        super().__init__(
            name="infra",
            description="Own stable Machine declarations and their declaration assurance.",
            instructions="Machine identity is an OC fact; deployed services and Provider runtime state stay outside this capability tree.",
            children=[Machines(), InfraAssurance()],
        )


__all__ = ["InfraRole"]
