#!/usr/bin/env python3
"""A runnable minimal example: one citizen from declaration to surface, in 40 lines
of declaration.

    python3 domain/ops/selftest_example_note.py

A selftest rather than a code block in a design doc, because an example in a doc
rots — change a base signature and the example never goes red. As a selftest it is
both the example and the proof that it has not expired.
`docs/design/citizen-object-model.md` references this file instead of copying it.

One `Note` citizen plus four operations. None of the following is hand-written:

    · the tool-surface JSON Schema an agent sees ← reflected from fields and types
    · optimistic concurrency                     ← `precondition=cas(...)`
    · idempotent append                          ← `@append(identity=...)`
    · field constraints                          ← `field(minlen=1)`
    · three classes of declaration error caught at class creation ← Manager gates

Plus two seals: `Note.create` cannot be called directly (it must go through an
operation declaring `mode="create"`), and manager methods cannot be called
directly (a write must happen inside the operation context `invoke()` sets up).

stdlib only; the reflection section is optional, since the reflector lives in
brain-mcp and the declaration layer does not depend on it.
"""
import contextlib
import copy
import os
import sys

# domain/ops/<this file> → domain/ops → domain → repo root; each hop spelled out.
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import (Citizen, DomainDefinition, Manager, append, cas, field,
                    read, write)                                      # noqa: E402
from domain.store import InjectedStore                                 # noqa: E402

OK = []


def chk(label, cond, got=None):
    OK.append(bool(cond))
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))


# ══ The whole declaration: one citizen and four operations ════════════════
class Note(Citizen, store=InjectedStore("demo:notes"), key="slug"):
    """One note."""

    slug:     str
    title:    str = field(minlen=1)
    status:   str = field(choices=("open", "done"), default="open")
    tags:     list = field(factory=list)
    comments: list = field(factory=list)                  # add-only
    revision: int = field(server_managed=True, default=1)


class NoteManager(
        Manager, owns=[Note],
        definition=DomainDefinition.declare(
            "note", title="Notes", summary="便签域(示例)",
            truth_kind="test", operator_id="note-keeper")):
    """The note domain: all the "business code" in this file."""

    @read(address="note://{slug}", name="note", title="One note")
    def note(self, slug: str):
        """Read one note."""
        return Note.get(slug).to_dict()

    @write(target=Note, fields=("title", "tags"), mode="create")
    def note_create(self, slug, title=None, tags=None):
        """Create a note."""
        return Note.create(slug, {"title": title, "tags": tags}, server={"revision": 1})

    @write(target=Note, fields=("title", "tags"),
           precondition=cas("revision", "expected_revision"))
    def note_update(self, slug, title=None, tags=None, expected_revision=None):
        """Change title and tags, under optimistic concurrency."""
        return Note.upsert(slug, {"title": title, "tags": tags}, expected_revision,
                           server={"revision": expected_revision + 1})

    @append(target=Note, into="comments", identity=("author", "text"), entries="entries",
            precondition=cas("revision", "expected_revision"))
    def note_comment(self, slug, entries=None, expected_revision=None):
        """Append a comment: add-only, and re-appending the same one is a no-op."""
        return Note.append(slug, entries, expected_revision,
                           bump={"revision": expected_revision + 1})
# ══ End of declaration ════════════════════════════════════════════════════


class _Mem:
    """In-memory store: the minimal implementation of the `InjectedStore` contract.

    The real one is backed by `oc.db`. The contract has five operations, so
    swapping the substrate changes no declaration.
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
from domain import Citizen, DomainDefinition, Manager, cas, field, write
from domain.store import InjectedStore
class N(Citizen, store=InjectedStore("d"), key="slug"):
    slug: str
    title: str = field(minlen=1)
    revision: int = field(server_managed=True, default=1)
_D = DomainDefinition.declare("d", title="T", summary="s",
                              truth_kind="test", operator_id="p")
""" % REPO

_BAD_DECLARATIONS = [
    ("把服务端字段开成可写", """
class M(Manager, owns=[N], definition=_D):
    @write(target=N, fields=("revision",))
    def bad(self, slug, revision=None): return None
""", "write-locked"),
    ("签名与声明对不上", """
class M(Manager, owns=[N], definition=_D):
    @write(target=N, fields=("title",))
    def bad(self, slug, title=None, sneaky=None): return None
""", "签名与 OperationSpec 不一致"),
    ("CAS 指向不存在的字段", """
class M(Manager, owns=[N], definition=_D):
    @write(target=N, fields=("title",), precondition=cas("nope", "expected_nope"))
    def bad(self, slug, title=None, expected_nope=None): return None
""", "CAS 字段不存在"),
]


def _reflected_schema():
    """The tool-surface schema for `note_update`. Returns None when the reflector is
    unavailable, which is not a failure.

    The reflector lives in brain-mcp, which is the boundary, not the declaration
    layer; running one example must not drag the boundary in.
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
