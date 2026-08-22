"""Team declaration writes preserve surrounding comments and roll back failures."""

from __future__ import annotations

import asyncio
import tempfile
from pathlib import Path

from contexture.core.model.system_api import Refused, SystemAPI
from contexture.server.application import compile_parts

from oc_app.channels import OneCreatorChannels
from oc_app.domains.team.controllers.role import TeamRole
from oc_app.domains.team.infrastructure import TeamDeclarationError, TeamDeclarationWriter


ROSTER = """# roster reasoning survives entry edits\nteam: oc\nroles:\n- name: existing\n  labels: {hand: hermes, project: \"*\"}\n  description: Existing role\n"""
CATALOG = """# catalog reasoning survives entry edits\nresources:\n- name: existing-skill\n  labels: {kind: skill, hand: \"*\", project: \"*\"}\n  description: Existing resource\n"""


async def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-app-team-write-") as directory:
        root = Path(directory); roster, catalog = root / "roster.yaml", root / "catalog.yaml"
        roster.write_text(ROSTER, encoding="utf-8"); catalog.write_text(CATALOG, encoding="utf-8")
        writer = TeamDeclarationWriter(roster, catalog)
        api = SystemAPI(compile_parts(name="team-write-domain", roots=(TeamRole,),
            channels=OneCreatorChannels(team_declaration_writer=writer)).disclosure)
        role = await api.invoke("team/upsert-role", {"name": "existing", "description": "Revised role"})
        resource = await api.invoke("team/upsert-resource", {"name": "new-skill", "labels": {"kind": "skill", "hand": "*", "project": "*"}, "description": "New resource"})
        assert not role["created"] and resource["created"]
        assert roster.read_text(encoding="utf-8").startswith("# roster reasoning survives")
        assert catalog.read_text(encoding="utf-8").startswith("# catalog reasoning survives")
        before = roster.read_text(encoding="utf-8")
        failing = TeamDeclarationWriter(roster, catalog, post_validate=lambda: (_ for _ in ()).throw(RuntimeError("cross-file failure")))
        try:
            failing.upsert_role("existing", description="must roll back")
        except RuntimeError:
            pass
        else:
            raise AssertionError("cross-file validator failure was accepted")
        assert roster.read_text(encoding="utf-8") == before
        try:
            await api.invoke("team/upsert-role", {"name": "bad", "labels": {"project": "*"}, "description": "bad"})
        except Exception as error:
            assert isinstance(error.__cause__, TeamDeclarationError)
        else:
            raise AssertionError("Role without labels.hand was accepted")
        try:
            await api.invoke_read_only("team/upsert-resource", {"name": "no", "labels": {"kind": "skill"}, "description": "no"})
        except Refused:
            pass
        else:
            raise AssertionError("read-only gateway accepted Team write")


def main() -> int:
    asyncio.run(check())
    print("oc_app Team: comment-preserving declaration writes, schema, and rollback pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
