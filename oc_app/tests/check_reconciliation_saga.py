"""Owner write recovery never duplicates deterministic artifacts."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from oc_app.tests.check_reconciliation_contract import Projects, application, conversation


class FailAfterWrite(Projects):
    def __init__(self):
        super().__init__()
        self.fail_once = True

    def write_resource(self, subject_ref, *, ref, body, **command):
        result = super().write_resource(subject_ref, ref=ref, body=body, **command)
        if self.fail_once:
            self.fail_once = False
            raise RuntimeError("simulated acknowledgement loss")
        return result


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-reconciliation-saga-") as directory:
        _runtime, _projects, service = application(Path(directory) / "object.db")
        failing = FailAfterWrite()
        service.project_api = failing
        preview = service.request(
            selector={"kind": "upload"},
            upload={"name": "design.json", "content": conversation()},
            target_policy={"project_ref": "project://one-creator"},
            idempotency_key="recover-1",
        )
        try:
            await service.decide(
                run_ref=preview["run_ref"], plan_digest=preview["plan_digest"],
                decision="approve_exact",
            )
        except RuntimeError:
            pass
        else:
            raise AssertionError("the first owner acknowledgement must fail")
        failed = service.get(preview["run_ref"])
        assert failed["state"] == "failed_retriable"
        recovered = await service.resume(preview["run_ref"], preview["plan_digest"])
        assert recovered["state"] == "finalized"
        assert len(failing.resources) == 1
        assert recovered["receipts"][0]["result"]["deduped"] is True


def main() -> int:
    asyncio.run(check())
    print("reconciliation saga: deterministic owner recovery pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
