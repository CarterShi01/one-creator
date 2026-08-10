#!/usr/bin/env python3
"""goal 公民对象化 —— **对等性证明 #1 与 #3**(ADR 0103 打样)。

    python3 brain-mcp/tests/selftest_goal_reflect.py

证明什么:反射出的 MCP 面与今天手写的那份**逐条相同**。
证明不齐就不许翻开关(G5),更不许开始第二个公民。

    #1 工具面零漂移 —— 名字 · inputSchema 键集 · 无 budget/status · area 是 enum
    #3 读面零漂移   —— templates 集合 · list 有序 · 5 个 URI 的 read() 输出

⚠️ 比的是**解析后的对象**不是字符串:JSON 键序与 indent 差异不该算失败。
"""
import hashlib
import inspect
import json
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

import egress as W                       # noqa: E402
import citizen_reflect as reflect        # noqa: E402

sys.path.append(_REPO)
from goal.manager import GoalManager, configure_ports    # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _diff(label, expected, actual, limit=3):
    """结构化 diff —— 报第一处不同,不是甩一整坨。"""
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
    """原 `goal/core/*.schema.json` 的每条约束,类都必须接住。

    ★ 2026-08-10(G8-2):两份 schema 文件**已删**,约束的唯一真相源是 `goal/model.py`。
    本组断言的角色随之变了 —— 它原是"删之前证明覆盖"的前置门,现在是
    **约束本身的回归**:每条曾经写在 schema 里的规则,这里都有一个违例守着,
    改坏任何一条当场红。所以它不随 schema 一起删,反而更要紧了。

    删除时的证据(一次性,记在这里而不是靠记忆):在装了 `jsonschema` 的机器上,
    两份 schema 对当时的 `core/*.yaml` **0 错误**;`⑨ schema↔类逐关键字同步闸` 26 条
    与本组 46 条构造式反证**全绿** —— 即「类 ⊇ schema」被机械证过。
    ⑨ 随 schema 文件一并摘除(它的比对对象没了),证据落在 ADR 0103 与本注释。

    形式:对每条约束造一个违例,断言 `check()` 抓得到。抓不到 = 约束丢了。
    """
    from goal.model import Area, Goal

    # (类, 字段, 违例值, 这条对应 schema 里的哪一句)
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

    # slug 形状:schema 是 pattern,类是 KEY_RE(在 check() 里)
    probe = Area(**{"slug": "Bad Slug", "title": "t", "why": "十个字以上的理由在这里",
                    "standard": "健康判据五字", "status": "paused", "budget": 0,
                    "objects": ["Note"]})
    chk("④ slug 形状被接住(areas.slug pattern)",
        # ⚠️ 断言盯【行为】不盯【话术】(2026-08-10 修):原来写的是
        #    `any("形状非法" in e ...)`,`93f78aa2` 把这句文案改成"形状不合"之后
        #    这条就红了 —— 闸一直是好的,红的是断言。文案不是契约,别拿它当判据。
        any("slug" in e for e in probe.check()), probe.check())

    # 反向:schema 里**没有**但类**更强**的那条 —— area 必须是 active 领域
    chk("④ area 活引用比 schema 更强(schema 只查 slug 形状)",
        Goal.__fields__["area"].ref_to is Area)



