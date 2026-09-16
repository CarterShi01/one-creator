"""One ticket chain, crash recovery, commit point, and byte parity."""

from __future__ import annotations

import tempfile
from datetime import datetime, timezone
from pathlib import Path

from distribution.client.project_binding import ProjectBindingApplier, inspect_local_state
from distribution.client.state import ClientLayout
from oc_app.modules.project.adapters import ObjectDbProjectBindingRepository, ObjectDbProjectRepository
from oc_app.modules.project.application import ProjectApplication
from oc_app.modules.project.application.binding import ProjectBindingApplication, canonical_digest


class Goals:
    def list_areas(self) -> dict:
        return {"areas": [{"slug": "product", "status": "active"}]}

    def list_goals(self) -> dict:
        return {"goals": []}


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-project-binding-") as directory:
        base = Path(directory)
        db = base / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(db).initialize()
        root = base / "work"
        (root / ".git" / "info").mkdir(parents=True)
        (root / ".git" / "info" / "exclude").write_text("*.tmp\n", encoding="utf-8")
        project_repo = ObjectDbProjectRepository(db)
        project_api = ProjectApplication(project_repo, Goals(), clock=lambda: "2026-08-26T00:00:00Z")
        project_api.upsert_project(slug="demo", title="Demo", category="product", area="product",
                                   description="A shared Project binding test.")
        binding_repo = ObjectDbProjectBindingRepository(db)
        binding = ProjectBindingApplication(
            project_repo, binding_repo,
            actor_ref=lambda: "principal://founder", clock=lambda: "2026-08-26T00:00:00Z",
        )
        before = inspect_local_state(root)
        issued = binding.issue(
            project_slug="demo", root_fingerprint=before["root_fingerprint"],
            machine_ref="machine://hand-1", target_id="claude-code",
            expected_state_digest=before["state_digest"], request_digest="0" * 64,
            workflow_ref="adoption://run-1",
        )
        manifest = binding.manifest(ticket=issued["ticket"])["manifest"]
        layout = ClientLayout.resolve(base / "client")

        def crash(stage: str) -> None:
            if stage == ".oc/project.json":
                raise KeyboardInterrupt("simulated process death")

        try:
            ProjectBindingApplier(layout, fault=crash, machine_ref="machine://hand-1",
                                  target_ids={"claude-code"},
                                  clock=lambda: datetime(2026, 8, 26, tzinfo=timezone.utc)).apply(manifest, root=root)
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("fault injection did not interrupt binding")
        assert (root / ".oc" / "project.json").is_file()
        assert not (root / ".oc" / "project").exists(), "anchor must be the final commit point"

        receipt = ProjectBindingApplier(layout, machine_ref="machine://hand-1",
                                        target_ids={"claude-code", "codex"},
                                        clock=lambda: datetime(2026, 8, 26, tzinfo=timezone.utc)).apply(manifest, root=root)
        assert (root / ".oc" / "project").read_text(encoding="utf-8") == "demo\n"
        assert (root / ".git" / "info" / "exclude").read_text(encoding="utf-8") == "*.tmp\n/.oc/\n"
        assert binding.receipt(ticket=issued["ticket"], receipt=receipt) == receipt
        assert binding.receipt(ticket=issued["ticket"], receipt=receipt) == receipt

        first_bytes = ((root / ".oc" / "project").read_bytes(),
                       (root / ".oc" / "project.json").read_bytes())
        refreshed = inspect_local_state(root)
        second = binding.issue(
            project_slug="demo", root_fingerprint=refreshed["root_fingerprint"],
            machine_ref="machine://hand-1", target_id="codex",
            expected_state_digest=refreshed["state_digest"], request_digest="1" * 64,
        )
        second_manifest = binding.manifest(ticket=second["ticket"])["manifest"]
        second_receipt = ProjectBindingApplier(layout, machine_ref="machine://hand-1",
                                               target_ids={"claude-code", "codex"},
                                               clock=lambda: datetime(2026, 8, 26, tzinfo=timezone.utc)).apply(second_manifest, root=root)
        second_bytes = ((root / ".oc" / "project").read_bytes(),
                        (root / ".oc" / "project.json").read_bytes())
        assert first_bytes == second_bytes
        assert receipt["project_payload_digest"] == second_receipt["project_payload_digest"]
        assert canonical_digest(second_manifest["project_payload"]) == second_receipt["project_payload_digest"]
        assert binding.receipt(ticket=second["ticket"], receipt=second_receipt) == second_receipt
        assert binding_repo.has_applied_receipt(
            project_ref="project://demo", machine_ref="machine://hand-1",
            root_fingerprint=refreshed["root_fingerprint"],
        )
        with binding_repo._read() as connection:
            states = [row["state"] for row in connection.execute(
                "SELECT state FROM project_binding_ticket ORDER BY updated_at,ticket_id"
            ).fetchall()]
        assert states.count("applied") == 1 and states.count("revoked") == 1


def main() -> int:
    check()
    print("project binding: ticket, journal recovery, anchor commit point, and byte parity pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
