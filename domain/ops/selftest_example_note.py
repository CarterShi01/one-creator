#!/usr/bin/env python3
"""**跑得起来的最小例子**:一个公民从声明到面,全部声明 40 行(ADR 0103)。

    python3 domain/ops/selftest_example_note.py

## 为什么是选测,而不是设计文档里的一段代码块

文档里的示例会烂 —— 基座改了签名,示例不会红。写成选测,它同时是**例子**
和**它自己没过期的证据**:基座哪天动了 `@append` 的语义,这里当场红。
(同 `workitem-ops/selftest_citizen_path.py` 的纪律:结论要么可执行,要么会过期。)

设计文档 `docs/design/citizen-object-model.md` 引用本文件,不复制它的代码。

## 它演示什么

一个 `Note` 公民 + 四个操作。**下面这些一行都没手写**:

    · agent 看到的工具面 JSON Schema     ← 从字段声明与类型标注反射
    · 乐观并发(拿旧 revision 改就冲突)   ← `precondition=cas(...)`
    · 幂等追加(同一条再追加是 no-op)     ← `@append(identity=...)`
    · 字段约束(空标题被拒)               ← `field(minlen=1)`
    · 三类**声明错误在类创建期就炸**      ← Manager 的结构闸

外加两道封装:`Note.create` 不能直调(必须经声明了 `mode="create"` 的操作);
manager 的方法也不能直调(写必须在 `invoke()` 建立的操作上下文里发生)。

依赖面:stdlib(反射那一段是**可选**的 —— 反射器住在 brain-mcp,声明层不依赖它)。
"""
import contextlib
import copy
import os
import sys

# domain/ops/<本文件> → domain/ops → domain → 仓根。数层数容易错,所以写明每一跳。
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import Citizen, Manager, append, cas, field, read, write   # noqa: E402
from domain.store import InjectedStore                                 # noqa: E402

OK = []


def chk(label, cond, got=None):
    OK.append(bool(cond))
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))


# ══ 全部声明:一个公民 + 四个操作 ═════════════════════════════════════════
class Note(Citizen, store=InjectedStore("demo:notes"), key="slug"):
    """一条便签。"""

    slug:     str
    title:    str = field(minlen=1)
    status:   str = field(choices=("open", "done"), default="open")
    tags:     list = field(factory=list)
    comments: list = field(factory=list)                  # 只增不改
    revision: int = field(server_managed=True, default=1)


class NoteManager(Manager, owns=[Note], profile="note-keeper", domain="note",
                  manifest={"title": "Notes", "summary": "便签域(示例)",
                            "truth_kind": "declaration-yaml"}):
    """便签域 —— 本文件的全部"业务代码"。"""

    @read(address="note://{slug}", name="note", title="One note")
    def note(self, slug: str):
        """读一条便签。"""
        return Note.get(slug).to_dict()

    @write(target=Note, fields=("title", "tags"), mode="create")
    def note_create(self, slug, title=None, tags=None):
        """建一条便签。"""
        return Note.create(slug, {"title": title, "tags": tags}, server={"revision": 1})

    @write(target=Note, fields=("title", "tags"),
           precondition=cas("revision", "expected_revision"))
    def note_update(self, slug, title=None, tags=None, expected_revision=None):
        """改标题与标签(乐观并发)。"""
        return Note.upsert(slug, {"title": title, "tags": tags}, expected_revision,
                           server={"revision": expected_revision + 1})

    @append(target=Note, into="comments", identity=("author", "text"), entries="entries",
            precondition=cas("revision", "expected_revision"))
    def note_comment(self, slug, entries=None, expected_revision=None):
        """追加评论 —— 只增不改,同一条重复追加是 no-op。"""
        return Note.append(slug, entries, expected_revision,
                           bump={"revision": expected_revision + 1})
# ══ 声明到此为止 ═════════════════════════════════════════════════════════


class _Mem:
    """内存存储:`InjectedStore` 契约的最小实现。

    真实现见 `brain-mcp/domains/work/workitem_citizen_store.py`(接 `oc.db`)——
    契约只有五个口,所以换底料不动任何声明。
    """

    label = "demo"
    path = "<mem>"

    def __init__(self):
        self.data = {}

    def rows(self):
        return [dict(v, slug=k) for k, v in self.data.items()]

    def get_row(self, key):
        return dict(self.data[key], slug=key) if key in self.data else None

    def snapshot(self, key):
        return copy.deepcopy(self.data.get(key))

    def put_row(self, key, entry, expected=None):
        self.data[key] = {k: v for k, v in entry.items() if k != "slug"}

    def lock(self, key):
        return contextlib.nullcontext()


_DECL_HEAD = """
import sys; sys.path.insert(0, %r)
from domain import Citizen, Manager, cas, field, write
from domain.store import InjectedStore
class N(Citizen, store=InjectedStore("d"), key="slug"):
    slug: str
    title: str = field(minlen=1)
    revision: int = field(server_managed=True, default=1)
_M = {"title": "T", "summary": "s", "truth_kind": "declaration-yaml"}
""" % REPO

