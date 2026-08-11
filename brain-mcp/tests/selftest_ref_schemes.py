"""brain-mcp · **ref scheme 完备性闸** —— 一个 scheme 要么五处都在,要么哪儿都不在。

## 为什么必须是穷举

`work://` 在 2026-08-06(ADR 0096)进了 `workitem.schema.json` 就算"上线"了,而它的三个
消费口一个都没接:

| 处 | 后果 |
|---|---|
| Context derived view `resources.read` | `read_schemes()` 无 `work` → `parse_ref()` 返回 None |
| `native/context/context_reader.py` handler 表 | `context_read("work://…")` 一律 `not_found` |
| `kernel/boundary/egress.py::WORKITEM_REF_SCHEMES` | **座舱里每个新 WorkItem 的 `context_ref` 恒为 null** |

三处失效**全部是静默的**。而 `egress.py` 自己在 160 行之后为 `cron` 补 `RECORD_REF_SCHEMES`
时写过警告:「少这一项会**静默丢掉**那个 ref……而空 targets 的审计条目没人会去查」——
**同一个坑,同一个文件,隔了 160 行又踩一次**。

说明这不是个人疏忽,是「往白名单加 scheme」这个动作**没有闸**。本文件就是那道闸。

## 判据方向(别写反)

- **context read scheme ⊆ WORKITEM_REF_SCHEMES**,不是相等。
  后者还含 `agent`/`goal`/`kanban`/`principal`/`workitem`/… 那些**不是可读正文承载**的 ref 族,
  它们本来就不该有 reader handler。
- Context derived view 是**源**,其余四处是**消费点**。缺任一消费点即红;多出一个消费点也红
  (那是"实现了但没声明",同样会漂)。
"""
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import _repo  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)


def _read(*parts):
    return open(os.path.join(*parts), encoding="utf-8", errors="replace").read()


def _module_src(name):
    filename = name + ".py"
    for dirpath, dirnames, filenames in os.walk(BRAIN):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        if filename in filenames:
            return _read(dirpath, filename)
    raise FileNotFoundError(filename)


# ── ① 源:Context read templates ─────────────────────────────────────────────
api = _repo.context_api()
declared = set(api.read_schemes())
check("Context derived view 至少声明了 5 个 scheme", len(declared) >= 5, sorted(declared))
check("★ `work` 已登记(storage-convergence M1a)", "work" in declared, sorted(declared))

templates = {t["uriTemplate"] for t in api.templates() if t.get("uriTemplate")}

# ── ② parse_ref 认得每一个 ───────────────────────────────────────────────────
# 每个 scheme 给一个**合法样例**,parse 不出来就是没接。样例故意写在这里而不是从注册表推 ——
# 推出来的样例会和 parser 用同一套假设,那就测不出东西了。
SAMPLES = {
    "repo": "repo://one-creator/docs/design/storage-plane.md",
    "work": "work://one-creator/wi_abc123-slug/context/spec.md",
    "memory": "memory://project/one-creator",
    "runlog": "runlog://one-creator/2026-08-07",
    "artifact": "artifact://wi_abc123/release",
    "desk": "desk://founder/notes/a.md",
}
missing_sample = sorted(declared - set(SAMPLES))
check("每个已声明 scheme 都有样例(加 scheme 要同步加样例)", not missing_sample, missing_sample)
unparsed = [s for s in sorted(declared & set(SAMPLES)) if api.parse_ref(SAMPLES[s]) is None]
check("★ `parse_ref` 认得每一个已声明 scheme", not unparsed, unparsed)

# ── ③ context_reader 的 handler 表 ──────────────────────────────────────────
reader_src = _module_src("context_reader")
block = re.search(r"handlers\s*=\s*\{(.*?)\n\s*\}", reader_src, re.S)
handled = set(re.findall(r'"([a-z][a-z0-9+.-]*)"\s*:', block.group(1))) if block else set()
check("找得到 handler 表", bool(block))
check("★ 每个已声明 scheme 都有 reader handler",
      not (declared - handled), sorted(declared - handled))
check("没有实现了却没声明的 handler(那是反向漂移)",
      not (handled - declared), sorted(handled - declared))

# ── ④ egress 白名单 ─────────────────────────────────────────────────────────
sys.path.insert(0, os.path.join(BRAIN, "kernel", "boundary"))
import egress as W  # noqa: E402

check("★ context read scheme ⊆ WORKITEM_REF_SCHEMES(单向,不是相等)",
      not (declared - set(W.WORKITEM_REF_SCHEMES)),
      sorted(declared - set(W.WORKITEM_REF_SCHEMES)))

# ── ⑤ MCP Resource 装饰器逐字一致 ───────────────────────────────────────────
# 与 `context/api.py` 的 validator 规则 12 同一条纪律,但方向相反:那边查
# "注册表里的模板有没有出现在 api";这里查 "每个 scheme 有没有至少一条资源"。
resources_src = _module_src("context_resources_api")
exposed = set(re.findall(r'@mcp\.resource\("([a-z][a-z0-9+.-]*)://', resources_src))
check("★ 每个已声明 scheme 都有 @mcp.resource",
      not (declared - exposed), sorted(declared - exposed))
for uri in sorted(templates):
    check("uriTemplate 逐字出现在 resources_api:%s" % uri, uri in resources_src)

# ── ⑥ 语法负例:穿越与畸形一律 None(fail-closed 同貌)──────────────────────
# ⚠️ `work://p/notaunit/spec.md` **不在这里** —— 它语法合法(`{path}` 刻意宽,见 _PATTERNS),
#    单元名是**布局**判据,归 `memory_space.parse_work_ref` 那第二道(⑦ 已覆盖)。
#    两道分工:语法这道守注册表白名单与穿越,布局那道守单元名。合并会让 `{path}` 被迫收窄,
#    从而静默拒掉带非 ASCII 文件名的真实文档。
BAD = ["work://one-creator/../etc/passwd", "work://one-creator",
       "work://ONE/wi_a-b", "repo://one-creator", "nosuch://a/b"]
leaked = [b for b in BAD if api.parse_ref(b) is not None]
check("★ 负例一律 None(穿越 / 非法单元 / 未注册 scheme 同貌)", not leaked, leaked)

# ── ⑦ memory_space 的第二道(布局)与 parse_ref 的第一道(语法)不重不漏 ────
sys.path.insert(0, os.path.join(BRAIN, "domains", "memory"))
import memory_space as MS  # noqa: E402

# Isolated-test pin: production composition resolves this through Storage.
_MEMORY_ROOT = tempfile.mkdtemp(prefix="oc-ref-schemes-")
os.environ["OC_MEMORY_ROOT"] = _MEMORY_ROOT

check("memory_space 认单元 ref", MS.parse_work_ref("work://one-creator/wi_a-b") ==
      ("one-creator", "wi_a-b", ""))
check("memory_space 认单元内文件",
      MS.parse_work_ref("work://one-creator/wi_a-b/context/spec.md") ==
      ("one-creator", "wi_a-b", "context/spec.md"))
check("memory_space 挡穿越", MS.parse_work_ref("work://one-creator/wi_a-b/../x") is None)
check("memory_space 挡非单元", MS.parse_work_ref("work://one-creator/notaunit") is None)
check("memory_space.resolve 落在根内",
      (MS.resolve("work://one-creator/wi_a-b") or "").startswith(os.path.abspath(MS.root())))

print(f"\nref scheme selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
