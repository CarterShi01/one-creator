"""brain-mcp · 中心 Memory 空间的红绿例(storage-convergence M1)。

守的是 `docs/design/memory-plane.md` 的四条承重不变量:

1. **owner 由调用者身份决定,不由入参自称**(`tenancy.md` §7 那条教训的直接应用)
2. **可见性走 `project.members`,声明期的留白不是拒绝**
3. **fail-closed 同貌** —— 看不见 / 不存在 / 语法不合,三者一个回答
4. **穿越两道都挡** —— 语法一道(`context/api.py`)+ 布局一道(`memory_space`)

★ 全部用**行为断言**,不读注释:owner 那条尤其 —— 只有真的传一个假 owner 进去,
  才看得出来它有没有被盖掉。
"""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import bm_engine  # noqa: E402
import memory_center as MC  # noqa: E402
import memory_space as SPACE  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


ROOT = tempfile.mkdtemp(prefix="oc-memory-")
os.environ["OC_MEMORY_ROOT"] = ROOT
os.environ["OC_MEMORY_ENGINE"] = "fs"        # 引擎无关的一层,固定用兜底后端
bm_engine.reset()

# 假的成员表:`open` 项目不声明 members(应可见),`walled` 只给 alice。
MEMBERS = {"walled": ["alice"]}
MC._members_of = lambda slug: MEMBERS.get(slug, [])

UNIT = "wi_abc123-demo"
REF_DIR = "work://open/%s" % UNIT
REF_DOC = "work://open/%s/context/spec.md" % UNIT

