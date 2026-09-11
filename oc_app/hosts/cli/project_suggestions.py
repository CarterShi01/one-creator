"""CLI host for publishing Project governance suggestions."""

from __future__ import annotations

import argparse
import json
import sys

from oc_app.bootstrap.operations import build_project_suggestions_writer


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="project-suggestions")
    parser.add_argument("--project", required=True)
    arguments = parser.parse_args(argv)
    try:
        from oc_app.bootstrap.storage import configure_storage
        catalog, runtime = configure_storage()
        runtime.check()
        target = build_project_suggestions_writer(storage_catalog=catalog, sql_runtime=runtime)(
            arguments.project, json.load(sys.stdin)
        )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
