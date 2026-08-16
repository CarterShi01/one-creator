#!/usr/bin/env python3
"""Render the small project-identity delta shared by Hand session adapters."""
from __future__ import annotations

import json
import os

from oc_project import oc_dir, oc_slug


def render(cwd: str | None = None) -> str:
    slug = oc_slug(cwd)
    directory = oc_dir(slug, cwd)
    if not slug or not directory:
        return ""
    try:
        with open(os.path.join(directory, "project.json"), encoding="utf-8") as stream:
            project = json.load(stream)
    except Exception:
        project = {}
    if not isinstance(project, dict):
        project = {}
    slug = str(project.get("slug") or slug)
    metadata = []
    if project.get("category"):
        metadata.append(f"归类 {project['category']}")
    if project.get("division"):
        metadata.append(f"职能 {project['division']}")
    if project.get("exposure"):
        metadata.append(f"出境 {project['exposure']}")
    description = " ".join(str(project.get("description") or "").split())
    inside = f"`{slug}`" + (f";{' · '.join(metadata)}" if metadata else "")
    title = project.get("title") or slug
    return f"【项目】{title}({inside})" + (f" {description}" if description else "")


__all__ = ["render"]
