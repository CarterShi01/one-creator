#!/usr/bin/env python3
"""Offline contract tests for the OC-owned host cron block."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy import reconcile_host_cron  # noqa: E402


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="oc-host-cron-", dir="/tmp") as raw:
        env_file = Path(raw) / ".env"
        env_file.write_text(
            "OC_STORAGE_ROOT=/srv/oc/storage\n",
            encoding="utf-8",
        )
        current = "\n".join((
            "PATH=/usr/bin:/bin",
            "7 * * * * /srv/unrelated-job",
            "*/15 * * * * /old/notebook-backup.sh",
            "5 * * * * docker exec oc-app python3 -m oc_app.hosts.workers.message_conditions",
            reconcile_host_cron.BEGIN,
            "0 * * * * /old/ops/observe/doctor.py",
            reconcile_host_cron.END,
            "",
        ))
        desired = reconcile_host_cron.reconcile_text(current, env_file)

        assert "7 * * * * /srv/unrelated-job" in desired
        # Notebook is no longer a product module: an upgrade strips its old lines.
        assert "notebook-backup.sh" not in desired
        assert "OC_NOTEBOOK_DIR" not in desired
        assert "message_conditions" not in desired
        # The infrastructure doctor was retired with the Operations declarations.
        assert "doctor.py" not in desired
        assert desired.count(reconcile_host_cron.BEGIN) == 1
        assert desired.count(reconcile_host_cron.END) == 1
        assert reconcile_host_cron.reconcile_text(desired, env_file) == desired

        env_file.write_text("OC_STORAGE_ROOT=relative\n", encoding="utf-8")
        try:
            reconcile_host_cron.managed_block(env_file)
        except RuntimeError as error:
            assert "OC_STORAGE_ROOT" in str(error)
        else:
            raise AssertionError("relative OC_STORAGE_ROOT was accepted")

    print("PASS host cron registration contract")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
