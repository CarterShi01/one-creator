"""CLI adapter for the Project suggestion use case."""
from __future__ import annotations
import argparse, json, sys
from storage import paths as storage_paths
from oc_app.modules.project.application.suggestions import write_suggestions


def write(project, document):
    """Compatibility entry point for scheduler and isolated Storage receipts."""
    return write_suggestions(project, document, target_for_project=storage_paths.project_suggestions)

def main():
    parser = argparse.ArgumentParser(); parser.add_argument("--project", required=True); args = parser.parse_args()
    try: print(write(args.project, json.load(sys.stdin)))
    except (OSError, ValueError, json.JSONDecodeError) as error: print("ERROR: %s" % error, file=sys.stderr); return 1
    return 0
if __name__ == "__main__": raise SystemExit(main())
