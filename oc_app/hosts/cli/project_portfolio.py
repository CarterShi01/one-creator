"""CLI host for the Project portfolio review."""

from oc_app.bootstrap.operations import build_project_portfolio


def main(argv=None) -> int:
    from oc_app.bootstrap.storage import configure_storage
    catalog, runtime = configure_storage()
    runtime.check()
    return build_project_portfolio(storage_catalog=catalog, sql_runtime=runtime).review_portfolio(argv)


if __name__ == "__main__":
    raise SystemExit(main())
