#!/usr/bin/env python3
"""Offline tests for production selection and policy gates."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
from unittest import mock

import yaml


ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ops.deploy import oc  # noqa: E402
from ops import generate_runtime  # noqa: E402


def main() -> int:
    base = oc.build_plan("core", [])
    assert base.host_mode == "converged"
    assert base.deployment_source == {
        "remote": "origin", "branch": "master", "require_clean": True,
        "require_remote_head": True,
    }
    assert base.deployment_strategy == {
        "mode": "replace-before-build",
        "build_parallelism": 1,
        "prune_build_cache": True,
        "reclaim_images": ["one-creator/happy-server:v3"],
        "legacy_compose_projects": {"agentgateway": ["agentgateway"]},
    }
    assert base.capacity["pre_replace_minimum_free_gib"] == 4
    assert base.capacity["post_replace_minimum_free_gib"] == 8
    assert base.capacity["pre_up_minimum_free_gib"] == 6
    assert base.capacity["targeted_build_minimum_free_gib"] == 1
    assert base.capacity["targeted_restart_minimum_free_gib"] == 0.25
    assert oc._capacity_evidence(base, "targeted_build")["disk_minimum_free_gib"] == 1
    assert oc._capacity_evidence(base, "targeted_restart")["disk_minimum_free_gib"] == 0.25
    assert base.capacity["recommended_free_gib"] == 12
    assert [project.id for project in base.projects] == [
        "one-creator", "team-hermes", "notebook-hermes", "agentgateway", "windows-bridges", "openviking"
    ]
    assert base.projects[0].profiles == ("work-v1",)
    assert set(base.required_env) >= {
        "API_SERVER_KEY", "OC_TS_IP", "OC_STORAGE_ROOT", "OC_NOTEBOOK_DIR", "HANDS_WORKSPACE",
        "OC_IDENTITY_ASSERTION_SECRET",
        "OC_OMNIGENT_POSTGRES_PASSWORD", "OC_OMNIGENT_ACCOUNTS_COOKIE_SECRET",
        "OC_OMNIGENT_INIT_ADMIN_PASSWORD",
        "OC_WINDOWS_HAND_IP",
        "OC_TEAM_HERMES_KEY", "OC_TEAM_TOKEN", "OC_TEAM_STATE_ROOT",
        "OC_NOTEBOOK_HERMES_KEY", "OC_NOTEBOOK_TOKEN", "OC_NOTEBOOK_MODEL_API_KEY",
        "OC_NOTEBOOK_HERMES_STATE_ROOT",
        "OC_CRON_HERMES_KEY", "OC_CRON_TOKEN", "OC_MESSAGE_PRODUCER_TOKEN",
        "OC_MESSAGE_RECIPIENT_REF",
        "OC_CRON_MODEL_API_KEY", "OC_CRON_STATE_ROOT",
        "OC_USAGE_OTEL_SOURCE",
        "OC_OPENVIKING_URL", "OC_OPENVIKING_API_KEY", "OC_OPENVIKING_ROOT_URI",
        "OC_OPENVIKING_CONFIG_FILE", "OC_OPENVIKING_UID", "OC_OPENVIKING_GID",
    }
    assert base.env_rules["hex_min_bytes"]["OC_OMNIGENT_ACCOUNTS_COOKIE_SECRET"] == 32
    assert base.post_apply == ("cron-schedules", "host-cron")
    assert base.managed_build_bases == (
        {
            "consumer_image": "one-creator/hermes-agent:cc",
            "base_image": "one-creator/hermes-agent:base",
            "source_id": "hermes-agent",
        },
        {
            "consumer_image": "one-creator/hermes-webui:cc",
            "base_image": "one-creator/hermes-webui:base",
            "source_id": "hermes-webui",
        },
    )
    assert set(base.required_commands) == {"git", "docker", "crontab"}
    assert len(base.managed_paths) == 6
    assert base.required_files == ("substrate/inference/router/config.yaml", "${OC_OPENVIKING_CONFIG_FILE}")
    assert "${OC_STORAGE_ROOT}/providers/openviking/home" in base.required_paths
    assert "${OC_STORAGE_ROOT}/providers/openviking/home" not in base.managed_paths
    provider_probe = next(probe for probe in base.functional_probes if probe["id"] == "openviking-ready")
    assert "feature" not in provider_probe
    cointent_probe = next(
        probe for probe in base.functional_probes if probe["id"] == "agentgateway-cointent"
    )
    assert cointent_probe["timeout_seconds"] == 15
    probe_response = mock.MagicMock()
    probe_response.status = 200
    probe_response.__enter__.return_value = probe_response
    with mock.patch.object(
        oc.urllib.request, "urlopen", return_value=probe_response,
    ) as probe_open:
        assert oc._http_probe({
            "id": "slow-mcp", "kind": "mcp", "url": "http://127.0.0.1/mcp",
            "timeout_seconds": 15,
        }, ROOT / ".env")[0] == 200
    assert probe_open.call_args.kwargs["timeout"] == 15
    assert all("test" not in project.profiles for project in base.projects)

    content = oc.build_plan("core", ["information-connectors"])
    assert content.projects[0].profiles == ("work-v1", "langbot", "rsshub")
    assert len(content.projects[0].compose_files) == 3

    complete = oc.build_plan("core", ["all"])
    assert {project.id for project in complete.projects} == {
        "one-creator", "team-hermes", "notebook-hermes", "information-hermes", "agentgateway", "happy", "windows-bridges", "openviking"
    }
    assert "n8n" in complete.projects[0].profiles
    gateway = next(project for project in complete.projects if project.id == "agentgateway")
    assert gateway.profiles == ("l3",)
    assert set(complete.required_env) >= {
        "OC_HAPPY_PUBLIC_URL", "OC_HAPPY_TAILSCALE_IP", "L3_HOST_IP",
        "OC_INFORMATION_HERMES_KEY", "OC_INFORMATION_TOKEN", "OC_INFORMATION_STATE_ROOT",
    }
    assert "${OC_TAILSCALE_RUN_DIR:-/var/run/tailscale}" in complete.required_paths
    assert set(complete.source_ids) == {"hermes-agent", "hermes-webui", "omnigent", "contexture", "happy"}
    assert {probe["feature"] for probe in complete.functional_probes if probe.get("feature")} == {
        "information-hermes", "n8n", "information-connectors", "happy-relay", "l3-bridges"
    }
    assert not oc._floating_images(complete)

    try:
        oc.build_plan("core", ["does-not-exist"])
    except oc.DeployError as error:
        assert "unknown features" in str(error)
    else:
        raise AssertionError("unknown feature was accepted")

    oc.preflight(base, ROOT / ".env", offline=True, require_sources=False)

    # Online policy behavior is exercised without contacting Docker: all host
    # commands are stubbed, while environment/path validation remains real.
    required = set(base.required_env)
    for _, spec in oc._service_models(base):
        for match in generate_runtime.ENV_REF.finditer(yaml.safe_dump(spec)):
            name, operator = match.groups()
            if operator in (None, ":?", "?"):
                required.add(name)
    with tempfile.TemporaryDirectory(prefix="oc-deploy-plan-", dir="/tmp") as raw:
        fixture = Path(raw)
        original_state = oc.STATE
        oc.STATE = fixture / "state"
        assert not oc._valid_deployment_receipt(base)
        oc.STATE.mkdir()
        (oc.STATE / "deployment-receipt.json").write_text(json.dumps({
            "schema": "oc.deployment-receipt/1",
            "selection": {"environment": "core"},
            "evidence": [{"ok": True}],
        }), encoding="utf-8")
        assert oc._valid_deployment_receipt(base)
        (oc.STATE / "deployment-receipt.json").write_text(json.dumps({
            "schema": "oc.deployment-receipt/1",
            "scope": {"mode": "targeted"},
            "selection": {"environment": "core"},
            "evidence": [{"ok": True}],
        }), encoding="utf-8")
        assert not oc._valid_deployment_receipt(base)
        (oc.STATE / "deployment-receipt.json").write_text(json.dumps({
            "schema": "oc.deployment-receipt/1",
            "selection": {"environment": "core"},
            "evidence": [{"ok": False}],
        }), encoding="utf-8")
        assert not oc._valid_deployment_receipt(base)
        oc.STATE = original_state
        values = {name: "selftest-value-long-enough-for-policy" for name in required}
        values.update({
            "OC_STORAGE_ROOT": str(fixture / "storage"),
            "OC_NOTEBOOK_DIR": str(fixture / "notebook"),
            "HANDS_WORKSPACE": str(fixture / "hands"),
            "OC_TAILSCALE_RUN_DIR": str(fixture),
            "OC_TEAM_STATE_ROOT": str(fixture / "team-hermes"),
            "OC_NOTEBOOK_HERMES_STATE_ROOT": str(fixture / "notebook-hermes"),
            "OC_CRON_STATE_ROOT": str(fixture / "cron-hermes"),
            "OC_TEAM_TOKEN": "team-token-long-enough-for-policy",
            "OC_CRON_TOKEN": "cron-token-long-enough-for-policy",
            "OC_NOTEBOOK_TOKEN": "notebook-token-long-enough-for-policy",
            "OC_INFORMATION_TOKEN": "information-token-long-enough-for-policy",
            "OC_OMNIGENT_ACCOUNTS_COOKIE_SECRET": "ab" * 32,
            "OC_MESSAGE_PRODUCER_TOKEN": "producer-token-long-enough-for-policy",
            "OC_MESSAGE_RECIPIENT_REF": "principal://selftest-owner",
            "OC_OPENVIKING_CONFIG_FILE": str(fixture / "openviking.json"),
            "OC_OPENVIKING_UID": "1000",
            "OC_OPENVIKING_GID": "1000",
            "OC_OPENVIKING_URL": "http://127.0.0.1:1933",
            "OC_OPENVIKING_ROOT_URI": "viking://resources/test",
        })
        (fixture / "openviking.json").write_text("{}", encoding="utf-8")
        (fixture / "storage/providers/openviking/home").mkdir(parents=True)
        values["OC_APP_TOKENS_JSON"] = json.dumps({values["OC_TEAM_TOKEN"]: {
            "subject": "team-hermes", "scopes": ["oc:mcp"],
            "claims": {"credential_kind": "hand", "team_ops": True,
                       "permissions": ["team.optimize"]},
        }, values["OC_CRON_TOKEN"]: {
            "subject": "cron-hermes", "scopes": ["oc:mcp"],
            "claims": {"credential_kind": "hand", "roles": ["hand"],
                       "projects": ["one-creator"], "permissions": ["team.optimize"]},
        }, values["OC_NOTEBOOK_TOKEN"]: {
            "subject": "notebook-hermes", "scopes": ["oc:mcp"],
            "claims": {"credential_kind": "hand", "roles": ["hand"],
                       "contexture_select": ["notebook", "team/notebook-editor"]},
        }, values["OC_INFORMATION_TOKEN"]: {
            "subject": "information-hermes", "scopes": ["oc:mcp"],
            "claims": {"credential_kind": "hand", "roles": ["hand"],
                       "permissions": ["information.manage"],
                       "contexture_select": ["information", "team", "goal", "project", "work", "notebook", "memory"]},
        }, values["OC_MESSAGE_PRODUCER_TOKEN"]: {
            "subject": "idea-factory-daily",
            "claims": {"credential_kind": "producer", "producer_id": "idea_factory.daily"},
        }})
        env_file = fixture / ".env"
        env_file.write_text(
            "".join(f"{name}={value}\n" for name, value in sorted(values.items())),
            encoding="utf-8",
        )
        calls: list[list[str]] = []

        def record(command: list[str], *, capture: bool = False) -> str:
            calls.append(command)
            return ""

        healthy_git = {
            "mode": "converged", "branch": "master", "expected_branch": "master",
            "head": "abc", "remote_ref": "refs/remotes/origin/master",
            "remote_head": "abc", "dirty_paths": [],
            "checks": {"branch": True, "remote_head": True, "clean": True}, "ok": True,
        }
        healthy_capacity = {
            "phase": "pre_replace", "disk_path": "/", "disk_free_gib": 12.0,
            "disk_minimum_free_gib": 4.0, "disk_recommended_free_gib": 12.0,
            "memory_total_gib": 8.0, "memory_minimum_gib": 7.0,
            "cpu_count": 2, "cpu_minimum_count": 2,
            "checks": {"disk": True, "memory": True, "cpu": True}, "ok": True,
        }
        with mock.patch.object(oc, "_run", record), mock.patch.object(
            oc.shutil, "which", lambda name: f"/usr/bin/{name}"
        ), mock.patch.object(oc, "_git_evidence", lambda plan: healthy_git), mock.patch.object(
            oc, "_capacity_evidence", lambda plan, phase="pre_replace": {**healthy_capacity, "phase": phase}
        ), mock.patch.dict(oc.os.environ, {}, clear=True):
            original_root = oc.ROOT
            oc.ROOT = fixture
            router_config = fixture / "substrate/inference/router/config.yaml"
            router_config.parent.mkdir(parents=True)
            router_config.write_text("host: 0.0.0.0\n", encoding="utf-8")
            oc.preflight(base, env_file, offline=False, require_sources=False)
            path_evidence = oc._prepare_managed_paths(base, env_file)
            assert len(path_evidence) == 6
            hook_evidence = oc._post_apply(base, env_file)
            assert [item["hook"] for item in hook_evidence] == ["cron-schedules", "host-cron"]
            assert any("cron-hermes" in command for command in calls)
            assert any(
                "python -m oc_app.modules.schedule.adapters.adopt_system_jobs "
                "--database /var/lib/one-creator/storage/state/oc.db"
                in " ".join(command)
                for command in calls
            )
            assert any("retire_conversation_jobs.py" in " ".join(command) for command in calls)
            assert any("reconcile_host_cron.py" in " ".join(command) for command in calls)

            invalid_team_entry = json.loads(values["OC_APP_TOKENS_JSON"])
            invalid_team_entry[values["OC_TEAM_TOKEN"]]["claims"].pop("credential_kind")
            values["OC_APP_TOKENS_JSON"] = json.dumps(invalid_team_entry)
            env_file.write_text(
                "".join(f"{name}={value}\n" for name, value in sorted(values.items())),
                encoding="utf-8",
            )
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "OC_TEAM_TOKEN -> OC_APP_TOKENS_JSON Team Hand grant" in str(error)
            else:
                raise AssertionError("invalid Team Hermes Hand credential was accepted")
            invalid_team_entry[values["OC_TEAM_TOKEN"]]["claims"]["credential_kind"] = "hand"
            values["OC_APP_TOKENS_JSON"] = json.dumps(invalid_team_entry)

            invalid_notebook_entry = json.loads(values["OC_APP_TOKENS_JSON"])
            invalid_notebook_entry[values["OC_NOTEBOOK_TOKEN"]]["claims"].pop(
                "contexture_select"
            )
            values["OC_APP_TOKENS_JSON"] = json.dumps(invalid_notebook_entry)
            env_file.write_text(
                "".join(f"{name}={value}\n" for name, value in sorted(values.items())),
                encoding="utf-8",
            )
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "OC_NOTEBOOK_TOKEN -> OC_APP_TOKENS_JSON Notebook Hand grant" in str(error)
            else:
                raise AssertionError("unbounded Notebook Hermes Hand credential was accepted")
            invalid_notebook_entry[values["OC_NOTEBOOK_TOKEN"]]["claims"][
                "contexture_select"
            ] = ["notebook", "team/notebook-editor"]
            values["OC_APP_TOKENS_JSON"] = json.dumps(invalid_notebook_entry)

            invalid_information_entry = json.loads(values["OC_APP_TOKENS_JSON"])
            invalid_information_entry[values["OC_INFORMATION_TOKEN"]]["claims"][
                "permissions"
            ] = []
            values["OC_APP_TOKENS_JSON"] = json.dumps(invalid_information_entry)
            env_file.write_text(
                "".join(f"{name}={value}\n" for name, value in sorted(values.items())),
                encoding="utf-8",
            )
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "OC_INFORMATION_TOKEN -> OC_APP_TOKENS_JSON Information Hand grant" in str(error)
            else:
                raise AssertionError("unscoped Information Hermes Hand credential was accepted")
            invalid_information_entry[values["OC_INFORMATION_TOKEN"]]["claims"][
                "permissions"
            ] = ["information.manage"]
            values["OC_APP_TOKENS_JSON"] = json.dumps(invalid_information_entry)

            values["OC_MESSAGE_RECIPIENT_REF"] = "carter"
            env_file.write_text(
                "".join(f"{name}={value}\n" for name, value in sorted(values.items())),
                encoding="utf-8",
            )
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "OC_MESSAGE_RECIPIENT_REF -> canonical principal:// reference" in str(error)
            else:
                raise AssertionError("non-canonical Message recipient was accepted")
            values["OC_MESSAGE_RECIPIENT_REF"] = "principal://selftest-owner"

            values["HANDS_WORKSPACE"] = "relative/hands"
            env_file.write_text(
                "".join(f"{name}={value}\n" for name, value in sorted(values.items())),
                encoding="utf-8",
            )
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "managed paths must be absolute" in str(error)
            else:
                raise AssertionError("relative managed path was accepted")
            oc.ROOT = original_root

        with mock.patch.object(oc, "_git_evidence", lambda plan: healthy_git), mock.patch.object(
            oc, "_capacity_evidence", lambda plan, phase="pre_replace": {**healthy_capacity, "phase": phase}
        ), mock.patch.dict(oc.os.environ, {}, clear=True):
            report = oc.readiness(base, env_file)
        assert report["host_mode"] == "converged"
        assert report["git"]["ok"]
        assert report["capacity"]["ok"]
        assert all(report["environment_values_present"].values())
        assert report["environment_policy"]["ok"]
        assert all("selftest-value" not in str(value) for value in report.values())

        bad_git = {**healthy_git, "ok": False, "checks": {**healthy_git["checks"], "clean": False}}
        with mock.patch.object(oc, "_git_evidence", lambda plan: bad_git):
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "deployment source policy failed" in str(error)
            else:
                raise AssertionError("dirty deployment source was accepted")

        bad_capacity = {
            **healthy_capacity, "ok": False,
            "checks": {**healthy_capacity["checks"], "disk": False},
            "disk_free_gib": 2.0,
        }
        with mock.patch.object(oc, "_git_evidence", lambda plan: healthy_git), mock.patch.object(
            oc, "_capacity_evidence", lambda plan, phase="pre_replace": {**bad_capacity, "phase": phase}
        ):
            try:
                oc.preflight(base, env_file, offline=False, require_sources=False)
            except oc.DeployError as error:
                assert "host capacity policy failed" in str(error)
            else:
                raise AssertionError("insufficient deployment capacity was accepted")

        def image_run(command: list[str], *, capture: bool = False) -> str:
            if command[:3] == ["docker", "image", "inspect"]:
                return json.dumps([{
                    "Id": "sha256:image-id",
                    "RepoTags": ["example/service:1"],
                    "RepoDigests": ["example/service@sha256:digest"],
                }])
            if command[-2:] == ["config", "--images"]:
                return "example/service:1\n"
            raise AssertionError(f"unexpected image evidence command: {command}")

        with mock.patch.object(oc, "_run", image_run):
            images = oc._image_evidence(base, env_file)
        assert images[0]["id"] == "sha256:image-id"
        assert images[0]["repo_digests"] == ["example/service@sha256:digest"]

        replacement_calls: list[list[str]] = []

        def replacement_run(command: list[str], *, capture: bool = False) -> str:
            replacement_calls.append(command)
            if command[-3:] == ["config", "--format", "json"]:
                return json.dumps({
                    "services": {
                        "built": {"build": {"context": "."}},
                        "pulled": {"image": "example/pulled:1"},
                    },
                })
            return ""

        removed_images: list[str] = []
        post_replace_capacity = {
            **healthy_capacity,
            "phase": "post_replace",
            "disk_minimum_free_gib": 8.0,
        }
        with mock.patch.object(oc, "_run", replacement_run), mock.patch.object(
            oc, "_remove_image_if_present",
            lambda reference: removed_images.append(reference) or {
                "hook": "replace-image", "image": reference, "removed": True, "ok": True,
            },
        ), mock.patch.object(
            oc, "_capacity_evidence",
            lambda plan, phase="pre_replace": post_replace_capacity,
        ):
            replacement_evidence = oc._replace_before_build(base, env_file)
        down_calls = [command for command in replacement_calls if "down" in command]
        assert any("agentgateway" in command for command in down_calls)
        assert any("one-creator-agentgateway" in command for command in down_calls)
        assert any("one-creator" in command for command in down_calls)
        assert all("--remove-orphans" not in command for command in down_calls)
        assert all("--volumes" not in command and "-v" not in command for command in down_calls)
        assert ["docker", "builder", "prune", "--all", "--force"] in replacement_calls
        assert "one-creator-built" in removed_images
        assert "one-creator/happy-server:v3" in removed_images
        assert "example/pulled:1" not in removed_images
        assert set(oc.BASE_BUILD_IMAGES) <= set(removed_images)
        assert any(item["hook"] == "post-replace-capacity" for item in replacement_evidence)

        build_calls: list[list[str]] = []
        compose_config = json.dumps({
            "services": {
                "built-a": {
                    "image": "example/built:1",
                    "build": {"context": "/tmp/a", "dockerfile": "Dockerfile"},
                },
                "built-a-alias": {
                    "image": "example/built:1",
                    "build": {"context": "/tmp/a", "dockerfile": "Dockerfile"},
                },
                "built-b": {
                    "build": {"context": "/tmp/b", "dockerfile": "Dockerfile"},
                },
                "pulled": {"image": "example/pulled:1"},
            },
        })

        def build_run(command: list[str], *, capture: bool = False) -> str:
            build_calls.append(command)
            if command[-3:] == ["config", "--format", "json"]:
                return compose_config
            return ""

        pre_up_capacity = {
            **healthy_capacity,
            "phase": "pre_up",
            "disk_minimum_free_gib": 6.0,
        }
        with mock.patch.object(
            oc, "_run", build_run,
        ), mock.patch.object(
            oc, "_capacity_evidence", return_value=pre_up_capacity,
        ):
            build_evidence = oc._build_and_up(base, env_file, 123)
        build_commands = [command for command in build_calls if "build" in command]
        up_commands = [command for command in build_calls if "up" in command]
        assert len(build_commands) == 2
        assert len(up_commands) == len(base.projects)
        assert all(command[-2] == "build" for command in build_commands)
        assert all("--parallel" not in command for command in build_commands)
        assert all("--parallel" in command and "1" in command for command in up_commands)
        assert all("--no-build" in command and "--build" not in command for command in up_commands)
        assert all("--remove-orphans" not in command for command in up_commands)
        assert all(
            item["parallelism"] == 1
            for item in build_evidence if "parallelism" in item
        )
        first_up = min(build_calls.index(command) for command in up_commands)
        assert build_calls.index(["docker", "image", "prune", "--force"]) < first_up
        assert build_calls.index(["docker", "builder", "prune", "--all", "--force"]) < first_up
        assert any(item["hook"] == "pre-up-capacity" for item in build_evidence)

        selected_images = oc._requested_images([
            "one-creator/oc-app:0119,one-creator/hermes-agent:cc",
            "one-creator/oc-app:0119",
        ])
        assert selected_images == (
            "one-creator/oc-app:0119", "one-creator/hermes-agent:cc",
        )

        def target_resolution_run(command: list[str], *, capture: bool = False) -> str:
            project_name = command[command.index("-p") + 1]
            services = {
                "one-creator": {
                    "oc-app": {"image": "one-creator/oc-app:0119"},
                    "oc-architecture": {"image": "one-creator/oc-app:0119"},
                    "hermes-agent": {"image": "one-creator/hermes-agent:cc"},
                },
                "one-creator-team-hermes": {
                    "team-hermes": {"image": "one-creator/hermes-agent:cc"},
                },
                "one-creator-notebook-hermes": {
                    "notebook-hermes": {"image": "one-creator/hermes-agent:cc"},
                },
            }.get(project_name, {})
            return json.dumps({"services": services})

        with mock.patch.object(oc, "_run", target_resolution_run):
            targets = oc._image_targets(base, env_file, selected_images)
            try:
                oc._image_targets(base, env_file, ("one-creator/derper:cc",))
            except oc.DeployError as error:
                assert "unknown --image target" in str(error)
            else:
                raise AssertionError("excluded DERP image was accepted")
        assert targets == {
            "one-creator": ("oc-app", "oc-architecture", "hermes-agent"),
            "team-hermes": ("team-hermes",),
            "notebook-hermes": ("notebook-hermes",),
        }

        targeted_calls: list[list[str]] = []

        def targeted_run(command: list[str], *, capture: bool = False) -> str:
            targeted_calls.append(command)
            if command[-3:] == ["config", "--format", "json"]:
                shared = {"image": "example/shared:1", "build": {"context": "."}}
                project_name = command[command.index("-p") + 1]
                service = "oc-app" if project_name == "one-creator" else "team-hermes"
                return json.dumps({"services": {service: shared}})
            return ""

        with mock.patch.object(oc, "_run", targeted_run):
            targeted_evidence = oc._image_build_and_up(
                base, env_file,
                {"one-creator": ("oc-app",), "team-hermes": ("team-hermes",)},
                ("example/shared:1",), 120, acquire=True, force_recreate=True,
            )
        assert len([command for command in targeted_calls if "build" in command]) == 1
        targeted_up = [command for command in targeted_calls if "up" in command]
        assert len(targeted_up) == 2
        assert all("--no-deps" in command for command in targeted_up)
        assert all("--force-recreate" in command for command in targeted_up)
        assert targeted_up[0][-1:] == ["oc-app"]
        assert targeted_up[1][-1:] == ["team-hermes"]
        assert all("down" not in command for command in targeted_calls)
        assert all(command[:3] != ["docker", "image", "rm"] for command in targeted_calls)
        assert {item["service"] for item in targeted_evidence if item["hook"] == "image-up"} == {
            "oc-app", "team-hermes",
        }
        assert all(
            item["force_recreate"] is True
            for item in targeted_evidence if item["hook"] == "image-up"
        )

        team_project = next(project for project in base.projects if project.id == "team-hermes")
        team_prefix = oc._compose_prefix(team_project, env_file)
        base_build_calls: list[list[str]] = []

        def base_build_run(command: list[str], *, capture: bool = False) -> str:
            base_build_calls.append(command)
            if command == [*team_prefix, "config", "--format", "json"]:
                return json.dumps({"services": {"team-hermes": {
                    "image": "one-creator/hermes-agent:cc",
                    "build": {"context": "../../../hermes/build/agent"},
                }}})
            return ""

        fake_lock = mock.Mock()
        fake_lock.id = "hermes-agent"
        with (
            mock.patch.object(oc, "_run", base_build_run),
            mock.patch.object(oc.source_manager, "load_locks", return_value=[fake_lock]),
            mock.patch.object(oc.source_manager, "materialize", return_value=Path("/tmp/hermes-source")),
        ):
            prerequisite_evidence = oc._image_base_builds(
                base, ("one-creator/hermes-agent:cc",),
            )
        assert base_build_calls[-1] == [
            "docker", "build", "-t", "one-creator/hermes-agent:base", "/tmp/hermes-source",
        ]
        assert prerequisite_evidence[0]["hook"] == "image-base-build"

    outputs = generate_runtime.compile_environment("core")
    assert all("/core/" in path or path.endswith("ops/compose/stack.yml") for path in outputs)
    stack = yaml.safe_load(next(
        content for path, content in outputs.items() if path.endswith("ops/compose/stack.yml")
    ))
    assert "./hermes:/one-creator/hermes:ro" in stack["services"]["hermes-agent"]["volumes"]
    assert "./hands:/one-creator/hands:ro" in stack["services"]["otel-ingest"]["volumes"]
    assert "./hermes:/one-creator/hermes:ro" in stack["services"]["otel-ingest"]["volumes"]
    assert "./hands:/one-creator/hands:ro" in stack["services"]["information-delivery-worker"]["volumes"]
    assert "./hermes:/one-creator/hermes:ro" in stack["services"]["information-delivery-worker"]["volumes"]
    contexture_lock = next(
        item for item in oc.source_manager.load_locks("core")
        if item.id == "contexture"
    )
    contexture_mount = (
        "./" + str(contexture_lock.build_path.relative_to(ROOT))
        + ":/opt/contexture:ro"
    )
    assert contexture_mount in stack["services"]["information-delivery-worker"]["volumes"]
    assert "/opt/contexture" in stack["services"]["information-delivery-worker"]["environment"][1]
    oc_app_environment = stack["services"]["oc-app"]["environment"]
    assert any(value.startswith("OC_IDENTITY_ASSERTION_SECRET=") for value in oc_app_environment)
    assert "OC_IDENTITY_ISSUER=${OC_IDENTITY_ISSUER:-https://api.workos.com/}" in oc_app_environment
    assert "./hands:/one-creator/hands:ro" in stack["services"]["oc-architecture"]["volumes"]
    assert "./hermes:/one-creator/hermes:ro" in stack["services"]["oc-work-automation"]["volumes"]
    assert stack["services"]["hermes-webui"]["depends_on"]["hermes-agent-source-preparer"]["condition"] == "service_healthy"
    automation_dockerfile = (ROOT / "automation/runtime/Dockerfile").read_text(encoding="utf-8")
    assert "pywebpush" in automation_dockerfile
    assert "fastapi==0.139.0" in automation_dockerfile
    assert "httpx2==2.12.0" in automation_dockerfile
    assert "mcp==2.1.1" in automation_dockerfile
    assert "mcp-types==2.1.1" in automation_dockerfile
    dockerignore_rules = {
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert not {
        "automation/prefect_control.py",
        "automation/prefect_flows.py",
    } & dockerignore_rules
    release_script = (ROOT / "tools/release-cockpit.sh").read_text(encoding="utf-8")
    stop_cron = release_script.index("docker compose stop cron-hermes")
    restart_core = release_script.index(
        "docker compose restart omnigent-server oc-work-automation hermes-agent oc-app otel-ingest"
    )
    authenticated_ready = release_script.index(
        'wait_auth_get "$OC_COCKPIT_TOKEN" "http://$TS_IP:8932/v1/projects"'
    )
    start_cron = release_script.index("docker compose up -d cron-hermes")
    assert stop_cron < restart_core < authenticated_ready < start_cron
    assert 'wait_container_healthy oc-work-automation "Work automation"' in release_script
    assert 'wait_container_healthy oc-otel-ingest "Telemetry ingest"' in release_script
    assert 'wait_container_healthy oc-cron-hermes "Cron Hermes"' in release_script
    application_dockerfile = (
        ROOT / "distribution/package/oc_app/Dockerfile"
    ).read_text(encoding="utf-8")
    assert "fastapi==0.139.0" in application_dockerfile
    secret_refs = next(content for path, content in outputs.items() if path.endswith("secret-refs.json"))
    assert '"OC_ACCOUNT_SESSION_SECRET"' in secret_refs
    assert '"OC_IDENTITY_ASSERTION_SECRET"' in secret_refs
    with tempfile.TemporaryDirectory(prefix="oc-expand-", dir="/tmp") as raw:
        expansion_env = Path(raw) / ".env"
        expansion_env.write_text("OC_TEST_HOST=127.0.0.1\nOC_TEST_EMPTY=\n", encoding="utf-8")
        assert oc._expand("http://${OC_TEST_HOST:?host required}:8932", expansion_env) == "http://127.0.0.1:8932"
        assert oc._expand("${OC_TEST_EMPTY:-fallback}", expansion_env) == "fallback"
        assert oc._expand("${OC_TEST_EMPTY-fallback}", expansion_env) == ""
        try:
            oc._expand("${OC_TEST_MISSING:?missing test value}", expansion_env)
        except oc.DeployError as error:
            assert str(error) == "missing test value"
        else:
            raise AssertionError("required variable expansion accepted a missing value")
    print("Deployment plan selftest: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