def main():
    # 反射器要拿 egress 裁剪器 —— 出境是 brain-mcp 的横切边界,声明层不自带第二份
    configure_ports(area_record=W.area_record, goal_record=W.goal_record)

    print("── #0 地址模板:单占位符与多占位符 ─────────────────────────")
    #
    # `read_uri`/`_fill`/`_template_params` 曾**三处共同假设恰好一个占位符**。
    # goal(`area://{area}`)与 project(`project://{project}`)都只有一个,所以打样期
    # 没压到;team 的 `team://surface/{project}/{scope}` 与
    # `team://resources/{project}/{hand}` 各有两个 —— 实测 134 个读点里 36 个
    # `ResourceNotFound`(2026-08-10 · handoff 014)。这几条断言守着它别退回去。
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
    # `resource_templates` / `resource_list` / `_contents` 三处曾**硬编码**
    # `application/json`。goal/project/team 恰好全是它,所以三次迁移都没压到;
    # context 的 6 个模板是 markdown 与 artifact+json —— 而 MCP 客户端是**按 mimeType
    # 决定怎么解析载荷**的,硬编码不是装饰性差异(2026-08-10 · lane-b 023)。
    from domain import Manager as _M, read as _read                  # noqa: PLC0415

    class _Mime(_M, profile="p", domain="mimeprobe"):
        """探针。"""

        @_read(address="probe://json", name="j", title="J")
        def as_json(self):
            """缺省。"""
            return {"a": 1}

        @_read(address="probe://md", name="m", title="M", mime="text/markdown")
        def as_markdown(self):
            """声明成 markdown。"""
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
    # `annotations.audience` = **这份内容给谁看**;与 `visibility`(调用方**有权**看什么)
    # 是两回事。三处曾硬编码 `["assistant"]`,而 context 的 `repo://`/`work://`/
    # `artifact://` 是 `["user","assistant"]` —— 硬编码会把它们从用户可见面上
    # 悄悄摘掉(2026-08-10 · lane-b 025 §3)。
    class _Aud(_M, profile="p", domain="audprobe"):
        """探针。"""

        @_read(address="aud://bot", name="b", title="B")
        def bot_only(self):
            """缺省。"""
            return {"a": 1}

        @_read(address="aud://both", name="h", title="H",
               audience=("user", "assistant"))
        def both(self):
            """人也读。"""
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
    chk("① 写工具名集合 == {goal_upsert, area_upsert}",
        writes == {"goal_upsert", "area_upsert"}, sorted(writes))

    # 基准是 **G0 冻结的结构快照**,不是活的旧函数 —— 旧函数 G6 会被删,
    # 而这条断言必须在旧实现消失之后仍然守得住"面没漂"。
    with open(os.path.join(_HERE, "fixtures", "goal-surface-baseline.v1.json"),
              encoding="utf-8") as stream:
        BASELINE = json.load(stream)

    for name in ("goal_upsert", "area_upsert"):
        expected = set(BASELINE["tools"][name]["params_mcp"])
        reflected = set(tools[name]["inputSchema"]["properties"])
        chk("② %s 参数集与 G0 冻结基线一致" % name,
            reflected == expected, sorted(reflected ^ expected))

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
    # ★ 2026-08-10:从两个变三个 —— `focus_update` 是**有意**加的面(欠账 #1,
    #   出处 `domain-resource-protocol.md` §4.3)。这条断言守的是"面没漂",
    #   所以补齐一个操作时它**必须**跟着改,且只能在补齐那个 commit 里改。
    chk("② 真实 registrar 只注册三个 implemented 工具",
        set(fake.registered) == {"goal_upsert", "area_upsert", "focus_update"},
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

    old_override = os.environ.get("OC_GOAL_AREAS")
    old_flag = os.environ.get("OC_ALLOW_DECL_OVERRIDE")
    try:
        with tempfile.TemporaryDirectory() as temp:
            malformed = os.path.join(temp, "areas.yaml")
            with open(malformed, "w", encoding="utf-8") as stream:
                stream.write("version: 2\nextra: true\nareas: []\n")
            os.environ["OC_ALLOW_DECL_OVERRIDE"] = "1"
            os.environ["OC_GOAL_AREAS"] = malformed
            Area.__store__.invalidate()
            container_errors = Area.check_all()
    finally:
        if old_override is None:
            os.environ.pop("OC_GOAL_AREAS", None)
        else:
            os.environ["OC_GOAL_AREAS"] = old_override
        if old_flag is None:
            os.environ.pop("OC_ALLOW_DECL_OVERRIDE", None)
        else:
            os.environ["OC_ALLOW_DECL_OVERRIDE"] = old_flag
        Area.__store__.invalidate()
    chk("②o 容器 version/additionalProperties/minItems 都被检查",
        all(any(marker in error for error in container_errors)
            for marker in ("version", "未声明顶层字段", "至少 1 项")), container_errors)

    print("── #3 读面零漂移 ────────────────────────────────────────────")

    # 基准是 G0 录下的**旧手写实现的真实输出**(fixture 里的 `legacy_surface`)。
    # G8 之后 `goal_resources.py` 已退化为对反射的委派,拿它当基准是自证,
    # 所以基准必须是冻结的那一份。
    legacy = BASELINE["legacy_surface"]
    legacy_templates = {t["uriTemplate"]: t for t in legacy["__templates__"]}
    new_templates = {t["uriTemplate"]: t for t in reflect.resource_templates(GoalManager)}
    chk("⑤ resource URI 集合与冻结基线相同(5 个)",
        set(legacy_templates) == set(new_templates),
        sorted(set(legacy_templates) ^ set(new_templates)))
    same = all(legacy_templates[u] == new_templates.get(u) for u in legacy_templates)
    if not same:
        for u in legacy_templates:
            _diff("templates[%s]" % u, legacy_templates[u], new_templates.get(u))
    chk("⑤b 每条 template 的元数据(name/title/mimeType/annotations)相同", same)

    # ── 内容断言:只在声明源自 G0 未变时跑 ──────────────────────────────
    # 创始人改 goal/core/*.yaml 是正常操作,不该让这条假红;
    # 但只要没改,它就是一条**逐字节**的真证明。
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
        chk("⑦b read() 的 text 逐字节相同(indent/ensure_ascii 一致)",
            not text_mismatch, text_mismatch)

    # founder-only 闸:partner 读 goal://focus 必须 not-found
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
