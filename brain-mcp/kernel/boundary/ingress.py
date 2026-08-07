"""brain-mcp · gate/ingress — 意图白名单与校验(ADR 0063 裁决 D/E,经 ADR 0071 扩面)。

公网写进 bus `cockpit` 分支的是**提案**,不是真相。私域这一侧必须先过白名单再应用。
跨信任域的入站数据天然不可信——这是 OC 已验证的 DMZ 消毒肌肉(idea-factory → DMZ → workflow)
在新边界上的同一条线。

**白名单是允许集,不是拒绝集**:没被显式列出的 target/op 一律拒绝。

★ ADR 0071【功能面对等】:公网的**功能 scope 与私域对齐**,只有**数据 scope**由
`exposure` 分级。故 TARGETS 不再是 0063 裁决 E 的「只限 memory/team 两样」—— 那条是
**功能限制**而非安全边界,已被 0071 推翻。安全边界(SLUG_RE 防路径穿越、构造式白名单、
私域零入站、只走既有写入路径)**一条不放**。
"""
import re

# ADR 0071:功能面对等 —— 私域能建项目,公网就能建项目。
# ADR 0073:goal 是第三张声明表(team / project / goal),同一条纪律。
# ADR 0076:goal 拆成两个海拔 —— 领域(area,永不结束)与目标(goal,有终点),故多一个 target。
# ⚠️ **本闭集与公网 `oc-cockpit/panel/src/ingress.ts` 的 TARGETS 必须同步。**
#   只改这边 → 公网早失败先拦(用户看到 400,吵但安全);
#   只改公网 → 面板收下、私域静默拒掉(用户看到"提交成功但什么都没发生")—— **静默失败,更危险**。
TARGETS = ("memory", "team", "project", "goal", "area")
OPS = ("upsert",)

MAX_CONTENT = 20000
REQUIRED = ("id", "target", "op")

# slug 必须落在 `brain-mcp/domains/project/project.py::normalize()` 的**值域**里:
# 首尾字母数字,中间只许 [a-z0-9._-],长度 ≤64。
#
# ⚠ 这不是洁癖,是拦一条**私域任意路径写**:slug 一路流到
# `memory_tools.write(scope="project", slug=…)` → `projects_registry.memory_path(slug)`
# = `os.path.join(root(), slug) + "/memory.md"`,那里**不做任何 sanitize**,且
# `_project_file(create=True)` 会 `os.makedirs`。slug 传 `../../../…` 就能在私域任意
# 可写目录建 `memory.md` 并追加至多 MAX_CONTENT 的攻击者可控内容——而那类文件正是
# 要被注入进大脑提示词的东西(越界写 + 跨域提示词注入)。
#
# 触发面 = bus 的 cockpit 分支被污染(公网机被攻陷即够),**正是 ADR 0062/0063 让本模块
# 去挡的那个威胁模型**。故这里是第一道;`apply.py` 落地前还要查 slug ∈ 注册表(第二道)。
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")


class Rejected(Exception):
    """校验不通过。拒绝要留痕(ADR 0063:白名单外的字段被拒绝且留痕)。"""


def _s(v, n):
    return None if v is None else str(v)[:n]


