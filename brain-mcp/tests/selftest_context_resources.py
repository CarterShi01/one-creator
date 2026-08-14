#!/usr/bin/env python3
"""Offline tests for the Context **Resources** surface.

Covers three things, none of which can be dropped:
  1. The declaration-side syntax (Resource Template + parse/build) is a
     **superset** of the runtime side's existing behavior -- tightening
     the syntax never narrows actual capability;
  2. all four fail-closed cases look identical (unregistered scheme,
     malformed syntax, backing not implemented, unauthorized) -- an
     unchanged invariant;
  3. the registration shell: a template must actually attach, and a
     missing `.resource` must **fail loudly** rather than silently drop
     a surface.

The `mcp` package isn't present on the dev machine, so case 3 uses a
FakeMCP stub (the same approach as selftest_workitem_api.py). Real
FastMCP's shape still needs to be smoke-tested once on the core machine
-- that's tracked as an acceptance item in the implementation brief, and
this test doesn't treat it as already verified.
"""
from __future__ import annotations

import asyncio
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import _paths  # noqa: F401,E402
import _repo  # noqa: E402
import context_resources  # noqa: E402
import context_resources_api as api_shim  # noqa: E402
from context_reader import ContextReader  # noqa: E402
from context_resources import ContextResources, ResourceNotFound  # noqa: E402


class FakeMCP:
    """Records only "which uri templates were registered" -- that's the entirety of what the registration shell needs to do."""

    def __init__(self):
        self.resources = {}

    def resource(self, uri):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


class NoResourceMCP:
    """An older FastMCP version: no .resource -- this must fail loudly."""


async def direct_io(function, *args, **kwargs):
    return function(*args, **kwargs)


def _expect_not_found(surface, uri, why):
    try:
        surface.read(uri, visibility="founder")
    except ResourceNotFound:
        return
    raise AssertionError("%s 应 not_found,却读到了:%s" % (why, uri))


