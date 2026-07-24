"""dumper · intents — 意图白名单与校验(ADR 0063 裁决 D/E)。

公网写进 bus `cockpit` 分支的是**提案**,不是真相。私域这一侧必须先过白名单再应用。
跨信任域的入站数据天然不可信——这是 OC 已验证的 DMZ 消毒肌肉(idea-factory → DMZ → workflow)
在新边界上的同一条线。

**白名单是允许集,不是拒绝集**:没被显式列出的 target/op 一律拒绝。
"""

# 裁决 E:双向范围只限这两样
TARGETS = ("memory", "team")
OPS = ("upsert",)

MAX_CONTENT = 20000
REQUIRED = ("id", "target", "op")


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

    return {
        "id": _s(it["id"], 120),
        "target": target,
        "op": op,
        "title": _s(it.get("title"), 200),
        "scope": _s(it.get("scope"), 40) or "project",
        "slug": _s(it.get("slug"), 120),
        "content": _s(content, MAX_CONTENT),
        "submitted_at": _s(it.get("submitted_at"), 40),
    }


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

    for bad, why in [
        ({"id": "a", "target": "kanban", "op": "upsert", "content": "x"}, "target 越界应拒"),
        ({"id": "a", "target": "memory", "op": "delete", "content": "x"}, "op 越界应拒"),
        ({"id": "a", "target": "memory", "op": "upsert"}, "缺 content 应拒"),
        ({"target": "memory", "op": "upsert", "content": "x"}, "缺 id 应拒"),
    ]:
        try:
            validate(bad)
            fail.append(why)
        except Rejected:
            ok += 1

    passed, rej = partition([good, {"junk": 1}])
    chk("脏数据不带停整批", len(passed) == 1 and len(rej) == 1)

    print(f"intents selftest: {ok} 过 · {len(fail)} 败")
    for f in fail:
        print(f"  ✗ {f}")
    return not fail