def validate(it):
    """校验单条意图,返回**重新构造**的干净副本。

    注意是**构造**而非过滤:只有下面显式取出的字段能活下来,
    多带的字段(不论恶意还是手滑)一律进不去。
    """
    if not isinstance(it, dict):
        raise Rejected("意图不是对象")
    for k in REQUIRED:
        if not it.get(k):
            raise Rejected(f"缺必填字段 {k}")

    target, op = it["target"], it["op"]
    if target not in TARGETS:
        raise Rejected(f"target 不在白名单:{target}(只允许 {TARGETS})")
    if op not in OPS:
        raise Rejected(f"op 不在白名单:{op}(只允许 {OPS})")

    content = it.get("content") or (it.get("payload") or {}).get("content")
    if op == "upsert" and not content:
        raise Rejected("upsert 缺 content")
    if content and len(str(content)) > MAX_CONTENT:
        raise Rejected(f"content 超长(>{MAX_CONTENT})")

    slug = it.get("slug")
    if slug is not None and not SLUG_RE.match(str(slug)):
        raise Rejected(f"slug 非法:{str(slug)[:80]!r}(须匹配 {SLUG_RE.pattern})")

    scope = _s(it.get("scope"), 40) or "project"
    if target == "memory" and scope != "project":
        raise Rejected(f"memory scope 越界:{scope}(公网回流只允许 project)")

    # project(ADR 0071):公网建/改项目声明。slug 必填,content = description(唯一路由面,必填)。
    # ★ `exposure` 刻意**不接受** —— 构造式白名单天然挡住(不 pick 就不存在)。
    #   理由:exposure 是**数据 scope 的控制器**且是单向门(已出境收不回),
    #   ADR 0071 对齐的是**功能 scope**,数据 scope 仍由私域独占。公网建的项目一律
    #   落 private,要翻 public 得创始人在私域改 —— 漏配的后果保守而非泄漏。
    if target == "project":
        if not slug:
            raise Rejected("project 意图缺 slug(项目标识 = 看板名 = 记忆 namespace)")
        if not content:
            raise Rejected("project 意图缺 content(= description,唯一路由面,不允许空)")
        a = it.get("area")
        if a is not None and not SLUG_RE.match(str(a)):
            raise Rejected(f"project 的 area 非法:{str(a)[:40]!r}")
        g = it.get("goals")
        if g is not None:
            if not isinstance(g, (list, tuple)):
                raise Rejected("project 的 goals 必须是数组(服务哪些目标,多对多)")
            for x in g:
                if not SLUG_RE.match(str(x)):
                    raise Rejected(f"project 的 goals 含非法 slug:{str(x)[:40]!r}")
        # ★ storage-convergence M4:`members` 从零承重变成**可见性的唯一声明源**
        #   (中心 Memory 空间按它判读写,见 docs/design/memory-plane.md §3)。
        #   此前它有 schema、有消费者(`workitem_dispatch.visible`),却**没有任何写路径**
        #   —— `project_upsert` 连参数都没有,5 个项目 0 个写。声明了却写不进去 = 死字段。
        m = it.get("members")
        if m is not None:
            if not isinstance(m, (list, tuple)):
                raise Rejected("project 的 members 必须是数组(谁能看这个项目)")
            for x in m:
                if not SLUG_RE.match(str(x)):
                    raise Rejected(f"project 的 members 含非法用户 id:{str(x)[:40]!r}")

    # team(ADR 0071):公网**直接改**团队声明(推翻 0064「只收推荐」)。
    # scope 区分两个声明源:resource → capability/core/catalog.yaml · role → roster.yaml。
    # content = 该条目的 YAML 映射体(不含 name;name 从 slug 来)。
    if target == "team":
        if scope not in ("resource", "role"):
            raise Rejected(f"team 意图的 scope 须是 ['resource','role'],得到:{scope!r}")
        if not slug:
            raise Rejected("team 意图缺 slug(= 条目 name)")

    # goal(ADR 0073 建,0076 改):公网建/改**目标**声明。slug 必填,content = why。
    # ★ 0076 后 `budget` 已**不再是 goal 的字段**(它搬到了 area);`status` 仍不接受。
    #   目标的 area 归属可传(新建必须有,由 applier 判);值域在 applier 侧对账 areas.yaml。
    if target == "goal":
        if not slug:
            raise Rejected("goal 意图缺 slug(目标标识 = project 侧 goals[] 的引用值)")
        if not content:
            raise Rejected("goal 意图缺 content(= why,为什么这个目标值得追,不允许空)")
        a = it.get("area")
        if a is not None and not SLUG_RE.match(str(a)):
            raise Rejected(f"goal 的 area 非法:{str(a)[:40]!r}")

    # area(ADR 0076):公网建/改**领域**声明。slug 必填,content = why(永久理由)。
    # ★ `budget` 与 `status` 刻意**不接受** —— 构造式白名单天然挡住(不 pick 就不存在)。
    #   理由与 0073 同型,只是对象从 goal 换成了 area:budget 是 **project-learner 被考核的那个分母**。
    #   「错配度 = |实际份额 − budget|」——如果 agent 能改 budget,它就能通过调配额让错配
    #   自动消失(Goodhart)。**指标不能被被测者修改。** status 同理:把高错配领域改成
    #   archived 也能让告警消失。两者只能创始人在私域手改 goal/core/areas.yaml。
    if target == "area":
        if not slug:
            raise Rejected("area 意图缺 slug(领域标识 = goals/projects 侧 area 的引用值)")
        if not content:
            raise Rejected("area 意图缺 content(= why,这个域为什么值得占注意力,不允许空)")
        objs = it.get("objects")
        if objs is not None:
            if not isinstance(objs, (list, tuple)):
                raise Rejected("area 的 objects 必须是数组(该域的一等对象)")
            for o in objs:
                if not re.match(r"^[A-Z][A-Za-z]{1,30}$", str(o)):
                    raise Rejected(f"area 的 objects 含非法名:{str(o)[:40]!r}"
                                   f"(须大写开头的英文名词,如 Opportunity)")

    out = {
        "id": _s(it["id"], 120),
        "target": target,
        "op": op,
        "title": _s(it.get("title"), 200),
        "scope": scope,
        "slug": _s(it.get("slug"), 120),
        "category": _s(it.get("category"), 40),      # project 用;值域在 apply 側对账 labels.yaml
        "division": _s(it.get("division"), 40),      # project 用;值域 = team/core/labels.yaml
        "area": _s(it.get("area"), 40),              # project/goal 共用:归属领域(ADR 0076,单值)
        "content": _s(content, MAX_CONTENT),
        "submitted_at": _s(it.get("submitted_at"), 40),
    }
    if target == "goal":
        out["horizon"] = _s(it.get("horizon"), 12)
        succ = it.get("success")
        if succ is not None:
            if not isinstance(succ, (list, tuple)):
                raise Rejected("goal 的 success 必须是数组(人写的成功判据)")
            out["success"] = [_s(s, 200) for s in succ][:10]
    if target == "area":
        out["standard"] = _s(it.get("standard"), 300)
        objs = it.get("objects")
        if objs is not None:
            out["objects"] = [_s(o, 32) for o in objs][:12]
    if target == "project" and it.get("goals") is not None:
        # 服务哪些目标(多对多,ADR 0073)。**新建项目必填** —— 由 apply 侧对账 active 闭集,
        # 因为闭集在 goal/core/goals.yaml 里,本模块刻意不读别的声明源(职责是形校验)。
        out["goals"] = [_s(x, 32) for x in it["goals"]][:10]
    if target == "project" and it.get("members") is not None:
        # 可见性名单。**空数组与缺席不是一回事**:缺席 = 未分区(所有人可见,0091 §2
        # 「声明期的留白不是拒绝」);空数组 = 显式分区给零个人 = 谁都看不见。
        # 两者都合法,由 apply 侧原样落盘,不在这里替人做决定。
        out["members"] = [_s(x, 32) for x in it["members"]][:64]
    return out


