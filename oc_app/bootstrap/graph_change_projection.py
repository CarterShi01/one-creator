"""Sanitized Team-only projection of an accepted native graph definition."""

from __future__ import annotations

import hashlib
from contextlib import ExitStack, contextmanager

from contexture.core.graph.canonical import canonical_json, thaw_json

from .graph_team import PROFILE_EXTENSION
from oc_app.platform.change_operations import OperationEvidenceError
from oc_app.platform.owner_change_projection import owner_mutation_scope, record_owner_change
from oc_app.platform.operation_context import current_operation


def _digest(value) -> dict:
    data = canonical_json(value)
    return {"digest": "sha256:" + hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def team_definition_projection(definition) -> dict:
    from .graph_team import BUSINESS_ROLE_EXTENSION

    profiles = {}
    for node in definition.nodes.values():
        profile = node.extensions.get(PROFILE_EXTENSION)
        business_role = node.extensions.get(BUSINESS_ROLE_EXTENSION)
        if node.kind != "role" or (profile is None and business_role is None):
            continue
        if profile is not None and business_role is not None:
            raise ValueError("Team node has conflicting business identities")
        metadata = thaw_json(profile if profile is not None else business_role)
        key = "profile_id" if profile is not None else "role_id"
        if not isinstance(metadata, dict) or not metadata.get(key):
            continue
        nodes, pending = {}, [node.node_id]
        while pending:
            identity = pending.pop()
            if identity in nodes:
                continue
            child = definition.nodes[identity]
            row = {
                "kind": child.kind, "name": child.name, "description": child.description,
                "mutable": child.mutable,
            }
            if child.instruction_template is not None:
                row["instructions"] = _digest(child.instruction_template.as_json())
            if child.binding is not None:
                row["binding"] = _digest(child.binding.as_json())
            if child.members is not None:
                row["members"] = child.members.as_json()
                pending.extend(placed for _, _, placed in child.members.placements())
            nodes[identity] = row
        # No account roots, credential/connector configuration, tool schemas,
        # or literal instruction bodies are copied into human change history.
        name = str(metadata[key])
        profiles[name] = {
            "name": name,
            "identity_kind": "profile" if profile is not None else "business-role",
            "business_metadata": _digest(metadata),
            "hand": str(metadata.get("hand") or ""),
            "project": str(metadata.get("project") or ""), "nodes": nodes,
        }
    return profiles


@contextmanager
def team_definition_mutation_scope(*, preview, actor: str):
    """Public precommit scope fence for the exact native Preview being committed."""
    if current_operation() is None:
        yield
        return
    before = team_definition_projection(preview.prepared.base.definition)
    after = team_definition_projection(preview.prepared.change.candidate)
    names = sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))
    with ExitStack() as stack:
        for name in names:
            stack.enter_context(owner_mutation_scope(
                actor=lambda: actor, path=f"team/members/{name}/definition.json",
            ))
        yield


def record_team_definition_commit(recorder, *, owner, graph_id: str, before_revision: str,
                                  receipt: dict, actor: str) -> dict | None:
    """Public trusted hook for authoring/import owners after a native commit.

    before_revision must be the committed Preview's actual base revision. The
    receipt is looked up again in the real owner; snapshots use exact revisions,
    not whichever definition happens to be the current head.
    """
    if recorder is None or receipt.get("status") != "committed":
        return None
    try:
        actual = owner.receipt(graph_id, str(receipt["idempotency_key"]))
        if actual is None or any(actual[key] != receipt[key] for key in
                                 ("graph_id", "revision", "request_digest", "actor_ref")):
            raise ValueError("the native owner did not attest this exact commit receipt")
        if not str(before_revision).isdigit() or int(before_revision) + 1 != int(actual["revision"]):
            raise ValueError("Team recording requires this committed Preview's immediate native base revision")
        before = owner.read(graph_id, str(before_revision))
        after = owner.read(graph_id, str(actual["revision"]))
        left, right = team_definition_projection(before.definition), team_definition_projection(after.definition)
        changed = sorted(name for name in left.keys() | right.keys() if left.get(name) != right.get(name))
        if not changed:
            return None
        single = changed[0] if len(changed) == 1 else None
        subject = {"graph": graph_id, "actor": actual["actor_ref"],
                   "key": actual["idempotency_key"], "request": actual["request_digest"]}
        return record_owner_change(
            recorder, actor=actor,
            path=f"team/members/{single}/definition.json" if single else "team/definition.json",
            resource_ref=f"team://role/{single}" if single else "team://definition",
            before=left.get(single) if single else {"profiles": left},
            after=right.get(single) if single else {"profiles": right},
            before_version={"graph_id": graph_id, "revision": before.revision,
                            "definition_digest": before.definition_digest},
            after_version={"graph_id": graph_id, "revision": after.revision,
                           "definition_digest": after.definition_digest},
            idempotency_key="team-commit:" + hashlib.sha256(canonical_json(subject)).hexdigest(),
            owner_history_id=f"team:{after.revision}",
            intent=f"提交团队定义「{single}」" if single else "提交团队定义",
        )
    except OperationEvidenceError:
        raise
    except Exception as error:
        raise OperationEvidenceError("Team definition committed but its sanitized version report is incomplete") from error


__all__ = ["record_team_definition_commit", "team_definition_mutation_scope", "team_definition_projection"]