try:
    # ── ① 可见性 ─────────────────────────────────────────────────────────────
    check("未声明 members → 可见(声明期的留白不是拒绝)", MC.can_see("open", "bob"))
    check("声明了 members → 在里面才可见", MC.can_see("walled", "alice"))
    check("声明了 members → 不在里面不可见", not MC.can_see("walled", "bob"))
    check("匿名一律不可见", not MC.can_see("open", "") and not MC.can_see("walled", ""))

    # ── ② 建单元 + 写 ────────────────────────────────────────────────────────
    MC.create_unit("open", UNIT, "alice")
    check("单元目录建出来了", os.path.isdir(SPACE.unit_dir("open", UNIT)))
    check("骨架三格都在", all(os.path.isdir(os.path.join(SPACE.unit_dir("open", UNIT), d))
                              for d in (SPACE.UNIT_DIR, SPACE.REPORTS_DIR, SPACE.OUTPUTS_DIR)))

    written = MC.write(REF_DOC, "alice", body="# Spec\n\n要做什么。",
                       front={"doc": "spec", "tier": 1,
                              "owner": "MALLORY-SHOULD-BE-OVERWRITTEN"})
    check("★ owner 被调用者身份盖掉,入参自称无效", written["owner"] == "alice", written)

    path = SPACE.resolve(REF_DOC)
    front = SPACE.read_frontmatter(path)
    check("★ 落盘的 frontmatter owner 也是调用者", front.get("owner") == "alice", front)
    check("frontmatter 四键齐", set(SPACE.FRONTMATTER_KEYS) <= set(front), front)
    check("tier 默认 1", front.get("tier") == 1)
    check("workitem_ref 自动锚回", str(front.get("workitem_ref", "")).startswith("workitem://open/"))

    # ── ③ 读 ─────────────────────────────────────────────────────────────────
    got = MC.read(REF_DOC, "alice")
    check("读得回正文", got["kind"] == "document" and "要做什么" in got["content"])
    listing = MC.read(REF_DIR, "alice")
    check("目录 ref 返回清单不是正文",
          listing["kind"] == "listing" and "context/spec.md" in listing["entries"], listing)

    # ── ④ fail-closed 同貌 ───────────────────────────────────────────────────
    def denied(fn, *a, **kw):
        try:
            fn(*a, **kw)
        except MC.MemoryNotFound as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001
            return "WRONG-TYPE:%s" % type(exc).__name__
        return "NO-RAISE"

    walled_ref = "work://walled/%s/context/spec.md" % UNIT
    missing_ref = "work://open/%s/context/nope.md" % UNIT
    bad_ref = "work://open/notaunit/spec.md"
    answers = {denied(MC.read, walled_ref, "bob"),
               denied(MC.read, missing_ref, "alice"),
               denied(MC.read, bad_ref, "alice")}
    check("★ 看不见 / 不存在 / 语法不合 —— 三者同一个回答", answers == {"not_found"}, answers)

    # ── ⑤ 穿越 ───────────────────────────────────────────────────────────────
    check("穿越挡住(读)", denied(MC.read, "work://open/%s/../../etc" % UNIT, "alice") == "not_found")
    check("穿越挡住(写)",
          denied(MC.write, "work://open/%s/../evil.md" % UNIT, "alice", body="x") == "not_found")

    # ── ⑥ 契约拒绝与 not_found **不同貌**(这条是对的,不是漏) ────────────────
    def rejected(fn, *a, **kw):
        try:
            fn(*a, **kw)
        except MC.MemoryRejected as exc:
            return "rejected"
        except Exception as exc:  # noqa: BLE001
            return "WRONG:%s" % type(exc).__name__
        return "NO-RAISE"

    check("写非 md/yaml 被拒", rejected(MC.write, "work://open/%s/x.bin" % UNIT,
                                        "alice", body="x") == "rejected")
    check("body 非字符串被拒", rejected(MC.write, REF_DOC, "alice", body=123) == "rejected")
    check("坏 tier 被拒", rejected(MC.write, REF_DOC, "alice", body="x",
                                   front={"doc": "spec", "tier": 9}) == "rejected")
    check("匿名写 → not_found(不是 rejected:不泄漏这个 ref 存在)",
          denied(MC.write, REF_DOC, "", body="x") == "not_found")

    # ── ⑦ 搜:结果逐条过可见性 ───────────────────────────────────────────────
    MC.create_unit("walled", UNIT, "alice")
    MC.write("work://walled/%s/context/spec.md" % UNIT, "alice",
             body="# 机密\n\n只有 alice 能看的内容 SECRET-TOKEN。",
             front={"doc": "spec", "tier": 1})
    alice_hits = MC.search("SECRET-TOKEN", "alice")["hits"]
    bob_hits = MC.search("SECRET-TOKEN", "bob")["hits"]
    check("★ alice 搜得到自己项目的", any("walled" == h["project"] for h in alice_hits), alice_hits)
    check("★ bob 搜不到看不见的项目(引擎不认识 owner,闸在业务层)",
          not any("walled" == h["project"] for h in bob_hits), bob_hits)

    # ── ⑧ list_units ────────────────────────────────────────────────────────
    check("列单元", MC.list_units("open", "alice")["units"] == [SPACE.unit_ref("open", UNIT)])
    check("列不可见项目的单元 → not_found",
          denied(MC.list_units, "walled", "bob") == "not_found")

    # ── ⑨ 手侧 cache 下发 ───────────────────────────────────────────────────
    cache_root = os.path.join(ROOT, "handcache")
    out = MC.export_cache("open", "alice", base=cache_root)
    cached = os.path.join(MC.cache_dir("open", base=cache_root), UNIT, "context", "spec.md")
    check("cache 下发到 <cache>/<project>/<unit>/", os.path.isfile(cached), out)
    check("cache 目录里有说明牌(防止有人当成工作目录)",
          os.path.isfile(os.path.join(MC.cache_dir("open", base=cache_root), "README-CACHE.md")))
    check("★ 看不见的项目下发 → not_found(手上物理不存在别人的东西)",
          denied(MC.export_cache, "walled", "bob", base=cache_root) == "not_found")

    # ── ⑩ 引擎 port ─────────────────────────────────────────────────────────
    check("兜底后端永远可用", bm_engine.engine().health()["ok"])
    check("兜底后端名字诚实", bm_engine.engine().name == "fs")

finally:
    shutil.rmtree(ROOT, ignore_errors=True)

print(f"\nmemory center selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
