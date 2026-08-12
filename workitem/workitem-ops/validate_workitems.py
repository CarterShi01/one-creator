#!/usr/bin/env python3
"""Validate WorkItem contracts and optional manifest files."""

import argparse
import copy
import glob
import importlib
import importlib.util
import json
import os
import runpy
import sys

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
WORKITEM_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(WORKITEM_DIR)
GENERATOR = os.path.join(WORKITEM_DIR, "materialize", "compile", "gen-contracts.py")
CONTRACT = os.path.join(WORKITEM_DIR, ".gen", "workitem-contract.v1.json")
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from workitem import api  # noqa: E402


def citizen_module(dotted):
    """Citizens already on the object model are imported as packages.

    Not through `public_api`'s load-by-path: that aliasing exists to dodge the
    flat `project`/`team` modules inside brain-mcp, which `goal` does not have,
    and `goal/model.py` does `from domain import …`, which load-by-path cannot
    resolve because it never puts the repo root on sys.path.
    """
    if REPO_DIR not in sys.path:
        sys.path.insert(0, REPO_DIR)
    return importlib.import_module(dotted)


def public_api(alias, *parts):
    path = os.path.join(REPO_DIR, *parts)
    spec = importlib.util.spec_from_file_location(alias, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def authorities():
    project_model = citizen_module("project.model")   # the read gate is the class
    goal_model = citizen_module("goal.model")      # the read gate is the class
    team_api = public_api("wi_team_api", "team", "materialize", "api.py")
    infra_api = public_api("wi_infra_api", "infra", "api.py")
    return {
        "project_refs": project_model.Project.refs(),
        "goal_refs": {"goal://%s" % slug for slug in goal_model.Goal.keys()},
        "role_refs": set(team_api.agents()),
        "hand_refs": infra_api.hand_refs(),
        "workflow_refs": {
            "workflow://%s" % ((yaml.safe_load(open(path, encoding="utf-8")) or {}).get("name")
                                or ((yaml.safe_load(open(path, encoding="utf-8")) or {}).get("meta") or {}).get("name")
                                or os.path.splitext(os.path.basename(path))[0])
            for path in glob.glob(os.path.join(REPO_DIR, "workflows", "*.yaml"))
        },
    }


def fixture():
    return {
        "schema_version": 1,
        "id": "wi_fixture01",
        "project_ref": "project://one-creator",
        "title": "Fixture WorkItem",
        "objective": "Prove the WorkItem contract",
        "goal_refs": [],
        "success_criteria": ["all checks pass"],
        "constraints": [],
        "labels": {
            "kind": "feature", "intent": "build", "source": "founder",
            "impact": "medium", "urgency": "normal", "risk": "low",
            "horizon": "this-cycle", "tags": [],
        },
        "context": {
            "root_ref": "work://one-creator/wi_fixture01-contract",
            "revision": None,
        },
        "execution_policy": {
            "coordinator_role_ref": "agent://cto",
            "required_role_refs": ["agent://dev"],
            "allowed_role_refs": ["agent://cto", "agent://dev"],
            "preferred_hand_refs": ["hand://cc-core"],
            "allowed_hand_refs": ["hand://cc-core"],
            "workflow_ref": None,
        },
        "runtime": {
            "board_ref": "kanban://one-creator/wi_fixture01-contract",
            "root_card_ref": None,
            "binding_state": "pending",
            "last_error": None,
        },
        "artifact_index_ref": None,
        "status": "active",
        "created_by_ref": "principal://founder",
        "created_at": "2026-07-30T00:00:00Z",
        "updated_at": "2026-07-30T00:00:00Z",
        "revision": 1,
    }


def selftest():
    failures = []

    def check(name, condition):
        print(("PASS" if condition else "FAIL") + " " + name)
        if not condition:
            failures.append(name)

    refs = {
        "project_refs": {"project://one-creator"},
        "goal_refs": {"goal://ship"},
        "role_refs": {"agent://cto", "agent://dev", "agent://qa"},
        "hand_refs": {"hand://cc-core", "hand://hermes-core"},
        "workflow_refs": {"workflow://cross-validate"},
    }
    good = fixture()
    check("minimal manifest", api.validation_errors(good, **refs) == [])
    check("ref round trip", api.parse_workitem_ref(
        api.workitem_ref(good["project_ref"], good["id"])) == (good["project_ref"], good["id"]))

    bad = copy.deepcopy(good); bad["project_ref"] = "project://missing"
    check("unknown Project fails", any("unknown project_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["goal_refs"] = ["goal://missing"]
    check("unknown Goal fails", any("unknown goal_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["execution_policy"]["required_role_refs"] = ["agent://qa"]
    check("required Role must be allowed", any("subset" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["execution_policy"]["preferred_hand_refs"] = ["hand://hermes-core"]
    check("preferred Hand must be allowed", any("subset" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["runtime"].update({
        "binding_state": "bound",
        "root_card_ref": "kanban://other/wi_fixture01-contract/1"})
    check("root Card must be on board", any("root_card_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad.update({"status": "accepted", "artifact_index_ref": None})
    check("accepted requires Artifact Index", any(
        "artifact_index_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["labels"]["kind"] = "epic"
    check("closed label rejects unknown value", any(
        "labels.kind" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["execution_policy"]["workflow_ref"] = "workflow://missing"
    check("unknown Workflow fails", any(
        "unknown workflow_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["context"]["root_ref"] = "repo://one-creator/../secret"
    check("fresh Context rejects repo:// and traversal", any(
        "context.root_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(good); bad["artifact_index_ref"] = (
        "work://other/wi_fixture01-contract/artifact-index.yaml")
    check("Artifact Index must stay in the Work Unit", any(
        "same Work Unit" in e for e in api.validation_errors(bad, **refs)))

    # ── Concern ledger. The first case is the machine proof of backward
    #    compatibility: the `good` fixture above carries none of the new fields
    #    and still reports zero errors, because `ask`/`ledger` are optional.
    compiled = copy.deepcopy(good)
    compiled["ask"] = {
        "verbatim": "把登录接口重构成 OAuth",
        "premises": ["现有 session 表可以照搬"],
        "not_this": ["不改前端登录页的视觉"],
    }
    compiled["ledger"] = [
        {"ref": "success:0", "verdict": "met", "one_line": "全部通过", "at": "2026-08-06T00:00:00Z"},
        {"ref": "premise:0", "verdict": "broken", "one_line": "session 表缺 provider 列",
         "acked": False, "at": "2026-08-06T00:01:00Z"},
        {"ref": "new", "verdict": "new", "one_line": "回调地址要按环境配",
         "at": "2026-08-06T00:02:00Z"},
    ]
    check("ask + ledger manifest", api.validation_errors(compiled, **refs) == [])

    bad = copy.deepcopy(compiled); bad["ledger"][2]["ref"] = "success:0"
    check("verdict new requires ref new", any(
        "requires ref 'new'" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(compiled); bad["ledger"][0]["ref"] = "new"
    check("ref new requires verdict new", any(
        "requires verdict 'new'" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(compiled); bad["ledger"][0]["ref"] = "success:9"
    check("ledger ref must be in range", any(
        "out of range" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(compiled); bad.pop("ask")
    check("premise ref without ask fails", any(
        "out of range" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(compiled); bad["ledger"][0]["acked"] = True
    check("only broken can be acked", any(
        "only broken" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(compiled); bad["ask"]["not_this"] = list(bad["success_criteria"])
    check("not_this must not restate success", any(
        "must not restate" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(compiled); bad["ledger"][0]["verdict"] = "maybe"
    check("ledger verdict is a closed set", any(
        "ledger" in e for e in api.validation_errors(bad, **refs)))

    # ── Context units in the central Memory space ────────────────────────────
    # The four location-state fields (`origin_hand_ref`/`locations`/`shared_at`/
    #   `shared_revision`) are gone: once Memory is centralized location is a
    #   constant, and those fields existed only because location was state. The
    #   four matching negative cases retired with them — those states are no
    #   longer possible, the validation was not relaxed.
    moved = copy.deepcopy(good)
    moved["context"] = {
        "root_ref": "work://one-creator/wi_fixture01-contract",
        "revision": None,
    }
    check("work:// Context unit", api.validation_errors(moved, **refs) == [])

    bad = copy.deepcopy(moved); bad["context"]["root_ref"] = "work://other/wi_fixture01-contract"
    check("work:// unit must belong to its Project", any(
        "must belong to project_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(moved); bad["context"]["root_ref"] = "work://one-creator/not-a-unit"
    check("work:// unit name must be <wi_id>-<slug>", any(
        "context.root_ref" in e for e in api.validation_errors(bad, **refs)))
    bad = copy.deepcopy(moved); bad["context"]["root_ref"] = "work://one-creator/wi_other-contract"
    check("work:// unit must be owned by this WorkItem id", any(
        "owned by this WorkItem id" in e for e in api.validation_errors(bad, **refs)))
    # Location state is fully removed: injecting it must be rejected by
    # additionalProperties:false, not silently accepted.
    bad = copy.deepcopy(moved); bad["context"]["locations"] = ["hand://cc-core"]
    check("退役的位置字段不得复活(additionalProperties:false 挡)",
          api.validation_errors(bad, **refs) != [])

    # After the fresh cutover the Artifact Index lives only in the current
    # Storage Work Unit.
    idx = copy.deepcopy(moved)
    idx["artifact_index_ref"] = "work://one-creator/wi_fixture01-contract/artifact-index.yaml"
    check("artifact_index_ref 只收当前 Work Unit 的 work:// 地址",
          api.validation_errors(idx, **refs) == [])
    idx2 = copy.deepcopy(moved)
    idx2["artifact_index_ref"] = "work://one-creator/wi_fixture01-other/artifact-index.yaml"
    check("artifact_index_ref 必须留在同一个 Work Unit", any(
        "same Work Unit" in e
        for e in api.validation_errors(idx2, **refs)))
    idx3 = copy.deepcopy(moved)
    idx3["artifact_index_ref"] = "work://one-creator/wi_fixture01-contract/index.yaml"
    check("artifact_index_ref 必须使用规范文件名",
          any("artifact_index_ref" in e for e in api.validation_errors(idx3, **refs)))

    artifact = {
        "schema_version": 1,
        "workitem_ref": "workitem://one-creator/wi_fixture01",
        "artifacts": [{
            "artifact_id": "reader", "title": "Reader",
            "producer_card_ref": "kanban://one-creator/wi_fixture01-contract/42",
            "producer_role_ref": "agent://dev",
            "refs": ["repo://one-creator/path/file.py"],
            "summary": "done", "verified_by_refs": [],
        }],
    }
    check("Artifact Index", api.artifact_index_errors(artifact) == [])
    artifact["artifacts"].append(copy.deepcopy(artifact["artifacts"][0]))
    check("duplicate Artifact id fails", any(
        "duplicate artifact_id" in e for e in api.artifact_index_errors(artifact)))

    generated = runpy.run_path(GENERATOR)["build_contract"]()
    committed = json.load(open(CONTRACT, encoding="utf-8")) if os.path.isfile(CONTRACT) else {}
    check("generated contract current", generated.get("contractSha256") == committed.get("contractSha256"))
    print("PASS WorkItem contract selftest" if not failures else "FAIL %d checks" % len(failures))
    return 0 if not failures else 1


def validate_files(paths):
    refs = authorities()
    failed = False
    for path in paths:
        try:
            with open(path, encoding="utf-8") as stream:
                document = yaml.safe_load(stream) or {}
        except (OSError, yaml.YAMLError) as error:
            print("ERROR %s: %s" % (path, error))
            failed = True
            continue
        errors = (api.artifact_index_errors(document) if os.path.basename(path) == "artifact-index.yaml"
                  else api.validation_errors(document, **refs))
        if errors:
            failed = True
            for error in errors:
                print("ERROR %s: %s" % (path, error))
        else:
            print("PASS %s" % path)
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.paths:
        errors = api._registry_errors()
        if errors:
            for error in errors:
                print("ERROR " + error)
            return 1
        print("PASS WorkItem declaration contract")
        return 0
    return validate_files(args.paths)


if __name__ == "__main__":
    sys.exit(main())
