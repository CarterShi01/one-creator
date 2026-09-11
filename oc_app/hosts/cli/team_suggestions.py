"""CLI host for publishing Team governance suggestions."""

from oc_app.bootstrap.operations import build_team_operations


def main(argv=None) -> int:
    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    return build_team_operations(storage_catalog=catalog, sql_runtime=runtime).publish_suggestions(argv)


if __name__ == "__main__":
    raise SystemExit(main())
