#!/usr/bin/env python3
"""WorkItem MCP registration, tool subset, wire shape, and error mapping tests."""

import asyncio
import os
import sys
import tempfile
import typing


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
import citizen_reflect as REFLECT  # noqa: E402
import mutation_contract as MUTATION  # noqa: E402
import workitem_api  # noqa: E402
from project.workitem.manager import WorkItemManager  # noqa: E402
from workitem_errors import WorkItemConflict  # noqa: E402


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self):
        def decorate(function):
            typing.get_type_hints(function)
            self.tools[function.__name__] = function
            return function
        return decorate


class FakeService:
    """created_by_ref is required by the workitem schema, so the fake fixture
    must carry it too — it used to be missing, and the very first
    ownership-filtering pass silently filtered out every fixture item
    entirely. When a fake diverges from the schema, the next change
    always pays for it — it ends up believing its own code is wrong."""

    def __init__(self, owner_ref="principal://founder"):
        self.calls = []
        self.owner_ref = owner_ref

    def create_with_root(self, draft, created_by_ref, request_id):
        self.calls.append(("create", draft, created_by_ref, request_id))
        return {"workitem": {"id": "wi_test", "status": "active", "revision": 2,
                             "created_by_ref": created_by_ref},
                "deduped": False}

    def view(self, ref):
        self.calls.append(("get", ref))
        return {"workitem": {"id": "wi_test", "created_by_ref": self.owner_ref},
                "execution": {"known": True}}

    def list(self, project_ref):
        return {"items": [{"id": "wi_test", "created_by_ref": self.owner_ref},
                          {"id": "wi_other", "created_by_ref": "principal://somebody-else"}],
                "errors": []}

    def update(self, ref, patch, revision):
        return {"id": "wi_test", "revision": revision + 1, **patch}

    def accept(self, ref, artifact_ref, revision, actor="workitem-runtime"):
        return {"workitem": {"id": "wi_test", "status": "accepted", "revision": revision + 1},
            "receipt": {"ok": True}}

    def cancel(self, ref, revision, actor="workitem-runtime"):
        return {"workitem": {"id": "wi_test", "status": "canceled"},
                "execution": {"archived": ["41"]}, "receipt": {"ok": True}}


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def _wire_fake_runtime():
    """Wires a fake runtime to the reflected write tools, reusing the setup
    an existing manager selftest already has.

    Once create/update/accept/cancel moved through the reflector to the
    WorkItemManager, they stopped going through the old service's own
    root-creation path. The manager needs a store plus clock, context-
    unit, and bind-root ports — this file used to provide only a fake
    service, so create immediately raised a missing-port error, wrapped
    by the error-shaping function into a generic runtime-unavailable
    code, hiding the real cause entirely.

    No second fake is written here — an existing manager selftest
    already has an in-memory injected store and a fake runtime's own
    port set; both selftests now share the same one.
    """
    repo = os.path.dirname(os.path.dirname(HERE))          # tests → brain-mcp → repo
    ops = os.path.join(repo, "project", "workitem", "workitem-ops")
    if ops not in sys.path:
        sys.path.insert(0, ops)
    import selftest_manager as HARNESS                       # noqa: PLC0415
    from project.workitem.manager import configure_ports             # noqa: PLC0415
    from project.workitem.model import WorkItem                      # noqa: PLC0415

    runtime = HARNESS.FakeRuntime()
    WorkItem.__store__.bind(HARNESS.MemoryRows())
    # only the authorities slot is overridden: the shared harness's own
    # closed set belongs to the manager selftest, while this file's
    # fixtures use different project and agent refs. The shared harness
    # itself is never modified — that would shift the other selftest's
    # own baseline
    ports = runtime.ports()
    ports["authorities"] = lambda: {
        "project_refs": ["project://one-creator"],
        "goal_refs": [],
        "role_refs": ["agent://cto"],
        "hand_refs": [], "workflow_refs": [],
    }
    configure_ports(**ports)
    return runtime


