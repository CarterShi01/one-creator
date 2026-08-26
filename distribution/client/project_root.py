"""Target-neutral resolver for a directory's durable OC Project identity."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path


_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")


class ProjectRootError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProjectRoot:
    cwd: Path
    root: Path
    slug: str | None
    anchor: Path | None
    anchor_state: str

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(str(self.root).encode("utf-8")).hexdigest()

    def contains(self, candidate: str | Path) -> bool:
        try:
            Path(candidate).expanduser().resolve(strict=True).relative_to(self.root)
            return True
        except (FileNotFoundError, OSError, ValueError):
            return False


def _anchor_slug(path: Path) -> tuple[str | None, str]:
    if path.is_symlink():
        return None, "unsafe-anchor"
    try:
        if not path.is_file():
            return None, "missing"
        values = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()
                  if line.strip() and not line.lstrip().startswith("#")]
    except (OSError, UnicodeError):
        return None, "unreadable-anchor"
    if len(values) != 1 or not _SLUG.fullmatch(values[0]):
        return None, "invalid-anchor"
    return values[0], "bound"


def resolve_project_root(cwd: str | Path | None = None) -> ProjectRoot:
    """Resolve cwd or its nearest anchored ancestor; never consult OC_PROJECT."""

    requested = Path(cwd or Path.cwd()).expanduser()
    try:
        canonical = requested.resolve(strict=True)
    except (FileNotFoundError, OSError) as error:
        raise ProjectRootError(f"project cwd does not exist: {requested}") from error
    if not canonical.is_dir():
        raise ProjectRootError(f"project cwd is not a directory: {canonical}")

    for directory in (canonical, *canonical.parents):
        anchor = directory / ".oc" / "project"
        slug, state = _anchor_slug(anchor)
        if state != "missing":
            return ProjectRoot(canonical, directory, slug, anchor, state)
    return ProjectRoot(canonical, canonical, None, None, "unbound")


__all__ = ["ProjectRoot", "ProjectRootError", "resolve_project_root"]
