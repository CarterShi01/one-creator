#!/usr/bin/env python3
"""Create the git-backed Context directory for one existing WorkItem."""

import argparse
import json
import os
import re
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
WORKITEM_REF = re.compile(
    r"^workitem://(?P<project>[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)/"
    r"(?P<id>wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?)$"
)
SLUG = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,62}[a-z0-9])?$")


def _templates():
    # 源布局与安装布局是两个名字,刻意的:
    #   源侧 materialize/templates/single/  = tier 1 单期档(ADR 0086 三档模型)
    #   项目侧 <ADR>/templates/work/        = runtime,不改名(ADR 0049 D1)
    candidates = [
        os.environ.get("OC_CONTEXT_TEMPLATES"),
        os.path.join(HERE, "..", "materialize", "templates", "single"),
        os.path.join(HERE, "..", "templates", "work"),
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(candidate):
            return os.path.abspath(candidate)
    raise RuntimeError("WorkItem Context templates are unavailable")


def _render(template_dir, name, workitem_ref):
    path = os.path.join(template_dir, name)
    with open(path, encoding="utf-8") as stream:
        content = stream.read()
    marker = 'workitem_ref: ""'
    if marker not in content:
        raise RuntimeError("template %s has no WorkItem marker" % name)
    return content.replace(marker, "workitem_ref: %s" % workitem_ref, 1)


def _write_new(path, content):
    if os.path.exists(path):
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "x", encoding="utf-8") as stream:
        stream.write(content)
    return True


def create(project_root, workitem_ref, slug):
    match = WORKITEM_REF.fullmatch(str(workitem_ref or ""))
    if not match:
        raise ValueError("workitem_ref must be workitem://<project>/<workitem-id>")
    if not SLUG.fullmatch(str(slug or "")):
        raise ValueError("slug must contain lowercase letters, digits, and hyphens")
    root = os.path.abspath(project_root)
    if not os.path.isdir(root):
        raise ValueError("project root does not exist")
    identity_path = os.path.join(root, ".oc", "project.json")
    if os.path.isfile(identity_path):
        try:
            with open(identity_path, encoding="utf-8") as stream:
                identity = json.load(stream)
        except (OSError, ValueError) as error:
            raise ValueError("project identity is unreadable") from error
        if identity.get("slug") != match.group("project"):
            raise ValueError("workitem_ref does not belong to this project")

    unit = os.path.join(root, "docs", "work", "%s-%s" % (match.group("id"), slug))
    context_dir = os.path.join(unit, "context")
    os.makedirs(context_dir, exist_ok=True)
    os.makedirs(os.path.join(unit, "outputs"), exist_ok=True)
    os.makedirs(os.path.join(unit, "reports"), exist_ok=True)

    template_dir = _templates()
    created = []
    for source, target in (
        ("spec.md", os.path.join(context_dir, "spec.md")),
        ("plan.md", os.path.join(context_dir, "plan.md")),
        ("acceptance.md", os.path.join(context_dir, "acceptance.md")),
    ):
        if _write_new(target, _render(template_dir, source, workitem_ref)):
            created.append(os.path.relpath(target, root).replace(os.sep, "/"))

    return {"path": unit, "created": created}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_root")
    parser.add_argument("workitem_ref")
    parser.add_argument("slug")
    args = parser.parse_args(argv)
    try:
        result = create(args.project_root, args.workitem_ref, args.slug)
    except (OSError, RuntimeError, ValueError) as error:
        print("ERROR: %s" % error, file=sys.stderr)
        return 1
    print("WorkItem Context: %s" % result["path"])
    print("created: %d" % len(result["created"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())