def main():
    tmp = tempfile.mkdtemp(prefix="oc-workitem-api-")
    runtime = _wire_fake_runtime()
    saved_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
    os.environ["OC_MUTATION_AUDIT_LOG"] = os.path.join(tmp, "mutations.jsonl")
    bot = FakeMCP()
    service = FakeService()
    workitem_api.register(
        bot, io=direct_io, principal="founder", role="cockpit-bot",
        service=service, tools={"workitem_create"})
    assert set(bot.tools) == {"workitem_create"}

    cockpit = FakeMCP()
    workitem_api.register(
        cockpit, io=direct_io, principal="founder", role="cockpit",
        service=service)
    expected = {
        "workitem_create", "workitem_get", "workitem_list", "workitem_update",
        "workitem_accept", "workitem_cancel",
        # a non-happy-path addition: voiding the whole graph, meaning
        # "this has been achieved, the remaining cards don't need
        # doing." A different action from cancellation, meaning "this
        # isn't happening" — don't merge the two
        "workitem_abandon",
        # the concerns ledger, available on both cockpit and hand
        # surfaces — the write path for the summary meant for a person
        "workitem_ledger",
    }
    assert set(cockpit.tools) == expected, sorted(set(cockpit.tools) ^ expected)
    specs = {row["name"]: row for row in REFLECT.tool_specs(WorkItemManager)}
    for name in ("workitem_update", "workitem_accept", "workitem_cancel"):
        revision = specs[name]["inputSchema"]["properties"]["expected_revision"]
        assert revision["type"] == "integer", (name, revision)

    async def exercise():
        # switched to passing every argument by keyword. It used to be
        # ten positional arguments, and once the signature became
        # reflected out of the manager, its parameter order changed from
        # the old hand-written tool's order — so a positional call
        # misaligned every argument, with project_ref silently receiving
        # None and failing with an unknown-ref error. MCP itself always
        # dispatches by keyword anyway, so writing this by keyword is
        # both the fix and a closer match to how it's actually called
        created = await bot.tools["workitem_create"](
            request_id="7195853d-f6f1-4b98-a17a-5ca750e40b5d",
            project_ref="project://one-creator",
            title="Title", objective="Objective",
            goal_refs=[], success_criteria=["passes"], constraints=[],
            labels={"kind": "feature", "intent": "build", "source": "founder",
                    "impact": "low", "urgency": "normal", "risk": "low",
                    "horizon": "this-cycle", "tags": []},
            execution_policy={"coordinator_role_ref": "agent://cto"},
            # autonomy is a closed string set with two values, not a
            # dict. An old fixture passed a dict instead — nothing
            # validated it while going through the fake service, so it
            # never surfaced; going through the real citizen fails
            # immediately
            autonomy="mode-b")
        # once create moved through the reflector to the manager, no
        # longer going through the old service's root-creation path, the
        # assertion changed from "the fake service was called this way"
        # to watching the actual output. The property guarded is
        # unchanged: ownership always comes from the caller, injected,
        # never specifiable by parameter; and autonomy is written through
        # unchanged. The second half is actually stronger than before —
        # it watches what got written, not the shape of an intermediate
        # call.
        # entry is the row at the moment of writing; workitem is the row
        # after bind_root runs — the latter is the real, fully-created
        # state (bind_root bumps the revision on a real store), and every
        # later compare-and-swap uses it
        entry = created["workitem"]
        assert created["ok"] is True, created
        assert entry["created_by_ref"] == "principal://founder", entry
        assert entry["autonomy"] == "mode-b", entry
        got = await cockpit.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert got["ok"] is True and got["execution"]["known"] is True
        listed = await cockpit.tools["workitem_list"]("project://one-creator")
        # listing is filtered by owner — one fixture item belongs to
        # someone else and must never appear
        assert listed["ok"] is True and len(listed["items"]) == 1, listed
        assert listed["items"][0]["id"] == "wi_test"
        assert listed["filtered_not_mine"] == 1, listed
        # this whole write-path section was changed to target the item
        # actually created for real. Before this, the fake service was
        # stateless — a test item could be edited endlessly, and even
        # canceled after being accepted. Once going through the citizen
        # layer, there's a real store and a real state machine
        # underneath: the address has to be whatever create actually
        # wrote, or it raises not-found; the revision has to advance in
        # order, a compare-and-swap precondition; and once accepted is a
        # terminal state, the same item can no longer be canceled
        # afterward. So cancellation creates its own separate item
        # instead. The read path (get/list) still uses the fake
        # service's own test item, unchanged
        ref = "workitem://one-creator/%s" % entry["id"]
        rev = entry["revision"]
        updated = await cockpit.tools["workitem_update"](
            workitem_ref=ref, title="New", expected_revision=rev,
            approval_ref="records://approval:cockpit:workitem:wi_test-r2-update",
            approval_choice="once", approval_source="cockpit:workitem")
        # a plain write returns an ok/entry pair, the same shape as
        # create, with no workitem key — that only appears on a
        # transition, since accept and cancel additionally wrap a
        # receipt and an execution outcome
        assert updated["ok"] is True, updated
        assert updated["entry"]["revision"] == rev + 1, updated
        assert updated["entry"]["title"] == "New", updated
        rows = MUTATION.read()
        assert any(r.get("mutation") == "workitem_update"
                   and r.get("approval_ref") == "records://approval:cockpit:workitem:wi_test-r2-update"
                   and r.get("approval_choice") == "once"
                   and r.get("approval_source") == "cockpit:workitem"
                   for r in rows), rows
        from project.workitem.model import artifact_index_ref_for_work_unit, work_unit_ref
        artifact_ref = artifact_index_ref_for_work_unit(work_unit_ref(entry["context"]))
        accepted = await cockpit.tools["workitem_accept"](
            workitem_ref=ref, artifact_index_ref=artifact_ref,
            expected_revision=rev + 1)
        assert accepted["workitem"]["status"] == "accepted", accepted
        assert accepted["workitem"]["artifact_index_ref"] == artifact_ref, accepted
        # the receipt assertion changed from "the fake reported ok" to
        # watching the outcome directly — the shared harness's own
        # receipt port returns an outcome key, a more precise property:
        # it covers the "accepted" chapter specifically
        assert accepted["receipt"]["outcome"] == "accepted", accepted

        # cancellation creates its own separate item — the one above
        # is already accepted, a terminal state
        runtime.cancel_result = {"archived": ["41"]}
        second = await bot.tools["workitem_create"](
            request_id="0f1c2d3e-4a5b-6c7d-8e9f-0a1b2c3d4e5f",
            project_ref="project://one-creator",
            title="Second", objective="To be canceled",
            goal_refs=[], success_criteria=["passes"], constraints=[],
            labels={"kind": "feature", "intent": "build", "source": "founder",
                    "impact": "low", "urgency": "normal", "risk": "low",
                    "horizon": "this-cycle", "tags": []},
            execution_policy={"coordinator_role_ref": "agent://cto"},
            autonomy="mode-b")
        assert second["ok"] is True, second
        canceled = await cockpit.tools["workitem_cancel"](
            workitem_ref="workitem://one-creator/%s" % second["workitem"]["id"],
            expected_revision=second["workitem"]["revision"])
        assert canceled["ok"] is True, canceled
        assert canceled["workitem"]["status"] == "canceled", canceled
        # the archival result is passed through unchanged — this guards
        # "the output of voiding a subgraph isn't swallowed"
        assert canceled["execution"]["archived"] == ["41"], canceled

        class BrokenService(FakeService):
            def view(self, ref):
                raise WorkItemConflict("revision changed")

        broken_mcp = FakeMCP()
        workitem_api.register(
            broken_mcp, io=direct_io, principal="founder", role="cockpit",
            service=BrokenService(), tools={"workitem_get"})
        failed = await broken_mcp.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert failed == {"ok": False, "error": {
            "code": "conflict", "message": "revision changed"}}

    asyncio.run(exercise())

    # ownership boundary
    #
    # guards two things: first, someone else's work item can't be read,
    # presenting identically to nonexistent, giving no existence oracle;
    # second, ownership comes from the request-scoped identity, never
    # from a parameter and never from a registration-time default
    import principal_ctx as PC

    async def ownership():
        mine = FakeMCP()
        workitem_api.register(mine, io=direct_io, principal="founder", role="cockpit",
                              service=FakeService(owner_ref="principal://carter"))

        # no request identity falls back to the registration-time
        # principal, so this item belonging to a different owner can't
        # be read
        got = await mine.tools["workitem_get"]("workitem://one-creator/wi_test")
        assert got["ok"] is False and got["error"]["code"] == "not-found", got

        # a request identity present and matching the owner: readable
        token = PC.set_current("carter")
        try:
            got = await mine.tools["workitem_get"]("workitem://one-creator/wi_test")
            assert got["ok"] is True and got["execution"]["known"] is True, got
            listed = await mine.tools["workitem_list"]("project://one-creator")
            assert [w["id"] for w in listed["items"]] == ["wi_test"], listed
        finally:
            PC.reset(token)

        # a request identity present but not matching the owner: the
        # identical error to nonexistent
        token = PC.set_current("tseme")
        try:
            stolen = await mine.tools["workitem_get"]("workitem://one-creator/wi_test")
            ghost = await mine.tools["workitem_get"]("workitem://one-creator/wi_nope")
            assert stolen["error"]["code"] == ghost["error"]["code"] == "not-found"
            assert stolen["error"]["message"] == ghost["error"]["message"], (stolen, ghost)
            listed = await mine.tools["workitem_list"]("project://one-creator")
            assert listed["items"] == [], listed
        finally:
            PC.reset(token)

        # ownership on creation always comes from the caller, never
        # specifiable by parameter
        token = PC.set_current("tseme")
        try:
            svc = FakeService()
            m2 = FakeMCP()
            workitem_api.register(m2, io=direct_io, principal="founder", role="cockpit",
                                  service=svc, tools={"workitem_create"})
            # uses a fresh request id: idempotency on create mode is
            # genuine now that a real store is involved, and reusing the
            # earlier one would hit deduplication and return the same
            # founder-owned item unchanged, turning this assertion into
            # a false pass
            owned = await m2.tools["workitem_create"](
                request_id="b7c9e1a2-3d4f-5061-7283-94a5b6c7d8e9",
                project_ref="project://one-creator", title="T", objective="O",
                goal_refs=[], success_criteria=["passes"], constraints=[],
                labels={"kind": "feature", "intent": "build", "source": "founder",
                        "impact": "low", "urgency": "normal", "risk": "low",
                        "horizon": "this-cycle", "tags": []},
                execution_policy=None, autonomy="mode-a")
            # the assertion changed from "the fake was called this way"
            # to watching the row actually written to disk: the
            # registered principal is one identity, while the current
            # request identity is a different one — whatever gets
            # written must be the latter. Stronger than before: the old
            # version only proved something was passed to the service;
            # this proves it was actually written
            assert owned["ok"] is True, owned
            assert owned["workitem"]["created_by_ref"] == "principal://tseme", owned["workitem"]
            assert owned["workitem"]["autonomy"] == "mode-a", owned["workitem"]
        finally:
            PC.reset(token)

    asyncio.run(ownership())
    if saved_audit is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = saved_audit
    print("PASS WorkItem MCP surface/subsets/wire/errors + W2 归属边界")
    return 0


if __name__ == "__main__":
    sys.exit(main())
