"""Live mock-backend smoke for the pinned SkillOpt-Sleep MCP provider."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path
from unittest import mock

from oc_app.modules.team.providers.skillopt_sleep import SkillOptSleepMCPProvider
from oc_app.modules.team.providers.skillopt_sleep import server


async def check() -> None:
    assert {tool.name for tool in server.TOOLS} == {
        "evolve_skill", "skill_history", "schedule_skill", "unschedule_skill",
    }
    assert not any("adopt" in tool.name for tool in server.TOOLS)
    with tempfile.TemporaryDirectory() as temp:
        workspace = Path(temp)
        provider = SkillOptSleepMCPProvider()
        target = provider.prepare(
            workspace, skill_name="research", body=b"# Research\n\nCheck sources.\n",
        )
        baseline = target.read_text(encoding="utf-8")
        tasks = workspace / "tasks.json"
        tasks.write_text(json.dumps({
            "format": "skillopt_sleep.tasks.v1", "project": "one-creator-team",
            "reviewed": True, "tasks": [
                {"id": "train-1", "project": "one-creator-team", "intent": "Find source",
                 "outcome": "unknown", "reference_kind": "reference", "reference": "source",
                 "judge": {}, "tags": ["research"], "source_sessions": [], "split": "train"},
                {"id": "val-1", "project": "one-creator-team", "intent": "Check source",
                 "outcome": "unknown", "reference_kind": "reference", "reference": "source",
                 "judge": {}, "tags": ["research"], "source_sessions": [], "split": "val"},
            ],
        }), encoding="utf-8")
        result = await provider.run(
            workspace=workspace, target=target, tasks_file=tasks, backend="mock",
            model="", max_tasks=10, edit_budget=2, dry_run=False,
        )
        assert result["status"] in {"candidate", "no_change"}
        assert target.read_text(encoding="utf-8") == baseline, "SkillOpt mutated the live workspace Skill"
        history = await provider.history(workspace=workspace)
        assert history and history[0]["stage_id"] == result["stage_id"]

        fake_bin = workspace / "bin"
        fake_bin.mkdir()
        fake_crontab = workspace / "crontab.txt"
        executable = fake_bin / "crontab"
        executable.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"-l\" ]; then\n"
            "  [ ! -f \"$FAKE_CRONTAB\" ] || cat \"$FAKE_CRONTAB\"\n"
            "  exit 0\n"
            "fi\n"
            "if [ \"$1\" = \"-\" ]; then cat > \"$FAKE_CRONTAB\"; exit 0; fi\n"
            "exit 2\n",
            encoding="utf-8",
        )
        executable.chmod(0o700)
        environment = {
            "PATH": os.fspath(fake_bin) + os.pathsep + os.environ.get("PATH", ""),
            "FAKE_CRONTAB": os.fspath(fake_crontab),
        }
        with mock.patch.dict(os.environ, environment, clear=False):
            scheduled = server._schedule({
                "project": str(workspace), "target_skill_path": str(target),
                "tasks_file": str(tasks), "backend": "mock", "model": "",
                "max_tasks": 10, "edit_budget": 2, "hour": 3, "minute": 17,
            })
            assert scheduled["installed"] is True
            cron = fake_crontab.read_text(encoding="utf-8")
            assert "--tasks-file" in cron and "--target-skill-path" in cron
            assert "auto-adopt" not in cron
            removed = server._unschedule({"project": str(workspace)})
            assert removed["removed"] is True
            assert "project-sha256=" not in fake_crontab.read_text(encoding="utf-8")


def main() -> int:
    asyncio.run(check())
    print("SkillOpt-Sleep MCP: pinned engine, stage-only run, history, and cron wrapper pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
