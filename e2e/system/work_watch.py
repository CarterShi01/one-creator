"""Tell the stack supervisor when the first automatic Task is admitted.

The isolated stack starts its Prefect worker only after the browser journey has
committed an automatic Task with its materials; starting it earlier makes the
disposable Prefect SQLite server compete with the journey's own reads.  The
admission is read from the Work authority itself (the OC Object DB), opened
read-only, and reported once on stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from pathlib import Path

SIGNAL = "automation-admission"


def admitted(connection: sqlite3.Connection) -> bool:
    try:
        rows = connection.execute("SELECT metadata FROM work_task WHERE active=1").fetchall()
    except sqlite3.OperationalError:
        return False  # the schema is not there yet, or a writer holds the file
    for (raw,) in rows:
        try:
            metadata = json.loads(raw)
        except ValueError:
            continue
        if (metadata.get("oc_execution_mode") == "automatic"
                and str(metadata.get("oc_materials_committed")) == "1"):
            return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--interval", type=float, default=1.0)
    arguments = parser.parse_args()
    root = Path(arguments.root).resolve()
    os.environ["OC_PLATFORM_ROOT"] = os.fspath(root)
    os.environ["OC_STORAGE_ROOT"] = os.fspath(root)
    from oc_app.bootstrap.storage import configure_storage
    _, runtime = configure_storage(storage_root=root)
    database = Path(runtime.relational.path).resolve()
    while True:
        connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True, timeout=5)
        try:
            if admitted(connection):
                print(SIGNAL, flush=True)
                return 0
        finally:
            connection.close()
        time.sleep(arguments.interval)


if __name__ == "__main__":
    raise SystemExit(main())