_BAD_DECLARATIONS = [
    ("把服务端字段开成可写", """
class M(Manager, owns=[N], profile="p", domain="d", manifest=_M):
    @write(target=N, fields=("revision",))
    def bad(self, slug, revision=None): return None
""", "write-locked"),
    ("签名与声明对不上", """
class M(Manager, owns=[N], profile="p", domain="d", manifest=_M):
    @write(target=N, fields=("title",))
    def bad(self, slug, title=None, sneaky=None): return None
""", "签名与 OperationSpec 不一致"),
    ("CAS 指向不存在的字段", """
class M(Manager, owns=[N], profile="p", domain="d", manifest=_M):
    @write(target=N, fields=("title",), precondition=cas("nope", "expected_nope"))
    def bad(self, slug, title=None, expected_nope=None): return None
""", "CAS 字段不存在"),
]


def _reflected_schema():
    """`note_update` 的工具面 schema。反射器不可用时回 None —— 那不算失败。

    ⚠️ 反射器住在 **brain-mcp**(它是边界,不是声明层)。声明层的依赖面只有
    stdlib + PyYAML,不该为了跑一个例子把边界拽进来。
    """
    try:
        sys.path.insert(0, os.path.join(REPO, "brain-mcp"))
        import _paths                                          # noqa: F401,PLC0415
        import citizen_reflect as reflect                      # noqa: PLC0415
        spec = next(s for s in reflect.tool_specs(NoteManager) if s["name"] == "note_update")
        return spec["inputSchema"]
    except Exception:                                          # noqa: BLE001
        return None


def main():
    Note.__store__.bind(_Mem())
    manager = NoteManager()

    print("── ① agent 看到的面:从声明反射,没手写 ──────────────────────")
    schema = _reflected_schema()
    if schema is None:
        print("  (跳过:反射器不可用 —— 声明层不依赖它,这不算失败)")
    else:
        props = schema["properties"]
        chk("`field(minlen=1)` → schema 的 minLength",
            props["title"].get("minLength") == 1, props["title"])
        chk("`cas(...)` 自动补出 expected_revision 参数",
            "expected_revision" in props, sorted(props))
        chk("主键带上了 key 的 pattern", "pattern" in props["slug"], props["slug"])
        chk("服务端字段**不在**工具面上(agent 设不了 revision)",
            "revision" not in props, sorted(props))

    print("── ② 写协议:没写一行 CAS 代码 ───────────────────────────────")
    manager.invoke("note_create", "todo", title="买菜", tags=["家"])
    manager.invoke("note_update", "todo", title="买菜和牛奶", expected_revision=1)
    chk("改成功,revision 前进一格", Note.get("todo").revision == 2)
    try:
        manager.invoke("note_update", "todo", title="拿旧版本改", expected_revision=1)
        chk("拿旧 revision 再改要冲突", False, "居然成功了")
    except Exception as error:                                 # noqa: BLE001
        chk("拿旧 revision 再改 → ConflictError",
            type(error).__name__ == "ConflictError", type(error).__name__)

    print("── ③ @append 的幂等:没写一行去重代码 ────────────────────────")
    entry = [{"author": "carter", "text": "记得带袋子"}]
    first = manager.invoke("note_comment", "todo", entries=entry,
                           expected_revision=Note.get("todo").revision)
    before = Note.get("todo").revision
    again = manager.invoke("note_comment", "todo", entries=entry, expected_revision=before)
    chk("第一次追加落了一条",
        first["appended"] == 1 and len(Note.get("todo").comments) == 1)
    chk("同一条再追加 = no-op(不重复、revision 不动)",
        again["appended"] == 0 and again["skipped"] == 1
        and Note.get("todo").revision == before, again)

    print("── ④ 约束也从声明来 ─────────────────────────────────────────")
    try:
        manager.invoke("note_create", "empty", title="")
        chk("空标题要被拒(minlen=1)", False, "居然放行了")
    except Exception as error:                                 # noqa: BLE001
        chk("空标题被拒", "至少 1 字" in str(error), str(error)[:60])

    print("── ⑤ 封装:绕过声明的两条路都走不通 ──────────────────────────")
    try:
        Note.create("sneak", {"title": "绕过 manager"}, server={"revision": 1})
        chk("直调 `Note.create` 应被拒", False, "居然成功了")
    except Exception as error:                                 # noqa: BLE001
        chk("直调 `Note.create` 被拒(必须经 mode=create 的操作)",
            "mode=create" in str(error), str(error)[:60])
    try:
        manager.note_update("todo", title="直调方法", expected_revision=2)
        chk("直调 manager 方法应被拒", False, "居然成功了")
    except Exception:                                          # noqa: BLE001
        chk("直调 manager 方法被拒(写必须在 invoke 的操作上下文里)", True)

    print("── ⑥ 声明写错:**类创建期**就炸,不是运行期 ───────────────────")
    for label, body, needle in _BAD_DECLARATIONS:
        try:
            exec(_DECL_HEAD + body, {})                        # noqa: S102
            chk(label, False, "居然载入成功了")
        except Exception as error:                             # noqa: BLE001
            chk("%s → %s" % (label, str(error)[:50]), needle in str(error), str(error)[:90])

    print("\nexample-note selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