def partition(pending):
    """把一批意图分成 (通过, 被拒[(id, 原因)])。**永不抛**——单条脏数据不该带停整批。"""
    ok, rejected = [], []
    for raw in pending or []:
        try:
            ok.append(validate(raw))
        except Rejected as e:
            rejected.append({"id": (raw or {}).get("id") if isinstance(raw, dict) else None,
                             "reason": str(e)})
        except Exception as e:
            rejected.append({"id": None, "reason": f"{type(e).__name__}: {e}"})
    return ok, rejected


def selftest():
    ok, fail = 0, []

    def chk(n, c):
        nonlocal ok
        ok += 1 if c else 0
        if not c:
            fail.append(n)

    good = {"id": "it-1", "target": "memory", "op": "upsert", "content": "x",
            "evil": "SHOULD-NOT-SURVIVE"}
    v = validate(good)
    chk("多余字段构造不出来", "evil" not in v)
    chk("必要字段在", v["id"] == "it-1" and v["target"] == "memory")

    # ADR 0071:project 进白名单(功能面对等)
    p = validate({"id": "p-1", "target": "project", "op": "upsert", "slug": "new-proj",
                  "title": "New", "category": "lab", "division": "engineering",
                  "content": "路由面描述", "exposure": "public"})
    chk("project target 获准", p["target"] == "project" and p["slug"] == "new-proj")
    chk("project 带 category/division", p["category"] == "lab" and p["division"] == "engineering")
    # ★ exposure 是单向门 = 数据 scope,公网永远设不了 —— 构造式白名单天然挡住
    chk("exposure 构造不出来(公网不得自己翻 public)", "exposure" not in p)

    # ADR 0071:team 直改 —— scope 区分两个声明源
    t = validate({"id": "t-1", "target": "team", "op": "upsert", "scope": "resource",
                  "slug": "some-skill", "content": "description: x"})
    chk("team scope=resource 获准", t["scope"] == "resource" and t["slug"] == "some-skill")
    for bad_t, why_t in [
        ({"id": "t", "target": "team", "op": "upsert", "scope": "project",
          "content": "x", "slug": "y"}, "team 旧 scope=project 应拒"),
        ({"id": "t", "target": "team", "op": "upsert", "scope": "role",
          "content": "x"}, "team 缺 slug 应拒"),
    ]:
        try:
            validate(bad_t)
            chk(why_t, False)
        except Rejected:
            chk(why_t, True)

    # ADR 0073:goal 是第三张声明表。content = why;horizon/success 可选。
    g = validate({"id": "g-1", "target": "goal", "op": "upsert", "slug": "venture",
                  "title": "创业", "content": "为什么值得占注意力", "horizon": "2026-Q4",
                  "success": ["有 3 个外部真实用户"],
                  "budget": 99, "status": "active"})
    chk("goal target 获准", g["target"] == "goal" and g["slug"] == "venture")
    chk("goal 带 horizon/success", g["horizon"] == "2026-Q4" and g["success"] == ["有 3 个外部真实用户"])
    # ★ budget/status 是 project-learner 被考核的分母 = 控制器,agent 永远设不了
    #   (Goodhart:指标不能被被测者修改)—— 构造式白名单天然挡住
    chk("budget 构造不出来(指标不能被被测者修改)", "budget" not in g)
    chk("status 构造不出来", "status" not in g)
    for bad_g, why_g in [
        ({"id": "g", "target": "goal", "op": "upsert", "content": "x"}, "goal 缺 slug 应拒"),
        ({"id": "g", "target": "goal", "op": "upsert", "slug": "venture"}, "goal 缺 content 应拒"),
        ({"id": "g", "target": "goal", "op": "upsert", "slug": "venture",
          "content": "x", "success": "不是数组"}, "goal 的 success 非数组应拒"),
        ({"id": "g", "target": "goal", "op": "upsert", "content": "x",
          "slug": "../../etc/passwd"}, "goal slug 路径穿越应拒"),
    ]:
        try:
            validate(bad_g)
            chk(why_g, False)
        except Rejected:
            chk(why_g, True)

    for bad, why in [
        ({"id": "a", "target": "kanban", "op": "upsert", "content": "x"}, "target 越界应拒"),
        ({"id": "a", "target": "memory", "op": "delete", "content": "x"}, "op 越界应拒"),
        ({"id": "a", "target": "memory", "op": "upsert"}, "缺 content 应拒"),
        ({"target": "memory", "op": "upsert", "content": "x"}, "缺 id 应拒"),
        # 越界写:slug 是流到 os.path.join + makedirs 的那个值
        ({"id": "a", "target": "memory", "op": "upsert", "content": "x",
          "slug": "../../../../home/claude-user/.claude"}, "slug 路径穿越应拒"),
        ({"id": "a", "target": "memory", "op": "upsert", "content": "x",
          "slug": "a/b"}, "slug 带分隔符应拒"),
        ({"id": "a", "target": "memory", "op": "upsert", "content": "x",
          "slug": ".."}, "slug 为 .. 应拒"),
        ({"id": "a", "target": "memory", "op": "upsert", "content": "x",
          "slug": "~root"}, "slug 带 ~ 应拒"),
        ({"id": "a", "target": "memory", "op": "upsert", "content": "x",
          "slug": "a" * 65}, "slug 超长应拒"),
        ({"id": "a", "target": "memory", "op": "upsert", "content": "x",
          "slug": "one-creator", "scope": "global"}, "memory scope 非 project 应拒"),
    ]:
        try:
            validate(bad)
            fail.append(why)
        except Rejected:
            ok += 1

    chk("正常 slug 放行", validate({"id": "a", "target": "memory", "op": "upsert",
                                    "content": "x", "slug": "one-creator"})["slug"] == "one-creator")

    v2 = validate({"id": "t-1", "target": "team", "op": "upsert", "scope": "role",
                   "slug": "some-role", "content": "description: 建议新增的角色"})
    chk("team 目标可通过校验", v2["target"] == "team" and v2["scope"] == "role")

    passed, rej = partition([good, {"junk": 1}])
    chk("脏数据不带停整批", len(passed) == 1 and len(rej) == 1)

    print(f"ingress selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail
