#!/usr/bin/env python3
"""Compare Project identity declarations with installed Hand-side caches."""

import argparse
import json
import os
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from oc_app.domains.project.infrastructure import declarations  # noqa: E402
from distribution.render import project_context as renderer  # noqa: E402


def drift_findings():
    """Return ``(findings, skipped, available, reason)`` without printing."""
    brain = os.path.join(REPO, "brain-mcp")
    if brain not in sys.path:
        sys.path.insert(0, brain)
    try:
        import _paths  # noqa: F401,PLC0415
        import projects_registry as registry
        import storage_port
        if not storage_port.configured():
            import storage
            if storage.configured():
                storage.root(required=True)
                storage.require_activation(storage.OC_CORE_SCOPE)
                storage_port.configure(storage)
    except ImportError:
        return [], 0, False, "projects_registry 不可达(裸 host 无 brain-mcp)"
    except Exception as error:  # noqa: BLE001
        return [], 0, False, "Storage project.registry 不可达:%s: %s" % (
            type(error).__name__, error)

    findings, skipped = [], 0
    for declaration in declarations.load_projects():
        slug = declaration.get("slug")
        try:
            record = registry.read(slug)
        except RuntimeError as error:
            return [], skipped, False, "Storage project.registry 不可达:%s" % error
        if record is None:
            skipped += 1
            continue
        workdir = record.get("local_workdir")
        workdir = os.path.abspath(os.path.expanduser(workdir)) if workdir else None
        if not workdir or not os.path.isdir(workdir):
            skipped += 1
            continue
        cache = os.path.join(workdir, ".oc", "project.json")
        expected = renderer.render_json(declaration)
        if not os.path.isfile(cache):
            findings.append({
                "code": "S2-missing-cache", "level": "high", "slug": slug,
                "detail": "已接入但未安装 Project identity —— %s 不存在" % cache,
                "evidence": {"cache": cache},
            })
            continue
        try:
            with open(cache, encoding="utf-8") as stream:
                actual = json.load(stream)
        except (OSError, ValueError) as error:
            findings.append({
                "code": "S2-cache-unreadable", "level": "high", "slug": slug,
                "detail": "缓存读不了(%s)" % type(error).__name__,
                "evidence": {"cache": cache},
            })
            continue
        fields = sorted(key for key in set(expected) | set(actual)
                        if expected.get(key) != actual.get(key))
        if fields:
            findings.append({
                "code": "S2-field-drift", "level": "high", "slug": slug,
                "detail": "缓存陈旧,字段 %s 与声明不符" % fields,
                "evidence": {
                    "fields": fields,
                    "declared": {key: expected.get(key) for key in fields},
                    "installed": {key: actual.get(key) for key in fields},
                },
            })
    return findings, skipped, True, None


def drift(as_json=False):
    findings, skipped, available, reason = drift_findings()
    if as_json:
        print(json.dumps({"available": available, "reason": reason,
                          "skipped": skipped, "findings": findings},
                         ensure_ascii=False, indent=2))
        return 1 if findings else 0
    if not available:
        print("· %s,跳过安装漂移体检" % reason)
        return 0
    if findings:
        print("✗ Project identity 安装漂移 %d 处:" % len(findings))
        for finding in findings:
            print("  ✗ %s: %s" % (finding["slug"], finding["detail"]))
        print("  修:python3 distribution/apply/project_context.py "
              "<slug> --hand <hand> --workdir <dir>")
        return 1
    print("✓ Project identity 安装一致(跳过 %d 个未安装/本机无句柄的项目)" % skipped)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    return drift(as_json=args.json)


if __name__ == "__main__":
    raise SystemExit(main())
