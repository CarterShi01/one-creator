"""Secret-free installed state ledger."""
from dataclasses import dataclass


@dataclass(frozen=True)
class InstalledState:
    target: str
    scope: str
    release_digest: str
    profiles: tuple[str, ...]
    owned_files: tuple[dict, ...]
    mcp_servers: tuple[str, ...]
    applied_at: str
    # Declared by the target descriptor, carried here so removal reads one file.
    runtime_paths: tuple[dict, ...] = ()

    def to_dict(self):
        return {"schema": "oc.installed-state/1", "target": self.target,
                "scope": self.scope, "release_digest": self.release_digest,
                "adapter_version": 1, "profiles": list(self.profiles),
                "owned_files": list(self.owned_files), "mcp_servers": list(self.mcp_servers),
                "runtime_paths": list(self.runtime_paths),
                "applied_at": self.applied_at}


__all__ = ["InstalledState"]
