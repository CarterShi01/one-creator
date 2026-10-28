"""CLI host for a factual Project/Work portfolio snapshot."""

from __future__ import annotations

import argparse
import json

from oc_app.bootstrap.operations import build_project_portfolio


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Project/Work portfolio snapshot")
    parser.add_argument("--project", help="limit to one Project slug")
    parser.add_argument("--type", dest="project_type",
                        help="limit to Projects requiring this exact Type Role")
    parser.add_argument("--tag", help="limit to Projects carrying this exact tag")
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    args = parser.parse_args(argv)
    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    try:
        snapshot = build_project_portfolio(
            storage_catalog=catalog, sql_runtime=runtime,
        ).snapshot(
            project=args.project, project_type=args.project_type, tag=args.tag,
        )
    except ValueError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    else:
        print(f"Projects: {snapshot['summary']['projects']}")
        for row in snapshot["projects"]:
            work = ", ".join(f"{key}={value}" for key, value in row["work"].items()) or "no work"
            print(f"- {row['slug']}: {work}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
