"""Public read boundary for Project declarations."""

import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(HERE, "model")
if MODEL not in sys.path:
    sys.path.insert(0, MODEL)

import project_resolver  # noqa: E402


def projects():
    return project_resolver.load_projects()


def project_refs():
    return {"project://%s" % project["slug"] for project in projects() if project.get("slug")}


def get(project_ref):
    if not isinstance(project_ref, str) or not project_ref.startswith("project://"):
        raise KeyError(project_ref)
    slug = project_ref[len("project://"):]
    for project in projects():
        if project.get("slug") == slug:
            return project
    raise KeyError(project_ref)
