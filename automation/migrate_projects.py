"""One-shot legacy Project allow-list to durable policy migration."""

from __future__ import annotations

import argparse
import json

from .prefect_flows import configured_projects
from .runtime import build_automation_control_application


def report(*, raw_projects: str | None = None, default_lane_ref: str | None = None,
           apply: bool = False) -> dict:
    legacy = configured_projects(raw_projects)
    control = build_automation_control_application(principal="automation://migration")
    before = control.enabled_projects()
    changes: list[dict] = []
    if apply:
        if not default_lane_ref:
            raise ValueError("--lane is required with --apply")
        for project in legacy:
            current = control.get_project_policy(project)
            if current["configured"]:
                changes.append({"project": project, "result": "already-configured"})
                continue
            control.set_project_policy(
                project=project, enabled=True, default_lane_ref=default_lane_ref,
                allowed_lane_refs=(default_lane_ref,), max_concurrency=1,
            )
            changes.append({"project": project, "result": "created-enabled"})
    after = control.enabled_projects()
    return {
        "schema_version": "oc.automation-project-migration/1",
        "mode": "apply" if apply else "dry-run",
        "legacy_projects": list(legacy),
        "policy_projects_before": list(before),
        "policy_projects_after": list(after),
        "only_legacy": sorted(set(legacy) - set(before)),
        "only_policy": sorted(set(before) - set(legacy)),
        "changes": changes,
        "note": "the resident dispatcher reads policy only; this command is never a fallback",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Migrate the legacy automation Project allow-list")
    parser.add_argument("--projects", default=None, help="explicit legacy comma-separated slugs")
    parser.add_argument("--lane", default=None, help="existing default Automation Lane")
    parser.add_argument("--apply", action="store_true")
    arguments = parser.parse_args(argv)
    print(json.dumps(report(
        raw_projects=arguments.projects, default_lane_ref=arguments.lane,
        apply=arguments.apply,
    ), ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["main", "report"]
