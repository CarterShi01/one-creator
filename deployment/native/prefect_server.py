"""Start the embedded Prefect server with SQLite-safe write transactions.

Prefect's SQLite adapter normally begins transactions as ``DEFERRED``.  A
server task can therefore read, lose the writer race to another task, and
then fail immediately when it upgrades its transaction to write (SQLite
cannot resolve that upgrade through ``busy_timeout``).  This is visible in
Prefect 3.8.3's own adapter comment and affects ordinary deployment polling.

The native Personal edition has one local Prefect server and deliberately
uses SQLite.  Serialize its explicit transactions at ``BEGIN IMMEDIATE`` so
writers wait before reading.  External/PostgreSQL editions keep Prefect's
normal configuration because this wrapper is only their native service
entrypoint and the patch is guarded by the configured URL.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import os
from typing import AsyncGenerator, Any


@asynccontextmanager
async def _immediate_transaction(
    configuration: Any, session: Any, with_for_update: bool = False,
) -> AsyncGenerator[Any, None]:
    # Imported here so this product module remains importable before the
    # pinned Prefect environment is added to the runtime path.
    from prefect.server.database.configurations import SQLITE_BEGIN_MODE

    token = SQLITE_BEGIN_MODE.set("IMMEDIATE")
    try:
        async with session.begin() as transaction:
            yield transaction
    finally:
        SQLITE_BEGIN_MODE.reset(token)


def configure_embedded_sqlite() -> bool:
    url = os.environ.get("PREFECT_API_DATABASE_CONNECTION_URL", "")
    if not url.startswith("sqlite+aiosqlite:"):
        return False
    from prefect.server.database.configurations import AioSqliteConfiguration

    AioSqliteConfiguration.begin_transaction = _immediate_transaction
    return True


def main() -> None:
    configure_embedded_sqlite()
    from prefect.cli import app

    app()


if __name__ == "__main__":
    main()

