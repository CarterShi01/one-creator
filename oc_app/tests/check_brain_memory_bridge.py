"""Brain's complete Memory facade reaches ``oc_app`` with legacy-equivalent results.

The fixture deliberately compares resource reads, WorkUnit open/write/read/list,
Cockpit append/ADR ingestion, filesystem search and cache delivery over one
Storage root.  It also invokes the MCP facade itself, so a bridge helper cannot
pass while the public handler still calls a legacy implementation.
"""

import asyncio
import os
import re
import sys
import tempfile
from pathlib import Path

from storage.api import StorageCatalog


class FakeMcp:
    def __init__(self) -> None:
        self.tools = {}

    def tool(self):
        def decorate(function):
            self.tools[function.__name__] = function
            return function
        return decorate


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def main() -> int:
    brain = Path(__file__).resolve().parents[2] / "brain-mcp"
    sys.path.insert(0, str(brain))
    import _paths  # noqa: F401
    import memory_api
    import bm_engine
    import memory_center
    import memory_space
    import oc_app_bridge
    import principal_ctx
    import cockpit_api
    import mutation_contract
    import records_tools

    with tempfile.TemporaryDirectory(prefix="oc-app-brain-memory-") as directory:
        catalog = StorageCatalog(storage_root=Path(directory))
        path = catalog.location("project.memory", project="one-creator").path / "memory.md"
        path.parent.mkdir(parents=True)
        path.write_text("migrated resource", encoding="utf-8")
        surface = oc_app_bridge.memory_resources(
            allowed_projects=("one-creator",), founder=False, catalog=catalog)
        assert surface.read("memory://project/one-creator")["contents"][0]["text"] == "migrated resource"
        try:
            surface.read("memory://global/MEMORY.md")
        except PermissionError:
            pass
        else:
            raise AssertionError("bridge must retain host-derived global authorization")
    # Work-unit tools retain the old host membership gate but now use the
    # migrated Storage repository for create/write/read/list semantics.
    original_root = os.environ.get("OC_STORAGE_ROOT")
    original_engine = os.environ.get("OC_MEMORY_ENGINE")
    original_cache = os.environ.get("OC_CACHE_ROOT")
    original_records = os.environ.get("OC_RECORDS_DB")
    original_audit = os.environ.get("OC_MUTATION_AUDIT_LOG")
    with tempfile.TemporaryDirectory(prefix="oc-app-brain-memory-unit-") as directory:
        os.environ["OC_STORAGE_ROOT"] = directory
        os.environ["OC_MEMORY_ENGINE"] = "fs"
        os.environ["OC_RECORDS_DB"] = str(Path(directory) / "records.db")
        os.environ["OC_MUTATION_AUDIT_LOG"] = str(Path(directory) / "mutations.jsonl")
        mutation_contract.bind_explicit_approval_consumer(records_tools.consume_approval_binding)
        bm_engine.reset()
        catalog = StorageCatalog()
        memory_space.register_storage_locations(
            projects_root=lambda: catalog.collection_path("project.memory"),
            project_memory=lambda project: catalog.location("project.memory", project=project).path,
            global_memory=lambda: catalog.location("memory.global").path,
            work_units=lambda project: catalog.collection_path("work.unit", project=project),
            work_unit=lambda project, unit: catalog.location("work.unit", project=project, unit=unit).path,
        )
        memory_center.register_project_members(lambda _project: [])
        mcp = FakeMcp()
        migrated_surface = type("MigratedMemorySurface", (), {
            "memory_work_unit_read": staticmethod(oc_app_bridge.memory_work_unit_read),
            "memory_work_unit_write": staticmethod(oc_app_bridge.memory_work_unit_write),
            "memory_work_unit_search": staticmethod(oc_app_bridge.memory_work_unit_search),
            "memory_work_unit_open": staticmethod(oc_app_bridge.memory_work_unit_open),
            "memory_work_unit_list": staticmethod(oc_app_bridge.memory_work_unit_list),
            "memory_work_unit_cache": staticmethod(oc_app_bridge.memory_work_unit_cache),
        })
        memory_api.register(mcp, io=direct_io,
                            tools={"memory_unit_open", "memory_doc_write", "memory_doc_read", "memory_unit_list",
                                   "memory_find", "memory_cache_pull"}, surface=migrated_surface)
        token = principal_ctx.set_current("founder")
        try:
            opened = asyncio.run(mcp.tools["memory_unit_open"]("alpha", "wi_123-demo"))
            written = asyncio.run(mcp.tools["memory_doc_write"](
                "work://alpha/wi_123-demo/context/bridge.md", "bridge body"))
            read = asyncio.run(mcp.tools["memory_doc_read"]("work://alpha/wi_123-demo/context/bridge.md"))
            listed = asyncio.run(mcp.tools["memory_unit_list"]("alpha"))

            # The bridge is a semantic replacement, rather than merely a
            # successful alternate code path: its wire result must remain
            # equivalent to the legacy Memory facade over the same storage.
            legacy_opened = memory_center.create_unit("alpha", "wi_123-demo", "founder")
            legacy_read = memory_center.read(
                "work://alpha/wi_123-demo/context/bridge.md", "founder")
            legacy_listed = memory_center.list_units("alpha", "founder")
        finally:
            principal_ctx.reset(token)
        assert opened["ok"] is True and written["owner"] == "founder"
        assert read["content"].endswith("bridge body") and listed["units"] == ["work://alpha/wi_123-demo"]
        assert {key: value for key, value in opened.items() if key != "ok"} == legacy_opened
        assert {key: value for key, value in read.items() if key != "ok"} == legacy_read
        assert {key: value for key, value in listed.items() if key != "ok"} == legacy_listed
        project_note = oc_app_bridge.memory_append(
            "project bridge note", scope="project", slug="alpha", title="Bridge")
        global_note = oc_app_bridge.memory_append(
            "global bridge note", scope="global", slug=None, title=None)
        adr = """---
id: ADR-42
title: Bridge authority
status: accepted
---
> **Y-statement**: Keep the Cockpit protocol while moving the write authority.
"""
        first_adr = oc_app_bridge.memory_ingest_adr(adr, slug="alpha")
        repeated_adr = oc_app_bridge.memory_ingest_adr(adr, slug="alpha")
        assert project_note["ok"] and project_note["file"] == "alpha/memory.md"
        assert global_note["ok"] and global_note["file"] == "_global/global-notes.md"
        assert first_adr == {"ok": True, "slug": "alpha", "adr": "ADR-42",
                             "title": "Bridge authority", "file": "alpha/memory.md"}
        assert repeated_adr == {"ok": True, "slug": "alpha", "adr": "ADR-42",
                                "deduped": True, "file": "alpha/memory.md"}
        project_text = (catalog.location("project.memory", project="alpha").path / "memory.md").read_text(encoding="utf-8")
        global_text = (catalog.location("memory.global").path / "global-notes.md").read_text(encoding="utf-8")
        assert re.search(r"## Bridge \(\d{4}-\d{2}-\d{2} \d{2}:\d{2}\)\nproject bridge note", project_text)
        assert "## ADRs(从 repo 吸收)" in project_text and project_text.count("ADR ADR-42") == 1
        assert re.search(r"- \(\d{4}-\d{2}-\d{2} \d{2}:\d{2}\) global bridge note", global_text)
        legacy_search = memory_center.search("bridge", "founder")
        migrated_search = oc_app_bridge.memory_work_unit_search(
            "bridge", "founder", project=None, limit=20)
        assert migrated_search == legacy_search
        cache_base = str(Path(directory) / "cache")
        legacy_cache = memory_center.export_cache("alpha", "founder", base=cache_base)
        migrated_cache = oc_app_bridge.memory_work_unit_cache(
            "alpha", "founder", unit=None, base=cache_base)
        assert migrated_cache == legacy_cache
        api_token = principal_ctx.set_current("founder")
        try:
            api_search = asyncio.run(mcp.tools["memory_find"]("bridge"))
            os.environ["OC_CACHE_ROOT"] = cache_base
            api_cache = asyncio.run(mcp.tools["memory_cache_pull"]("alpha"))
        finally:
            principal_ctx.reset(api_token)
        assert api_search == {"ok": True, **legacy_search}
        assert api_cache == {"ok": True, **legacy_cache}

        # Cockpit's public write surface must consume a binding for the exact
        # public command and the project resolved by the host protocol.
        cockpit_mcp = FakeMcp()
        cockpit_api.register(cockpit_mcp, io=direct_io,
                             tools={"memory_write", "memory_ingest_adr"})
        original_resolve = cockpit_api.P.resolve

        async def resolve_alpha(_ctx, *, project=None, board=None):
            assert project == "alpha" or board == "alpha"
            return {"board": "alpha"}

        cockpit_api.P.resolve = resolve_alpha
        try:
            memory_command = {"content": "confirmed cockpit note", "scope": "project",
                              "title": "Confirmed", "project": "alpha"}
            memory_binding = records_tools.approval_binding_prepare(
                "memory_write", memory_command, ["project://alpha"], "cockpit:memory")["approval_binding"]
            written = asyncio.run(cockpit_mcp.tools["memory_write"](
                **memory_command, approval_ref="approval://memory", approval_choice="once",
                approval_source="cockpit", approval_binding=memory_binding))
            assert written["ok"] and written["slug"] == "alpha", written

            adr_command = {"markdown": adr, "project": "alpha"}
            adr_binding = records_tools.approval_binding_prepare(
                "memory_ingest_adr", adr_command, ["project://alpha"], "cockpit:memory")["approval_binding"]
            ingested = asyncio.run(cockpit_mcp.tools["memory_ingest_adr"](
                **adr_command, approval_ref="approval://memory-adr", approval_choice="once",
                approval_source="cockpit", approval_binding=adr_binding))
            assert ingested["ok"] and ingested["adr"] == "ADR-42", ingested

            rejected_binding = records_tools.approval_binding_prepare(
                "memory_write", memory_command, ["project://alpha"], "cockpit:memory")["approval_binding"]
            try:
                asyncio.run(cockpit_mcp.tools["memory_write"](
                    **{**memory_command, "content": "changed after confirmation"},
                    approval_binding=rejected_binding))
            except mutation_contract.MutationContractError:
                pass
            else:
                raise AssertionError("Memory write accepted a binding for different content")
        finally:
            cockpit_api.P.resolve = original_resolve
    if original_root is None:
        os.environ.pop("OC_STORAGE_ROOT", None)
    else:
        os.environ["OC_STORAGE_ROOT"] = original_root
    if original_engine is None:
        os.environ.pop("OC_MEMORY_ENGINE", None)
    else:
        os.environ["OC_MEMORY_ENGINE"] = original_engine
    if original_cache is None:
        os.environ.pop("OC_CACHE_ROOT", None)
    else:
        os.environ["OC_CACHE_ROOT"] = original_cache
    if original_records is None:
        os.environ.pop("OC_RECORDS_DB", None)
    else:
        os.environ["OC_RECORDS_DB"] = original_records
    if original_audit is None:
        os.environ.pop("OC_MUTATION_AUDIT_LOG", None)
    else:
        os.environ["OC_MUTATION_AUDIT_LOG"] = original_audit
    print("oc_app Brain Memory bridge: complete facade equivalence and scope contract pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
