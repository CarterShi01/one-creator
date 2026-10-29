"""One scoped Docker Compose command prefix for the product instance."""

from __future__ import annotations

from pathlib import Path

from deployment.release import Release

COMPOSE_PROJECT = "contextoctopus"


def command_prefix(docker: Path, instance_root: Path, release: Release) -> tuple[str, ...]:
    compose = release.compose_path
    environment = instance_root / "config" / "runtime.env"
    return (
        str(docker),
        "compose",
        "--project-name", COMPOSE_PROJECT,
        "--project-directory", str(release.root),
        "--env-file", str(environment),
        "--file", str(compose),
    )