def main():
    projects_root = tempfile.mkdtemp()
    runlog_root = tempfile.mkdtemp()
    repo_root = tempfile.mkdtemp()
    memory_root = tempfile.mkdtemp()
    old = {n: os.environ.get(n) for n in ("OC_MEMORY_ROOT", "OC_PROJECTS_ROOT",
                                           "OC_CURATED_MEMORY_ROOT")}
    os.environ["OC_MEMORY_ROOT"] = memory_root
    os.environ["OC_CURATED_MEMORY_ROOT"] = memory_root
    os.environ["OC_PROJECTS_ROOT"] = projects_root
    try:
        for slug in ("public", "private"):
            os.makedirs(os.path.join(projects_root, slug))
            with open(os.path.join(projects_root, slug, "project.yaml"), "w", encoding="utf-8") as s:
                s.write("slug: %s\nboard: %s\nlocal_workdir: %s\n"
                        % (slug, slug, repo_root.replace("\\", "/")))
            os.makedirs(os.path.join(memory_root, slug), exist_ok=True)
            with open(os.path.join(memory_root, slug, "memory.md"), "w", encoding="utf-8") as s:
                s.write("%s memory body" % slug)
        with open(os.path.join(repo_root, "doc.md"), "w", encoding="utf-8") as s:
            s.write("# 文档正文")
        with open(os.path.join(memory_root, "MEMORY.md"), "w", encoding="utf-8") as s:
            s.write("global memory body")
        declarations = {"public": {"exposure": "public"}, "private": {"exposure": "private"}}

        def _surface(principal="founder", role="cockpit"):
            reader = ContextReader(principal, role, declarations=declarations,
                                   runlog_root=runlog_root, repo_root=repo_root)
            return ContextResources(principal, role, reader=reader)

        # -- 1. template declaration --
        templates = context_resources.templates()
        context_shapes = {t["uriTemplate"] for t in templates}
        assert context_shapes == {"repo://{project}/{path}", "work://{project}/{path}",
                                  "runlog://{project}/{entry}",
                                  "artifact://{workitem}/{artifact}"}, context_shapes
        for t in templates:
            assert set(t["annotations"]["audience"]) <= {"user", "assistant"}, t
            assert 0.0 <= t["annotations"]["priority"] <= 1.0, t
            assert "carrier" not in t, "对外模板不得泄漏内部承载 id"
        print("PASS Context 只声明四个 compatibility families · annotations 用 MCP 闭集")

        # -- 2. read: the normal path --
        founder = _surface()
        got = founder.read("repo://public/doc.md", visibility="founder")
        block = got["contents"][0]
        assert block["text"] == "# 文档正文", block
        assert block["uri"] == "repo://public/doc.md"
        assert block["annotations"]["audience"] == ["user", "assistant"]
        assert "lastModified" in block["annotations"], "跨时间断判新鲜度靠它,必须填"
        print("PASS resources/read 正文 + annotations(含 lastModified)")

        # -- 3. all four fail-closed cases look identical --
        _expect_not_found(founder, "catalog://core", "未注册 scheme")
        _expect_not_found(founder, "repo://PUBLIC/doc.md", "语法不合(大写 slug)")
        _expect_not_found(founder, "repo://public/../escape.txt", "路径穿越")
        _expect_not_found(founder, "repo://public/nope.md", "不存在的对象")
        _expect_not_found(founder, "runlog://public/never", "承载已声明未实现(runlog 写侧未建)")
        _expect_not_found(founder, "memory://project/private", "Memory 归自己的 Authority")
        _expect_not_found(founder, "desk://founder/x.md", "Desk 归自己的 Authority")
        print("PASS fail-closed:未注册/语法不合/穿越/不存在/未实现/非 owner scheme 同貌")

        # -- 4. Context owns no enumerable singleton resources --
        founder_list = founder.list_(visibility="founder")["resources"]
        partner_list = _surface().list_(visibility="partner",
                                        allowed_project_refs=["project://public",
                                                              "project://private"])["resources"]
        assert founder_list == partner_list == []
        print("PASS Context resources/list 为空；枚举由各 Authority provider 自持")

        # -- 5. registration shell --
        fake = FakeMCP()
        info = api_shim.register(fake, io=direct_io, principal="founder", role="cockpit",
                                 resources=founder, cockpit_principals={"founder"})
        assert set(fake.resources) == context_shapes | {"context://index"}, set(fake.resources)
        assert info["visibility"] == "founder"
        text = asyncio.get_event_loop().run_until_complete(
            fake.resources["repo://{project}/{path}"]("public", "doc.md"))
        assert text == "# 文档正文", text
        index = asyncio.get_event_loop().run_until_complete(fake.resources["context://index"]())
        assert "resourceTemplates" in index
        assert "memory://" not in index and "desk://" not in index and "notebook://" not in index

        # visibility is derived from the principal, not whatever the caller claims
        assert api_shim._visibility("founder", "cockpit", {"founder"}) == "founder"
        assert api_shim._visibility("tseme", "cockpit", {"founder"}) == "partner", \
            "未授权 principal 必须 fail-closed 收窄为 partner"

        # older FastMCP version -> fails loudly, must never silently drop a surface
        try:
            api_shim.register(NoResourceMCP(), io=direct_io, principal="founder", role="cockpit",
                              resources=founder, cockpit_principals={"founder"})
        except api_shim.ResourceSurfaceUnavailable:
            pass
        else:
            raise AssertionError("FastMCP 无 resource 原语时必须响亮抛,不能静默降级")
        print("PASS 注册壳:4 模板 + compatibility index 挂上 · 缺原语响亮抛")

        # -- 6. after tightening the syntax, it's still a superset of runtime behavior --
        capi = _repo.context_api()
        for uri in ("repo://public/docs/a b.md", "repo://public/docs/中文.md",
                    "runlog://public/2026-08/x.jsonl", "artifact://wi_x/report",
                    "memory://project/public", "desk://founder/notes/a.md",
                    "notebook://notes/a.md"):
            assert capi.parse_ref(uri), "收语法不得拒掉运行侧本来认的 %s" % uri
        assert capi.workitem_id_pattern().pattern == \
            r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
        source = open(context_resources.__file__, encoding="utf-8").read()
        assert "re.compile" not in source, "适配器不得自持 ref 正则(语法单一真相源在 context/api.py)"
        print("PASS ref 语法单一真相源:适配器零正则 · 解析是运行侧的超集")

        # -- 7. Work Unit materialization detection --
        # Creation remains in the WorkItem write path; this read path only
        # reports whether the required documents exist.
        import memory_space  # noqa: PLC0415
        from workitem_service import WorkItemService, configure_ports  # noqa: PLC0415
        configure_ports(memory_resolve=memory_space.resolve)
        service = WorkItemService.__new__(WorkItemService)
        from workitem.model import workitem_context_config
        manifest = {"context": workitem_context_config("work://public/wi_x-change")}
        state = service.context_state(manifest)
        assert state["materialized"] is False and "尚未物化" in state["reason"], state
        unit = os.path.join(memory_root, "public", "wi_x-change", "context")
        os.makedirs(unit)
        partial = service.context_state(manifest)
        assert set(partial["missing"]) == {"spec.md", "plan.md", "acceptance.md"}, partial
        for name in ("spec.md", "plan.md", "acceptance.md"):
            with open(os.path.join(unit, name), "w", encoding="utf-8") as s:
                s.write("x")
        full = service.context_state(manifest)
        assert full["materialized"] is True and not full["missing"], full
        invalid = workitem_context_config("work://public/wi_x-change")
        invalid["sources"] = []
        assert service.context_state({"context": invalid})["materialized"] is False
        # the expected document comes from the Context derived view's dir, not a hardcoded value -- this only holds after P1's dir fix
        assert "acceptance.md" in dict(WorkItemService._expected_documents(unit)), \
            "acceptance 必须能被定位(report_kind 闭集 + dir 修正的意义所在)"
        print("PASS WorkItem Work Unit source is resolved · gaps visible · read path creates nothing")

        # -- 8. close-out summary -- a summary, not a gate --
        with open(os.path.join(unit, "spec.md"), "w", encoding="utf-8") as s:
            s.write('---\ndoc: spec\ntitle: s\nstatus: done\nowner: pm\n'
                    'workitem_ref: "workitem://public/wi_x"\nprd_ref: []\n'
                    'harvest:\n  - "design: 并入章节"\n  - "none: 其余单期细节"\n---\n# s\n')
        with open(os.path.join(unit, "plan.md"), "w", encoding="utf-8") as s:
            s.write('---\ndoc: plan\ntitle: p\nstatus: in-progress\nowner: architect\n'
                    'workitem_ref: "workitem://public/wi_x"\n---\n# p\n')
        digest = service.harvest_summary(manifest)
        assert digest["blocking"] is False, "关单汇总永不拦 accept(ADR 0062:判断权在人)"
        assert [e["note"] for e in digest["harvest"]["design"]] == ["并入章节"], digest
        assert "none" in digest["harvest"], "none 也要出现在汇总里(明确不留 ≠ 没写)"
        assert digest["long_term_count"] == 1, "只有 adr/design/learn/research 算留长期"
        assert any("plan.md" in p for p in digest["pending"]), "未收割的文档要报出来"
        assert set(WorkItemService.HARVEST_DESTINATIONS) == \
            {"adr", "design", "learn", "todo", "research", "none"}, \
            "去向闭集必须与 work-doc.schema.json 的 harvest pattern 一致"
        print("PASS 关单汇总:按去向分组 · 未收割可见 · 永不拦 accept")
    finally:
        for name, value in old.items():
            os.environ.pop(name, None) if value is None else os.environ.update({name: value})
        for root in (projects_root, runlog_root, repo_root, memory_root):
            shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
