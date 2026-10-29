"""One ambient environment policy for local Docker lifecycle commands."""

from __future__ import annotations

import os


def local_docker_environment() -> dict[str, str]:
    """Keep local CLI/config discovery but never inherit remote daemon routing."""
    return {
        name: os.environ[name]
        for name in ("PATH", "HOME", "XDG_CONFIG_HOME")
        if name in os.environ
    }
