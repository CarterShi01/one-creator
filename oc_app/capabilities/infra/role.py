from contexture import Role, Tool

from ..system_status import ManagedUnitStatus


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


class HostSubstrate(Role):
    def __init__(self):
        super().__init__(
            name="host-substrate",
            description="Own shared host foundations used by several OC responsibilities.",
            instructions="Keep only genuinely shared host foundations here; owner-specific processes stay with their Role.",
            tools=[ManagedUnitStatus("infra/host-substrate")],
        )


class Connectivity(Role):
    def __init__(self):
        super().__init__(
            name="connectivity",
            description="Own shared ingress and machine-level connectivity foundations.",
            instructions="Provider-specific gateways and bridges remain under their External owner.",
            tools=[ManagedUnitStatus("infra/connectivity")],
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
            description="Own shared Machines, host substrate, connectivity, and their declaration assurance.",
            instructions="Choose a physical foundation responsibility; application and provider runtimes belong to their owner Roles.",
            children=[Machines(), HostSubstrate(), Connectivity(), InfraAssurance()],
        )


__all__ = ["InfraRole"]
