"""Target-neutral join of AgentProfileRelease and McpClientManifest."""
from dataclasses import dataclass


@dataclass(frozen=True)
class ResolvedProfile:
    profile: dict
    contents: tuple[dict, ...]
    operations: tuple[dict, ...]
    resources: tuple[dict, ...]
    plugins: tuple[dict, ...]
    servers: tuple[dict, ...]

    @property
    def ref(self):
        return self.profile["ref"]

    def to_dict(self):
        return {"profile": self.profile, "contents": list(self.contents),
                "operations": list(self.operations), "resources": list(self.resources),
                "plugins": list(self.plugins), "servers": list(self.servers)}


__all__ = ["ResolvedProfile"]
