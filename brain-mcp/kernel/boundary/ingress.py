"""brain-mcp - gate/ingress: intent allowlisting and validation.

Whatever the public-facing side writes into the bus's cockpit branch is
a proposal, never ground truth. This private side must pass everything
through the allowlist before applying anything. Inbound data crossing a
trust boundary is inherently untrusted — the same DMZ-sanitization
discipline OC already validated elsewhere, applied here at a new
boundary.

The allowlist is an allow-set, not a deny-set: any target or operation
not explicitly listed is rejected.

An earlier decision established functional-surface parity: the public
side's functional scope is aligned with the private side, and only data
scope is tiered by an exposure label. So the target set is no longer
limited to a narrow pair of domains — that earlier restriction was a
functionality limitation, not a security boundary, and has since been
superseded. The actual security boundaries — slug-pattern path-traversal
protection, a constructive allowlist, zero unsolicited private-side
inbound, and only ever going through existing write paths — remain
completely intact.

"""
import re

# functional-surface parity: if the private side can create a project,
# the public side can too.
# goal is a third declaration table alongside team and project, the same
# discipline applied consistently.
# goal later split into two altitudes — area, which never ends, and
# goal, which has an endpoint — hence one more target.
# this closed set must stay in sync with the public-facing frontend's own
# target set. Changing only this side means the public side fails first
# and loudly (a user sees an error, annoying but safe); changing only the
# public side means the panel accepts it and this side silently rejects
# it — the user sees "submitted successfully" but nothing happened,
# silent failure, the more dangerous direction
TARGETS = ("memory", "team", "project", "goal", "area")
OPS = ("upsert",)

MAX_CONTENT = 20000
REQUIRED = ("id", "target", "op")

# a slug must fall inside an existing normalization function's own
# value range: alphanumeric at both ends, only [a-z0-9._-] in the
# middle, at most 64 characters.
#
# this isn't fastidiousness, it blocks a real storage path-traversal
# escape: a slug flows all the way down into a memory write call scoped
# to a project's own storage container. Without narrowing it at the
# entry point, a path like "../../../..." would attempt to escape the
# project's own space and append attacker-controlled content that gets
# injected into a later prompt — an out-of-bounds write combined with a
# cross-domain prompt injection.
#
# the trigger surface is simply the bus's cockpit branch being
# poisoned, which only requires the public-facing machine being
# compromised — exactly the threat model this module exists to guard
# against. So this is the first check; before landing, the apply step
# checks the slug against the registry as a second, independent check
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")


class Rejected(Exception):
    """Raised when validation fails. A rejection must leave a trace — a
field outside the allowlist is both rejected and recorded."""


def _s(v, n):
    return None if v is None else str(v)[:n]


