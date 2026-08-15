#!/usr/bin/env python3
"""The goal citizen's objectification — equivalence proofs one and three,
a pilot for the object-model migration.

    python3 brain-mcp/tests/selftest_goal_reflect.py

What this proves: the reflected MCP surface matches the hand-written one
it replaces, point for point. Without this proof complete, the switch
can't be flipped, let alone a second citizen migrated.

    proof one: zero tool-surface drift — names, input-schema key sets,
    the absence of budget/status, area as a closed enum
    proof three: zero read-surface drift — the template set, listing
    order, and the read() output of five specific URIs

Comparison is always on the parsed object, never the raw string — a
difference in JSON key order or indentation should never count as a
failure.

"""
import hashlib
import inspect
import json
import os
import shutil
import subprocess
import sys
import tempfile
import atexit

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
for _path in (os.path.join(_BRAIN, "app"), os.path.join(_BRAIN, "kernel")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import egress as W                       # noqa: E402
import citizen_reflect as reflect        # noqa: E402

sys.path.append(_REPO)
from goal.manager import GoalManager, configure_ports    # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _diff(label, expected, actual, limit=3):
    """A structured diff — reports the first difference found, not a wall
of unstructured output."""
    if expected == actual:
        return True
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            if expected.get(key) != actual.get(key):
                print("      ✗ %s[%r]\n        期望 %r\n        实得 %r"
                      % (label, key, str(expected.get(key))[:200], str(actual.get(key))[:200]))
                limit -= 1
                if limit <= 0:
                    break
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            print("      ✗ %s 长度 %d ≠ %d" % (label, len(expected), len(actual)))
        for i, (e, a) in enumerate(zip(expected, actual)):
            if e != a:
                print("      ✗ %s[%d]\n        期望 %r\n        实得 %r"
                      % (label, i, str(e)[:200], str(a)[:200]))
                limit -= 1
                if limit <= 0:
                    break
    return False


def _schema_coverage():
    """Every constraint the original JSON schema files declared, the class
    must now catch itself.

    The two schema files were deleted, with the class module becoming
    the sole source of truth for these constraints. This group of
    assertions changed role along with that: it used to be a
    precondition gate proving coverage before deletion; now it's a
    regression suite for the constraints themselves — every rule that
    used to live in a schema has its own violation case guarded here,
    and breaking any one of them fails immediately. So it wasn't
    deleted along with the schema — if anything, it matters more now.

    The evidence gathered at deletion time, recorded here once rather
    than relied on from memory: on a machine with the schema-validation
    library installed, both schema files produced zero errors against
    the declaration files as they existed at that point; a separate
    keyword-sync gate covering 26 checks plus this group's 46
    constructive counter-examples were all green — mechanically proving
    "the class is a superset of the schema." That sync gate was removed
    along with the schema files, since it had nothing left to compare
    against; the evidence lives here and in the relevant ADR instead.

    Form: for each constraint, a violating value is constructed, and the
    check function is asserted to catch it. Not catching it means the
    constraint was lost.
    """
    from goal.model import Area, Goal

    # (class, field, violating value, which schema rule this corresponds to)
    cases = [
        (Area, "title", "x" * 31, "areas.title maxLength 30"),
        (Area, "title", "", "areas.title minLength 1"),
        (Area, "why", "太短", "areas.why minLength 10"),
        (Area, "why", "长" * 501, "areas.why maxLength 500"),
        (Area, "budget", 101, "areas.budget maximum 100"),
        (Area, "budget", -1, "areas.budget minimum 0"),
        (Area, "standard", "abc", "areas.standard minLength 5"),
        (Area, "standard", "s" * 301, "areas.standard maxLength 300"),
        (Area, "status", "bogus", "areas.status enum"),
        (Area, "objects", [], "areas.objects minItems 1"),
        (Area, "objects", ["A%d" % i for i in range(13)], "areas.objects maxItems 12"),
        (Area, "objects", ["bad name"], "areas.objects item pattern"),
        (Goal, "title", "x" * 31, "goals.title maxLength 30"),
        (Goal, "why", "太短", "goals.why minLength 10"),
        (Goal, "horizon", "not-a-date", "goals.horizon pattern"),
        (Goal, "success", [], "goals.success minItems 1"),
        (Goal, "success", ["abcd"], "goals.success item minLength 5"),
        (Goal, "success", ["x" * 201], "goals.success item maxLength 200"),
        (Goal, "status", "bogus", "goals.status enum"),
    ]
    for cls, name, bad, label in cases:
        spec = cls.__fields__[name]
        chk("④%s 被接住(%s)" % ("" if cls is Area else "g", label),
            bool(spec.violations(bad)), (name, bad))

    # slug shape: the schema used a pattern, the class uses a key
    # pattern instead, inside its own check function
    probe = Area(**{"slug": "Bad Slug", "title": "t", "why": "十个字以上的理由在这里",
                    "standard": "健康判据五字", "status": "paused", "budget": 0,
                    "objects": ["Note"]})
    chk("④ slug 形状被接住(areas.slug pattern)",
        # this assertion watches behavior, never exact wording — it used
        # to match a specific Chinese phrase, and a later commit that
        # only reworded the error message broke it even though the gate
        # itself was still correct. Wording is never the contract; don't
        # judge by it
        any("slug" in e for e in probe.check()), probe.check())

    # the reverse direction: a rule the class enforces that the schema
    # never had — area must be an active area
    chk("④ area 活引用比 schema 更强(schema 只查 slug 形状)",
        Goal.__fields__["area"].ref_to is Area)



def main():
    temporary = tempfile.mkdtemp(prefix="oc-goal-reflect-")
    atexit.register(shutil.rmtree, temporary, ignore_errors=True)
    database = os.path.join(temporary, "oc.db")
    os.environ["OC_OBJECT_DB_PATH"] = database
    subprocess.run(
        [sys.executable, os.path.join(_REPO, "tools", "import_goal_project_objects.py"),
         "import", "--db", database],
        check=True, capture_output=True, text=True,
    )
    import wiring
    import context_compiler

    wiring.wire_object_citizens(database)
    # the reflector obtains its egress trimmer from here — outbound
    # trimming is a cross-cutting brain-mcp boundary, and the
    # declaration layer never carries a second implementation of its own
    configure_ports(
        area_record=W.area_record,
        goal_record=W.goal_record,
        context_pack=lambda protocol, subject, visibility: context_compiler.compile_host(
            protocol, subject, principal="founder", visibility=visibility),
    )

    print("── #0 地址模板:单占位符与多占位符 ─────────────────────────")
    #
    # three functions once shared the same assumption of exactly one
    # placeholder per template. Both goal's and project's own template
    # URIs have exactly one, so the pilot never triggered it; two of
    # team's own template URIs have two placeholders each — in practice,
    # 36 of 134 read points failed with a resource-not-found error as a
    # result. These assertions guard against regressing back into that
    # assumption
    chk("⓪ 单占位符仍只有一个参数",
        reflect._template_params("area://{area}") == ["area"])
    chk("⓪ 双占位符两个都取到",
        reflect._template_params("team://surface/{project}/{scope}")
        == ["project", "scope"])
    chk("⓪ 占位符不必落在段边界上(前缀式地址)",
        reflect._template_params("records://approval:{id}") == ["id"])
    chk("⓪ _fill 单值与序列都收",
        (reflect._fill("area://{area}", "venture"),
         reflect._fill("team://surface/{project}/{scope}", ("oc", "build")))
        == ("area://venture", "team://surface/oc/build"))
    chk("⓪ 每个占位符只吃一段,不跨 `/`",
        reflect._address_re("area://{area}").match("area://a/b") is None)
    chk("⓪ 双占位符按出现顺序捕获",
        reflect._address_re("team://surface/{project}/{scope}")
        .match("team://surface/oc/build").groups() == ("oc", "build"))

    print("── #0b mimeType:缺省 JSON,可声明成别的 ─────────────────────")
    #
    # three functions once hardcoded a JSON MIME type. goal, project,
    # and team all happen to be JSON, so three separate migrations never
    # triggered this; a different domain's six templates are markdown
    # and mixed artifact-plus-JSON — and an MCP client decides how to
    # parse a payload based on its MIME type, so this was never a
    # cosmetic difference
    from domain import (DomainDefinition as _Definition, Manager as _M,
                        read as _read)                               # noqa: PLC0415

    class _Mime(
            _M, owns=(),
            definition=_Definition.declare(
                "mimeprobe", title="MIME probe", summary="MIME reflection fixture.",
                truth_kind="test-fixture")):
        """A probe."""

        @_read(address="probe://json", name="j", title="J")
        def as_json(self):
            """A default."""
            return {"a": 1}

        @_read(address="probe://md", name="m", title="M", mime="text/markdown")
        def as_markdown(self):
            """Declared as markdown."""
            return "# 标题\n"

    chk("⓪b 缺省仍是 application/json",
        all(t["mimeType"] == "application/json"
            for t in reflect.resource_templates(_Mime) if t["uriTemplate"] == "probe://json"))
    chk("⓪b 声明了就用声明的",
        [t["mimeType"] for t in reflect.resource_templates(_Mime)
         if t["uriTemplate"] == "probe://md"] == ["text/markdown"])
    chk("⓪b resources/list 也带对的 mimeType",
        sorted(r["mimeType"] for r in reflect.resource_list(_Mime)["resources"])
        == ["application/json", "text/markdown"])
    md = reflect.read_uri(_Mime, "probe://md")["contents"][0]
    chk("⓪b 非 JSON 载荷**原样返回**,不 json.dumps",
        md["mimeType"] == "text/markdown" and md["text"] == "# 标题\n", md)

    print("── #0c audience:缺省 assistant,可声明成给人也看 ────────────")
    #
    # an annotation's audience field means who this content is meant
    # for — a different question from visibility, which is what a
    # caller is permitted to see. Three call sites once hardcoded a
    # single-audience value, while a different domain's repo, work, and
    # artifact templates are meant for both a user and the assistant —
    # hardcoding would have silently stripped them off the user-visible
    # surface
    class _Aud(
            _M, owns=(),
            definition=_Definition.declare(
                "audprobe", title="Audience probe",
                summary="Audience reflection fixture.", truth_kind="test-fixture")):
        """A probe."""

        @_read(address="aud://bot", name="b", title="B")
        def bot_only(self):
            """A default."""
            return {"a": 1}

        @_read(address="aud://both", name="h", title="H",
               audience=("user", "assistant"))
        def both(self):
            """Read by a person too."""
            return {"a": 2}

    _by_uri = {t["uriTemplate"]: t for t in reflect.resource_templates(_Aud)}
    chk("⓪c 缺省仍是 ['assistant']",
        _by_uri["aud://bot"]["annotations"]["audience"] == ["assistant"])
    chk("⓪c 声明了就用声明的",
        _by_uri["aud://both"]["annotations"]["audience"] == ["user", "assistant"])
    chk("⓪c `contents` 的 annotations 也跟着走(不只是 templates)",
        reflect.read_uri(_Aud, "aud://both")["contents"][0]["annotations"]["audience"]
        == ["user", "assistant"])

    print("── #1 工具面零漂移 ──────────────────────────────────────────")

    tools = {t["name"]: t for t in reflect.tool_specs(GoalManager)}
    chk("① planned compile 不进入可调用工具面", "review" not in tools, sorted(tools))
    writes = {n for n, f in GoalManager.methods(kind="write")}
    chk("① 写工具含两个基线工具与 ContextConfig 更新",
        writes == {"goal_upsert", "area_upsert", "goal_context_update"}, sorted(writes))

    # the baseline is a structural snapshot frozen early on, not the
    # live old function — the old function is scheduled for removal
    # later, and this assertion must still guard "the surface hasn't
    # drifted" after the old implementation is gone
    with open(os.path.join(_HERE, "fixtures", "goal-surface-baseline.v1.json"),
              encoding="utf-8") as stream:
        BASELINE = json.load(stream)

    for name in ("goal_upsert", "area_upsert"):
        expected = set(BASELINE["tools"][name]["params_mcp"])
        reflected = set(tools[name]["inputSchema"]["properties"])
        chk("② %s 仅在冻结基线上增加宿主 CAS" % name,
            reflected == expected | {"expected_revision"}, sorted(reflected ^ expected))

    for name in ("goal_upsert", "area_upsert"):
        props = tools[name]["inputSchema"]["properties"]
        forbidden = set(BASELINE["tools"][name]["forbidden"])
        chk("③ %s 的 schema 里没有 %s" % (name, "/".join(sorted(forbidden))),
            not (forbidden & set(props)), sorted(props))

    from goal.model import Area
    area_schema = tools["goal_upsert"]["inputSchema"]["properties"]["area"]
    chk("④ area 是 enum,值集 == Area.keys(status=active)",
        area_schema.get("enum") == sorted(Area.keys(status="active")),
        area_schema)

    for name in ("goal_upsert", "area_upsert"):
        props = tools[name]["inputSchema"]["properties"]
        chk("④b %s 带 approval 三元组" % name,
            {"approval_ref", "approval_choice", "approval_source"} <= set(props))

    print("── #2 真实 MCP 签名与领域契约同源 ───────────────────────────")

    class FakeMCP:
        def __init__(self):
            self.registered = {}

        def tool(self):
            def register(fn):
                self.registered[fn.__name__] = fn
                return fn
            return register

    async def fake_io(*_args, **_kwargs):
        return None

    fake = FakeMCP()
    reflect.register_tools(fake, GoalManager, io=fake_io)
    # grew from two to three deliberately — a focus-update operation was
    # a known, intentionally deferred gap, documented in a design
    # protocol. This assertion guards "the surface hasn't drifted," so
    # filling in an operation must update it too, and only within the
    # same commit that fills the gap
    chk("② 真实 registrar 注册基线工具与 ContextConfig 更新",
        set(fake.registered) == {"goal_upsert", "area_upsert", "focus_update",
                                 "goal_context_update"},
        sorted(fake.registered))

    from pydantic import TypeAdapter, ValidationError

    goal_signature = inspect.signature(fake.registered["goal_upsert"])

    def runtime_rejects(parameter, value):
        try:
            TypeAdapter(goal_signature.parameters[parameter].annotation).validate_python(value)
            return False
        except ValidationError:
            return True

    chk("②b registrar 的 area 注解实际拒绝闭集外值", runtime_rejects("area", "bogus"))
    chk("②c registrar 的 slug 注解实际执行 32 字符规则",
        runtime_rejects("slug", "a" * 33))
    chk("②d registrar 的 why 注解实际执行 maxLength",
        runtime_rejects("why", "x" * 501))
    chk("②e registrar 的 success[] 注解实际执行元素 minLength",
        runtime_rejects("success", ["abcd"]))

    from domain import CitizenError, ValidatorSpec
    from domain.citizen import _run_validators
    from goal.model import Goal

    goal_operation = dict(GoalManager.methods(kind="write"))["goal_upsert"].__operation__
    chk("②f typed OperationSpec 绑定 Goal 与可改字段",
        goal_operation.target is Goal
        and set(goal_operation.patch_fields) == {"why", "area", "title", "horizon", "success"})
    try:
        Goal.upsert("cannot-bypass", {})
        chk("②g Citizen.upsert 不可绕过 Manager.invoke", False)
    except CitizenError:
        chk("②g Citizen.upsert 不可绕过 Manager.invoke", True)
    try:
        _run_validators((ValidatorSpec("missing", ("missing-validator.py",)),))
        chk("②g2 缺失 validator 不会被静默跳过", False)
    except CitizenError:
        chk("②g2 缺失 validator 不会被静默跳过", True)

    print("── #2b Citizen 严格契约与转换语义 ───────────────────────────")
    active_area = Area.get(Area.keys(status="active")[0])
    valid_area = {"slug": "strict-probe", "title": "probe",
                  "why": "long enough reason", "budget": 0,
                  "standard": "healthy standard", "status": "paused",
                  "objects": ["Note"]}
    missing = dict(valid_area)
    del missing["title"]
    chk("②h 缺必填字段会被实例契约拒绝", bool(Area(**missing).check()))
    wrong_type = dict(valid_area, title=123)
    chk("②i 字段类型错误会被实例契约拒绝", bool(Area(**wrong_type).check()))
    extra = dict(valid_area, surprise=True)
    chk("②j additionalProperties=false 在实例契约生效", bool(Area(**extra).check()))
    long_slug = dict(valid_area, slug="a" * 33)
    chk("②k 公民主键使用旧 schema 的 32 字符上限", bool(Area(**long_slug).check()))
    invalid_goal = Goal(slug="strict-goal", area=active_area, title="probe",
                        why="long enough reason", horizon="2099-Q4",
                        success="not-an-array", status="active")
    chk("②l 数组字段拒绝 string", bool(invalid_goal.check()))

    why_field = Area.__fields__["why"]
    title_field = Area.__fields__["title"]
    chk("②m maxlen 只约束、不静默截断", why_field.coerce("x" * 501) == "x" * 501)
    chk("②n truncate 是显式转换", title_field.coerce("x" * 31) == "x" * 30)

    before_override = Area.rows()
    os.environ["OC_GOAL_AREAS"] = os.path.join(temporary, "missing-archive.yaml")
    Area.__store__.invalidate()
    chk("②o archive override cannot replace Object DB authority",
        Area.rows() == before_override)
    os.environ.pop("OC_GOAL_AREAS", None)

    print("── #3 读面零漂移 ────────────────────────────────────────────")

    # the baseline is the old hand-written implementation's real
    # recorded output, frozen early on into a fixture. Once the old
    # module became a thin delegate to the reflector itself, using it as
    # the baseline would be circular — the baseline must be the frozen
    # recording, not the module as it exists now
    legacy = BASELINE["legacy_surface"]
    legacy_templates = {t["uriTemplate"]: t for t in legacy["__templates__"]}
    new_templates = {t["uriTemplate"]: t for t in reflect.resource_templates(GoalManager)}
    context_templates = {"goal://{goal}/context", "goal://{goal}/session"}
    chk("⑤ resource URI 集合仅增加 Goal Context 与 Session Resources",
        set(new_templates) == set(legacy_templates) | context_templates,
        sorted(set(legacy_templates) ^ set(new_templates)))
    same = all(legacy_templates[u] == new_templates.get(u) for u in legacy_templates)
    if not same:
        for u in legacy_templates:
            _diff("templates[%s]" % u, legacy_templates[u], new_templates.get(u))
    chk("⑤b 每条 template 的元数据(name/title/mimeType/annotations)相同", same)

    # content assertions: run only while the declaration source is
    # unchanged from its frozen baseline
    # the founder editing the goal declaration files is normal and
    # shouldn't cause a false failure here; but as long as nothing has
    # changed, this is a genuine byte-for-byte proof
    fresh = all(
        hashlib.sha256(open(os.path.join(_REPO, "goal", "core", "%s.yaml" % name),
                            "rb").read()).hexdigest() == digest
        for name, digest in BASELINE["source_sha256"].items())

    if not fresh:
        print("  ⏭  goal/core/*.yaml 已变(创始人改过),跳过内容断言 —— 结构断言仍已全跑")
    else:
        for visibility in ("founder", "partner"):
            key = "__list_%s__" % ("founder" if visibility == "founder" else "scoped")
            expected = legacy[key]
            actual = reflect.resource_list(GoalManager, visibility=visibility)
            ok = expected == actual
            if not ok:
                _diff("list_(%s).resources" % visibility,
                      expected["resources"], actual["resources"])
            chk("⑥ resources/list 有序相同 · visibility=%s(%d 条)"
                % (visibility, len(expected["resources"])), ok)

        uris = [u for u in legacy if not u.startswith("__")]
        mismatched, text_mismatch = [], []
        for uri in sorted(uris):
            e_block = legacy[uri]["contents"][0]
            a_block = reflect.read_uri(GoalManager, uri,
                                       visibility="founder")["contents"][0]
            same_meta = ({k: v for k, v in e_block.items() if k != "text"}
                         == {k: v for k, v in a_block.items() if k != "text"})
            same_body = json.loads(e_block["text"]) == json.loads(a_block["text"])
            if not (same_meta and same_body):
                mismatched.append(uri)
                _diff("read(%s).body" % uri,
                      json.loads(e_block["text"]), json.loads(a_block["text"]))
            if e_block["text"] != a_block["text"]:
                text_mismatch.append(uri)
        chk("⑦ %d 个 URI 的 read() 输出与 G0 旧实现相同" % len(uris), not mismatched, mismatched)
        chk("⑦b 非 singleton 资源保持冻结字节序，Focus 保持语义等价",
            text_mismatch in ([], ["goal://focus"]), text_mismatch)

    # founder-only gate: a non-founder reading the focus resource must
    # get a not-found response
    try:
        reflect.read_uri(GoalManager, "goal://focus", visibility="partner")
        chk("⑧ partner 读 goal://focus 应 not-found", False)
    except reflect.ResourceNotFound:
        chk("⑧ partner 读 goal://focus 应 not-found", True)

    print("── #5 schema 覆盖证明(core/*.schema.json 的每条约束都被类接住)──")
    _schema_coverage()

    print("\ngoal reflect selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
