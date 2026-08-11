#!/usr/bin/env python3
"""Offline tests for the Context **Resources** surface (ADR 0085 ⑤).

覆盖三件事,一件都不能少:
  ① 声明侧语法(Resource Template + parse/build)是运行侧既有行为的**超集**,收语法没收窄能力;
  ② fail-closed 四情形同貌(未注册 scheme · 语法不合 · 承载未实现 · 无权)—— ADR 0078 不变;
  ③ 注册壳:模板挂得上、`.resource` 缺席时**响亮抛**而不是静默少一个面。

`mcp` 包不在开发机上,故 ③ 用 FakeMCP 打桩(沿用 selftest_workitem_api.py 的既有做法)。
真 FastMCP 的形状仍须在核心机冒烟一次 —— 这条写在 brief P2 的验收里,不当它已验证。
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
import board_resources  # noqa: E402
import notebook_resources  # noqa: E402
import team_resources  # noqa: E402
import project_resources  # noqa: E402
import goal_resources  # noqa: E402
from context_reader import ContextReader  # noqa: E402
from context_resources import ContextResources, ResourceNotFound  # noqa: E402

EXTRA_RESOURCE_MODULES = (team_resources, project_resources, goal_resources,
                          board_resources, notebook_resources)


class FakeMCP:
    """只记「注册了什么 uri 模板」——注册壳该做的全部就是这个。"""

    def __init__(self):
        self.resources = {}

    def resource(self, uri):
        def decorate(function):
            self.resources[uri] = function
            return function
        return decorate


class NoResourceMCP:
    """老版本 FastMCP:没有 .resource —— 必须响亮失败。"""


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

        # ── ① 模板声明 ────────────────────────────────────────────────────
        templates = context_resources.templates()
        context_shapes = {t["uriTemplate"] for t in templates}
        # storage-convergence M1a:+`work://` —— 中心 Memory 空间的单期 Context。
        # 它此前**只在 workitem schema 里生效**,注册表/读门/出境三处都没有,
        # 于是 `context_read("work://…")` 一律 not_found。完备性现由
        # `tests/selftest_ref_schemes.py` 穷举守住。
        assert context_shapes == {"repo://{project}/{path}", "work://{project}/{path}",
                                  "memory://global/{name}",
                                  "memory://project/{project}", "runlog://{project}/{entry}",
                                  "artifact://{workitem}/{artifact}",
                                  "desk://{principal}/{path}"}, context_shapes
        for t in templates:
            assert set(t["annotations"]["audience"]) <= {"user", "assistant"}, t
            assert 0.0 <= t["annotations"]["priority"] <= 1.0, t
            assert "carrier" not in t, "对外模板不得泄漏内部承载 id"
        print("PASS Resource Template 声明:7 个家族 · annotations 用 MCP 闭集")

        # ── ② 读:正常路径 ────────────────────────────────────────────────
        founder = _surface()
        got = founder.read("repo://public/doc.md", visibility="founder")
        block = got["contents"][0]
        assert block["text"] == "# 文档正文", block
        assert block["uri"] == "repo://public/doc.md"
        assert block["annotations"]["audience"] == ["user", "assistant"]
        assert "lastModified" in block["annotations"], "跨时间断判新鲜度靠它,必须填"
        mem = founder.read("memory://project/public", visibility="founder")
        assert mem["contents"][0]["text"] == "public memory body"
        global_mem = founder.read("memory://global/MEMORY.md", visibility="founder")
        assert global_mem["contents"][0]["text"] == "global memory body"
        print("PASS resources/read 正文 + annotations(含 lastModified)")

        # ── ③ fail-closed 四情形同貌(ADR 0078)────────────────────────────
        _expect_not_found(founder, "catalog://core", "未注册 scheme")
        _expect_not_found(founder, "repo://PUBLIC/doc.md", "语法不合(大写 slug)")
        _expect_not_found(founder, "repo://public/../escape.txt", "路径穿越")
        _expect_not_found(founder, "repo://public/nope.md", "不存在的对象")
        _expect_not_found(founder, "runlog://public/never", "承载已声明未实现(runlog 写侧未建)")
        try:
            _surface().read("memory://project/private", visibility="partner",
                            allowed_project_refs=["project://private"])
        except ResourceNotFound:
            pass
        else:
            raise AssertionError("partner 不得读到 private 项目")
        try:
            founder.read("memory://global/MEMORY.md", visibility="partner")
        except ResourceNotFound:
            pass
        else:
            raise AssertionError("partner 不得读到 memory://global/*")
        print("PASS fail-closed:未注册/语法不合/穿越/不存在/未实现/无权 —— 六路一个外观")

        # ── ④ 枚举面随授权变化(MCP 规范明许)──────────────────────────────
        founder_list = founder.list_(visibility="founder")["resources"]
        assert any(r["uri"] == "memory://global/MEMORY.md" for r in founder_list)
        assert any(r["uri"] == "memory://project/private" for r in founder_list)
        partner_list = _surface().list_(visibility="partner",
                                        allowed_project_refs=["project://public",
                                                              "project://private"])["resources"]
        uris = {r["uri"] for r in partner_list}
        assert not any(u.startswith("memory://global") for u in uris), "partner 不该看到全局记忆"
        assert uris == {"memory://project/public", "desk://founder/"}, uris
        hand_list = _surface("worker", "dev").list_(visibility="founder")["resources"]
        assert not any(u["uri"].startswith("memory://global") for u in hand_list), \
            "全局记忆是 founder 座舱专属,role 不对也不给"
        print("PASS resources/list 随授权收窄(partner 不见 global / 非座舱 role 不见 global)")

        # ── ⑤ 注册壳 ─────────────────────────────────────────────────────
        fake = FakeMCP()
        info = api_shim.register(fake, io=direct_io, principal="founder", role="cockpit",
                                 resources=founder, cockpit_principals={"founder"},
                                 extra_resource_modules=EXTRA_RESOURCE_MODULES)
        assert set(fake.resources) == context_shapes | {"context://index"}, set(fake.resources)
        assert info["visibility"] == "founder"
        text = asyncio.get_event_loop().run_until_complete(
            fake.resources["repo://{project}/{path}"]("public", "doc.md"))
        assert text == "# 文档正文", text
        index = asyncio.get_event_loop().run_until_complete(fake.resources["context://index"]())
        assert "resourceTemplates" in index and "memory://project/public" in index
        assert "team://surface/{project}" in index and "board://{project}/mine" in index
        assert "notebook://{path}" in index
        assert "project://{project}" in index and "goal://{goal}" in index
        assert "area://{area}" in index
        assert "desk://founder/" in index and "desk://{principal}/{path}" in index

        # visibility 由 principal 推,调用方说了不算
        assert api_shim._visibility("founder", "cockpit", {"founder"}) == "founder"
        assert api_shim._visibility("tseme", "cockpit", {"founder"}) == "partner", \
            "未授权 principal 必须 fail-closed 收窄为 partner"

        # 老版本 FastMCP → 响亮抛,不得静默少一个面
        try:
            api_shim.register(NoResourceMCP(), io=direct_io, principal="founder", role="cockpit",
                              resources=founder, cockpit_principals={"founder"},
                              extra_resource_modules=EXTRA_RESOURCE_MODULES)
        except api_shim.ResourceSurfaceUnavailable:
            pass
        else:
            raise AssertionError("FastMCP 无 resource 原语时必须响亮抛,不能静默降级")
        print("PASS 注册壳:7 模板 + index 挂上 · visibility 由 principal 推 · 缺原语响亮抛")

        # ── ⑥ 语法收编后仍是运行侧行为的超集 ───────────────────────────────
        capi = _repo.context_api()
        for uri in ("repo://public/docs/a b.md", "repo://public/docs/中文.md",
                    "runlog://public/2026-08/x.jsonl", "memory://global",
                    "memory://public", "artifact://wi_x/report",
                    "desk://founder/notes/a.md"):
            assert capi.parse_ref(uri), "收语法不得拒掉运行侧本来认的 %s" % uri
        assert capi.workitem_id_pattern().pattern == \
            r"^wi_[a-z0-9](?:[a-z0-9._-]{0,126}[a-z0-9])?$"
        source = open(context_resources.__file__, encoding="utf-8").read()
        assert "re.compile" not in source, "适配器不得自持 ref 正则(语法单一真相源在 context/api.py)"
        print("PASS ref 语法单一真相源:适配器零正则 · 解析是运行侧的超集")

        # ── ⑦ WorkItem 共享 Context 的物化检测(ADR 0085 ③/④)────────────────
        # `context.root_ref` 此前从未被任何代码解引用 —— 系统不知道共享 Context 存不存在。
        # 创建发生在 WorkItem 创建写链；这里守住纯读路径只报告物化状态。
        import memory_space  # noqa: PLC0415
        from workitem_service import WorkItemService, configure_ports  # noqa: PLC0415
        configure_ports(memory_resolve=memory_space.resolve)
        service = WorkItemService.__new__(WorkItemService)
        manifest = {"context": {"root_ref": "work://public/wi_x-change", "revision": None}}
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
        assert service.context_state({"context": {"root_ref": "kanban://a/1"}})["materialized"] is False
        # 期望文档来自 Context derived view 的 dir,不是硬编码 —— P1 修 dir 之后才成立
        assert "acceptance.md" in dict(WorkItemService._expected_documents(unit)), \
            "acceptance 必须能被定位(report_kind 闭集 + dir 修正的意义所在)"
        print("PASS WorkItem 共享 Context:root_ref 真被解引用 · 缺口可见 · 只检测不创建")

        # ── ⑧ 关单汇总(ADR 0085 ④)——是汇总不是门 ──────────────────────────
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
