"""Space paths and the readable ``project.md`` card (pure rules, no I/O).

The space folder has four areas: ``projects/<slug>/...`` (Project content),
``team/...`` (the author's Team graph nodes), ``work/<task>/...`` (task
records) and ``agents/<agent key>/self.md`` (each Agent connection's
self-description, written by that Agent). ``.oc/`` holds space metadata and the
change history.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re

from oc_app.kernel.references import PROJECT_EDITABLE_COLLECTIONS

AREAS = ("projects", "team", "work", "agents")
_SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?$")
_GENRES = frozenset({"product", "design", "adr", "research", "runbook", "reference"})
EDITABLE_COLLECTIONS = frozenset(PROJECT_EDITABLE_COLLECTIONS)
PROJECT_CARD = "project.md"


@dataclass(frozen=True, slots=True)
class SpacePath:
    """A normalized space-relative path split into its area, Project and rest."""

    path: str
    area: str | None
    slug: str | None = None
    rest: str = ""

    @property
    def editable(self) -> bool:
        """A Project file is edited through its owner, not a document-category ACL."""
        return (self.area == "projects" and self.slug is not None
                and bool(self.rest) and self.rest != PROJECT_CARD)


def normalize(path: str) -> str:
    text = str(path or "").replace("\\", "/").strip("/")
    parts = [part for part in text.split("/") if part]
    if any(part in (".", "..") or any(ord(c) < 32 for c in part) for part in parts):
        raise ValueError("space path must not traverse or contain control characters")
    return "/".join(parts)


def parse_space_path(path: str) -> SpacePath:
    value = normalize(path)
    if not value:
        return SpacePath("", None)
    area, _, rest = value.partition("/")
    if area not in AREAS:
        raise ValueError(f"unknown space area: {area}")
    if area != "projects" or not rest:
        return SpacePath(value, area, rest=rest)
    slug, _, inner = rest.partition("/")
    if not _SLUG.fullmatch(slug):
        raise ValueError("invalid Project slug in space path")
    if any(part.startswith(".") for part in inner.split("/") if part):
        raise ValueError("hidden Project paths are not part of the space")
    return SpacePath(value, area, slug, inner)


def context_path(rest: str) -> str:
    """The Project owner's context path for a space path below ``projects/<slug>/``."""
    head, _, tail = rest.partition("/")
    if head == "documents":
        if not tail:
            return ""
        genre, _, inner = tail.partition("/")
        if genre in _GENRES:
            return f"{genre}/{inner}".rstrip("/")
        raise ValueError("unknown legacy document path")
    if not rest or rest == PROJECT_CARD or any(
            part.startswith(".") for part in rest.split("/")):
        raise ValueError("not a public Project material path")
    return normalize(rest)

def history_prefixes(where: SpacePath) -> tuple[str, ...]:
    if where.area != "projects" or where.slug is None or not where.rest or where.rest == PROJECT_CARD:
        return (where.path,)
    relative = context_path(where.rest)
    canonical = f"projects/{where.slug}/{relative}".rstrip("/")
    if relative.split("/", 1)[0] in _GENRES:
        return canonical, f"projects/{where.slug}/documents/{relative}"
    return (canonical,)


@dataclass(frozen=True, slots=True)
class ProjectCard:
    slug: str
    title: str
    description: str
    parent: str | None = None
    types: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    status: str = "active"
    exposure: str = "private"
    extra: dict[str, object] = field(default_factory=dict)

    def as_changes(self) -> dict[str, object]:
        """Fields a new Project is created with (status follows its lifecycle)."""
        changes: dict[str, object] = {"title": self.title, "description": self.description,
                                      "types": list(self.types), "tags": list(self.tags),
                                      "exposure": self.exposure}
        if self.parent:
            changes["parent"] = self.parent
        return changes


def render_project_card(card: ProjectCard) -> bytes:
    fields: dict[str, object] = {"slug": card.slug, "title": card.title}
    if card.parent:
        fields["parent"] = card.parent
    fields.update({"types": list(card.types), "tags": list(card.tags), "status": card.status,
                   "exposure": card.exposure})
    lines = ["---", *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items()), "---"]
    return ("\n".join(lines) + "\n" + card.description + "\n").encode("utf-8")


def _value(raw: str) -> object:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def parse_project_card(slug: str, data: bytes) -> ProjectCard:
    """Read ``project.md``: front matter lines ``key: <JSON or text>``, body = description."""
    text = data.decode("utf-8").replace("\r\n", "\n").removeprefix("﻿")
    fields: dict[str, object] = {}
    body = text
    if text.startswith("---\n"):
        end = text.find("\n---\n", 3)
        if end == -1 and text.endswith("\n---"):
            end = len(text) - 4
        if end == -1:
            raise ValueError("project.md front matter is not closed")
        for line in text[4:end].split("\n"):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            key, sep, value = line.partition(":")
            if not sep:
                raise ValueError("project.md front matter lines must be 'key: value'")
            fields[key.strip()] = _value(value)
        body = text[end + 5:]
    description = body.strip() or str(fields.get("description") or "").strip()
    title = str(fields.get("title") or slug).strip()
    if fields.get("slug") not in (None, slug):
        raise ValueError("project.md slug does not match its folder")

    def names(key: str) -> tuple[str, ...]:
        value = fields.get(key, [])
        if isinstance(value, str):
            value = [item.strip() for item in value.split(",") if item.strip()]
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError(f"project.md {key} must be a list of names")
        return tuple(sorted(set(value)))

    parent = fields.get("parent")
    if parent is not None and not (isinstance(parent, str) and _SLUG.fullmatch(parent)):
        raise ValueError("project.md parent must be a Project slug")
    known = {"slug", "title", "parent", "types", "tags", "status", "exposure", "description"}
    return ProjectCard(slug=slug, title=title, description=description or title,
                       parent=parent or None, types=names("types"), tags=names("tags"),
                       status=str(fields.get("status") or "active"),
                       exposure=str(fields.get("exposure") or "private"),
                       extra={k: v for k, v in fields.items() if k not in known})


__all__ = ["AREAS", "EDITABLE_COLLECTIONS", "PROJECT_CARD", "ProjectCard", "SpacePath",
           "context_path", "normalize", "parse_project_card", "parse_space_path",
           "render_project_card", "history_prefixes"]
