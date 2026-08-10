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
    """`goal/core/*.schema.json` 的每条约束,类都必须接住。

    本机装不了 `jsonschema`(没有 pip),所以不能"启用 schema 跑一遍"来证明覆盖。
    改成**构造式反证**:对每条约束造一个违例,断言 `check()` 抓得到。
    抓不到 = 类不是 schema 的超集 = **不许删 schema 文件**(brief §0.4 前置门)。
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
        any("形状非法" in e for e in probe.check()), probe.check())

    # 反向:schema 里**没有**但类**更强**的那条 —— area 必须是 active 领域
    chk("④ area 活引用比 schema 更强(schema 只查 slug 形状)",
        Goal.__fields__["area"].ref_to is Area)

    _schema_files_in_sync()


# JSON Schema 关键字 → `Field` 属性。两边同一组约束的两种记法。
_KEYWORD_TO_FIELD = {
    "maxLength": "maxlen", "minLength": "minlen", "pattern": "pattern",
    "enum": "choices", "minimum": "minimum", "maximum": "maximum",
    "maxItems": "maxitems",
}


def _schema_subset(expected, actual, path="$", differences=None):
    """旧 schema 的约束必须全部出现在派生 schema 中;允许派生契约更强。"""
    differences = [] if differences is None else differences
    ignored = {"$schema", "$id", "title", "description", "$comment"}
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            differences.append("%s 类型不同" % path)
            return differences
        for key, value in expected.items():
            if key in ignored:
                continue
            if key not in actual:
                differences.append("%s 缺 %s" % (path, key))
                continue
            _schema_subset(value, actual[key], "%s.%s" % (path, key), differences)
    elif isinstance(expected, list):
        if expected != actual:
            differences.append("%s %r != %r" % (path, expected, actual))
    elif expected != actual:
        differences.append("%s %r != %r" % (path, expected, actual))
    return differences


def _schema_files_in_sync():
    """`core/*.schema.json` 与类的字段修饰**逐条相等**(ADR 0103 G8-2)。

    本该删掉 schema 文件(约束已搬进类),但删它的前置门是"装上 jsonschema 验一遍",
    本机没有 pip,门过不了 —— 所以**不删**。

    留着就意味着一份重复。这道闸让那份重复**焊死**:schema 改了类没跟、
    或类改了 schema 没跟,当场红。重复必须是断言,不能是注释。
    """
    from domain import schema as domain_schema
    from goal.model import Area, Goal
    for name, cls in (("areas", Area), ("goals", Goal)):
        path = os.path.join(_REPO, "goal", "core", "%s.schema.json" % name)
        with open(path, encoding="utf-8") as stream:
            legacy_schema = json.load(stream)
        differences = _schema_subset(legacy_schema, domain_schema.of_citizen_document(cls))
        chk("⑨ %s 旧严格 schema 是 Citizen 派生 schema 的子集" % name,
            not differences, differences[:5])
        items = legacy_schema["properties"][name]["items"]
        for fname, jschema in items["properties"].items():
            if fname == cls.__key__:                       # 主键由 KEY_RE 管
                continue
            spec = cls.__fields__.get(fname)
            if spec is None:
                chk("⑨ %s.%s 在类里存在" % (name, fname), False)
                continue
            for keyword, attribute in _KEYWORD_TO_FIELD.items():
                if keyword not in jschema:
                    continue
                # 引用字段的 Field 不复制目标 key 的 pattern;派生 schema 会从目标
                # `__key_field__` 带回 pattern,并再加 active enum(上面的 subset 闸已证明)。
                if keyword == "pattern" and spec.ref_to is not None:
                    chk("⑨ %s.%s 的 pattern 由目标 key 契约继承" % (name, fname),
                        spec.ref_to is not None)
                    continue
                expected = jschema[keyword]
                actual = getattr(spec, attribute)
                if attribute == "choices":
                    actual = list(actual or [])
                chk("⑨ %s.%s 的 %s 与 schema 一致" % (name, fname, keyword),
                    actual == expected, (actual, expected))
            sub = jschema.get("items")
            if sub:
                chk("⑨ %s.%s 声明了元素形状" % (name, fname), spec.item is not None)
                for keyword, attribute in _KEYWORD_TO_FIELD.items():
                    if keyword in sub and spec.item is not None:
                        chk("⑨ %s.%s[] 的 %s 与 schema 一致" % (name, fname, keyword),
                            getattr(spec.item, attribute) == sub[keyword],
                            (getattr(spec.item, attribute), sub[keyword]))
            if jschema.get("minItems"):
                chk("⑨ %s.%s 的 minItems 由 nonempty 承担" % (name, fname), spec.nonempty)


def main():
    # 反射器要拿 egress 裁剪器 —— 出境是 brain-mcp 的横切边界,声明层不自带第二份
    configure_ports(area_record=W.area_record, goal_record=W.goal_record)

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
    chk("② 真实 registrar 只注册两个 implemented 工具",
        set(fake.registered) == {"goal_upsert", "area_upsert"}, sorted(fake.registered))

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