def validate(it):
    """Validates a single intent, returning a freshly reconstructed clean
    copy.

    This is construction, not filtering: only the fields explicitly
    picked out below survive. An extra field, whether malicious or a
    typo, never makes it through.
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

    # project: the public side creates or edits a project declaration.
    # slug is required; content is the description, the only routing
    # surface, also required.
    # exposure is deliberately never accepted — the constructive
    # allowlist blocks it naturally, since whatever isn't picked doesn't
    # exist. exposure is the controller for data scope and a one-way
    # gate (once exposed, it can't be pulled back); functional-surface
    # parity aligns functional scope only, and data scope remains
    # exclusively the private side's call. A project created from the
    # public side always lands private; flipping it to public requires
    # the founder to change it privately — a misconfiguration fails
    # toward being conservative, never toward leaking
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
        # members went from load-bearing nothing to the sole declaration
        # source for visibility, the central memory space judges reads
        # and writes by it. Before this, it had a schema and a real
        # consumer (an existing visibility check) but no write path at
        # all — the upsert function didn't even accept it as a
        # parameter, so every project had it declared and none had it
        # ever written. A field declared but unwritable is a dead field
        m = it.get("members")
        if m is not None:
            if not isinstance(m, (list, tuple)):
                raise Rejected("project 的 members 必须是数组(谁能看这个项目)")
            for x in m:
                if not SLUG_RE.match(str(x)):
                    raise Rejected(f"project 的 members 含非法用户 id:{str(x)[:40]!r}")

    # team: the public side edits a team declaration directly, superseding
    # an earlier decision that only accepted suggestions. scope
    # distinguishes two declaration sources: resource maps to the
    # capability catalog, role maps to the roster. content is that
    # entry's own YAML mapping body, excluding name, since name comes
    # from the slug
    if target == "team":
        if scope not in ("resource", "role"):
            raise Rejected(f"team 意图的 scope 须是 ['resource','role'],得到:{scope!r}")
        if not slug:
            raise Rejected("team 意图缺 slug(= 条目 name)")

    # goal: the public side creates or edits a goal declaration. slug is
    # required; content is why. budget is no longer a goal field, since
    # it moved onto area; status is still never accepted. A goal's area
    # membership can be passed (required on creation, judged by the
    # applier); its value range is checked against the areas file on the
    # applier side
    if target == "goal":
        if not slug:
            raise Rejected("goal 意图缺 slug(目标标识 = project 侧 goals[] 的引用值)")
        if not content:
            raise Rejected("goal 意图缺 content(= why,为什么这个目标值得追,不允许空)")
        a = it.get("area")
        if a is not None and not SLUG_RE.match(str(a)):
            raise Rejected(f"goal 的 area 非法:{str(a)[:40]!r}")

    # area: the public side creates or edits an area declaration. slug is
    # required; content is why, a permanent rationale.
    # budget and status are deliberately never accepted — the
    # constructive allowlist blocks them naturally. The reasoning
    # mirrors the goal case above, just applied to area instead: budget
    # is the denominator a project-learner is scored against.
    # Misallocation is measured as the gap between actual share and
    # budget — if an agent could edit budget, it could make that gap
    # disappear just by adjusting the allocation, a textbook Goodhart's
    # Law failure. A metric must never be editable by whatever it's
    # measuring. status is the same story: turning a high-misallocation
    # area to archived would make the alert disappear too. Both can only
    # ever be hand-edited by the founder on the private side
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
        "category": _s(it.get("category"), 40),      # used by project;
        # value range checked against labels.yaml on the apply side
        "division": _s(it.get("division"), 40),      # used by project;
        # value range comes from team/core/labels.yaml
        "area": _s(it.get("area"), 40),              # shared by project
        # and goal: the area it belongs to, a single value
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
        # which goals this serves, a many-to-many relationship. Required
        # for a newly created project — checked against the active
        # closed set on the apply side, since that closed set lives in
        # a separate declaration file and this module deliberately never
        # reads another declaration source; its responsibility is shape
        # validation only
        out["goals"] = [_s(x, 32) for x in it["goals"]][:10]
    if target == "project" and it.get("members") is not None:
        # the visibility member list. An empty array and an absent field
        # are not the same thing: absent means unpartitioned (visible to
        # everyone — a declaration-time gap is never a rejection); an
        # empty array means explicitly partitioned to zero people,
        # visible to no one. Both are legal, written through unchanged
        # on the apply side; this module never decides between them on
        # anyone's behalf
        out["members"] = [_s(x, 32) for x in it["members"]][:64]
    return out


def partition(pending):
    """Splits a batch of intents into accepted and rejected (id, reason)
pairs. Never raises — one malformed entry shouldn't be able to halt the
whole batch."""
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

    # project entered the allowlist per functional-surface parity
    p = validate({"id": "p-1", "target": "project", "op": "upsert", "slug": "new-proj",
                  "title": "New", "category": "lab", "division": "engineering",
                  "content": "路由面描述", "exposure": "public"})
    chk("project target 获准", p["target"] == "project" and p["slug"] == "new-proj")
    chk("project 带 category/division", p["category"] == "lab" and p["division"] == "engineering")
    # exposure is a one-way gate — data scope — and the public side can
    # never set it, blocked naturally by the constructive allowlist
    chk("exposure 构造不出来(公网不得自己翻 public)", "exposure" not in p)

    # team is edited directly now; scope distinguishes two declaration sources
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

    # goal is a third declaration table. content is why; horizon and
    # success are optional
    g = validate({"id": "g-1", "target": "goal", "op": "upsert", "slug": "venture",
                  "title": "创业", "content": "为什么值得占注意力", "horizon": "2026-Q4",
                  "success": ["有 3 个外部真实用户"],
                  "budget": 99, "status": "active"})
    chk("goal target 获准", g["target"] == "goal" and g["slug"] == "venture")
    chk("goal 带 horizon/success", g["horizon"] == "2026-Q4" and g["success"] == ["有 3 个外部真实用户"])
    # budget/status are the denominator a project-learner is scored
    # against — controllers an agent can never set, per Goodhart's Law
    # (a metric must never be editable by whatever it's measuring),
    # blocked naturally by the constructive allowlist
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
        # an out-of-bounds write: slug is the exact value that flows
        # into a path join and a directory creation call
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
