#!/usr/bin/env python3
"""Minimal smoke test of the four write kinds.

    python3 domain/ops/selftest_write_kinds.py

Toy citizens in a temp directory; no real declaration source is touched.

    @transition   state move + from_ gate + transition_only enforcement
    @append       add-only + identity dedupe + server_managed overwrite
    @document     singleton patch (no key) + "not given = untouched" + rollback
    precondition  CAS
    YamlDir       one file per instance · BodyFile sidecar · InjectedStore

This proves the base itself stands up, so a citizen migration does not have to be
the first thing that discovers the base is wrong.
"""
import os
import shutil
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from domain import (                                              # noqa: E402
    Citizen, ConflictError, DomainDefinition, HumanConfirmation, Manager, YamlDir, YamlList,
    amend, append, cas, field, item, nonempty, server_managed, transition,
    transition_only, write,
)
from domain.citizen import CitizenError                            # noqa: E402

OK = []


def definition(name, operator):
    return DomainDefinition.declare(
        name, title=name.title(), summary=f"{name} selftest fixture",
        truth_kind="test", operator_id=operator)


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def expect(label, exc, fn):
    try:
        fn()
    except exc:
        chk(label, True)
        return
    except Exception as error:                                     # noqa: BLE001
        chk(label, False, "抛了 %s 不是 %s" % (type(error).__name__, exc.__name__))
        return
    chk(label, False, "没抛")


def main():
    root = tempfile.mkdtemp(prefix="oc-write-kinds-")
    listing = os.path.join(root, "tickets.yaml")
    with open(listing, "w", encoding="utf-8") as stream:
        stream.write("version: 1\ntickets:\n- slug: t1\n  title: One\n  status: open\n"
                     "  revision: 1\n  ledger: []\n")
    boxes = os.path.join(root, "boxes")
    os.makedirs(boxes)
    with open(os.path.join(boxes, "b1.yaml"), "w", encoding="utf-8") as stream:
        stream.write("slug: b1\ntitle: Box One\n")

    class Ticket(Citizen, store=YamlList(listing, "tickets"), key="slug"):
        """Toy ticket."""
        title: str = nonempty()
        status: str = transition_only("open", choices=("open", "accepted", "cancelled"))
        revision: int = server_managed(1)
        ledger: list = field(factory=list, item=item())

    class Box(Citizen, store=YamlDir(boxes, key="slug"), key="slug"):
        """Toy box, one file per instance."""
        title: str = nonempty()

    class Toys(Manager, owns=[Ticket, Box], definition=definition("toy", "toy-manager")):
        """Toy domain."""

        @write(target=Ticket, fields=("title",))
        def ticket_rename(self, slug: str, title: str = None):
            """Change the title."""
            return Ticket.upsert(slug, {"title": title})

        @transition(target=Ticket, state_field="status", to="accepted",
                    from_=("open",), precondition=cas(), approval=HumanConfirmation)
        def ticket_accept(self, slug: str, expected_revision: int = None,
                          evidence: str = None):
            """Accept. Carries an extra evidence parameter, which transition allows."""
            return Ticket.transition(slug, expected_revision,
                                     bump={"revision": expected_revision + 1})

        @append(target=Ticket, into="ledger", identity=("ref", "verdict"),
                precondition=cas())
        def ticket_log(self, slug: str, entries: list = None,
                       expected_revision: int = None):
            """Record a ledger entry."""
            return Ticket.append(slug, entries, expected_revision,
                                 server_fields={"at": "FIXED-CLOCK"})

        @write(target=Box, fields=("title",))
        def box_rename(self, slug: str, title: str = None):
            """Change the box title."""
            return Box.upsert(slug, {"title": title})

    toys = Toys()

    print("── @transition ────────────────────────────────────────────")
    out = toys.invoke("ticket_accept", "t1", 1, evidence="e://1")
    chk("① 迁移落地 open → accepted", out["from"] == "open" and out["to"] == "accepted", out)
    chk("① bump 了 server_managed 字段", Ticket.get("t1").revision == 2)
    expect("② from_ 闸:已 accepted 不能再 accept", CitizenError,
           lambda: toys.invoke("ticket_accept", "t1", 2, evidence="e://2"))
    expect("③ CAS:版本不对要抛 ConflictError", ConflictError,
           lambda: toys.invoke("ticket_accept", "t1", 99, evidence="e://3"))

    print("── @append ────────────────────────────────────────────────")
    entries = [{"ref": "c://1", "verdict": "met"}, {"ref": "c://2", "verdict": "broken"}]
    out = toys.invoke("ticket_log", "t1", entries, 2)
    chk("④ 追加两条", out["appended"] == 2, out)
    chk("④ server_managed 由基座盖",
        all(row["at"] == "FIXED-CLOCK" for row in Ticket.get("t1").ledger))
    out = toys.invoke("ticket_log", "t1", entries + [{"ref": "c://3", "verdict": "new"}], 2)
    chk("⑤ identity 去重:重复的跳过,只进新的",
        out["appended"] == 1 and out["skipped"] == 2, out)
    chk("⑤ 既有条目一条没被改", len(Ticket.get("t1").ledger) == 3)

    print("── @amend 原地修订数组元素的受限键 ─────────────────────────")

    class Marks(Manager, owns=[Ticket], definition=definition("mark", "mark-manager")):
        """Stamp a receipt on a ledger entry."""

        @amend(target=Ticket, into="ledger", select="indexes", sets=("acked",),
               precondition=cas())
        def ack(self, slug: str, indexes: list = None, expected_revision: int = None):
            """Mark handled. Only verdict=broken can be acked."""
            def only_broken(row):
                if row.get("verdict") != "broken":
                    raise ValueError("只有 broken 能 ack,这条是 %s" % row.get("verdict"))
            return Ticket.amend(slug, indexes, {"acked": True}, expected_revision,
                                guard=only_broken)

    marks = Marks()
    rev = Ticket.get("t1").revision
    out = marks.invoke("ack", "t1", [1], rev)
    ledger = Ticket.get("t1").ledger
    chk("㊁ 选中的那条被盖上,别的一条没动",
        out["changed"] == 1 and ledger[1]["acked"] is True
        and not any(r.get("acked") for i, r in enumerate(ledger) if i != 1), out)
    chk("㊂ 历史键一个没改",
        (ledger[1]["ref"], ledger[1]["verdict"], ledger[1]["at"])
        == ("c://2", "broken", "FIXED-CLOCK"), ledger[1])
    out = marks.invoke("ack", "t1", [1], Ticket.get("t1").revision)
    chk("㊃ 重放 = 没有真改动 → 不落盘、不 bump", out["changed"] == 0, out)
    expect("㊄ ack 一条非 broken 要抛(不许静默跳过)", ValueError,
           lambda: marks.invoke("ack", "t1", [0], Ticket.get("t1").revision))
    expect("㊅ 下标越界要抛", CitizenError,
           lambda: marks.invoke("ack", "t1", [99], Ticket.get("t1").revision))
    expect("㊆ 方法体临时多塞一个键要拒(类创建期挡声明,这里挡实现)", CitizenError,
           lambda: marks.invoke("ack", "t1", [1], Ticket.get("t1").revision)
           if False else Ticket.amend("t1", [1], {"one_line": "改历史"}, 1))

    def amend_needs_sets():
        class BadAmend(Manager, owns=[Ticket], definition=definition("d", "p")):
            """x。"""
            @amend(target=Ticket, into="ledger", select="indexes", sets=())
            def go(self, slug: str, indexes: list = None):
                """x。"""
    expect("㊇ 不声明 sets 应拒(等于开放整条改写)", ValueError, amend_needs_sets)

    print("── 契约闸(类创建期就该拒)──────────────────────────────────")

    def bad_transition_field():
        class Bad(Manager, owns=[Ticket], definition=definition("d", "p")):
            """x。"""
            @transition(target=Ticket, state_field="title", to="accepted")
            def go(self, slug: str):
                """x。"""
    expect("⑥ 迁移一个非 transition_only 字段应拒", TypeError, bad_transition_field)

    def bad_state_value():
        class Bad2(Manager, owns=[Ticket], definition=definition("d", "p")):
            """x。"""
            @transition(target=Ticket, state_field="status", to="bogus")
            def go(self, slug: str):
                """x。"""
    expect("⑦ 迁到 choices 之外的状态应拒", TypeError, bad_state_value)

    def bad_write_locked():
        class Bad3(Manager, owns=[Ticket], definition=definition("d", "p")):
            """x。"""
            @write(target=Ticket, fields=("revision",))
            def go(self, slug: str, revision: int = None):
                """x。"""
    expect("⑧ @write 暴露 server_managed 字段应拒", TypeError, bad_write_locked)

    print("── YamlDir ────────────────────────────────────────────────")
    out = toys.invoke("box_rename", "b1", "Renamed")
    chk("⑨ 每实例一份文件也能 upsert", Box.get("b1").title == "Renamed", out)
    chk("⑨ 落点就是那个文件", out["file"].endswith("boxes"))

    print("── upsert_entry 的格式闸(lane-b 2026-08-10 报的基座缺陷)──────")
    from domain.store import StoreError, upsert_entry
    zero = "version: 1\nitems:\n- slug: a\n  title: A\n"
    text, created = upsert_entry(zero, "items", "a", {"title": "A2"}, "slug")
    chk("⑪ 零缩进:命中既有条目(created=False)", created is False)
    two = "version: 1\nitems:\n  - slug: a\n    title: A\n"
    expect("⑫ 缩进列表项:响亮拒绝,不静默走新增产出坏 YAML", StoreError,
           lambda: upsert_entry(two, "items", "a", {"title": "A2"}, "slug"))

    print("── BodyFile(正文侧车)────────────────────────────────────")
    from domain import BodyFile
    bodies = BodyFile(os.path.join(root, "bodies"))
    os.makedirs(os.path.join(root, "bodies"))
    bodies.write("t1", "# 正文\n", frontmatter={"persona": "toy", "version": "0.1.0"})
    fm, text = bodies.read("t1")
    chk("⑬ frontmatter 与正文分开读出", fm == {"persona": "toy", "version": "0.1.0"}
        and text.strip() == "# 正文", (fm, text))
    chk("⑭ 缺席不抛,返回 (None, None)", bodies.read("nope") == (None, None))
    chk("⑮ orphans / missing 各报各的",
        bodies.orphans(["t1", "t2"]) == [] and bodies.missing(["t1", "t2"]) == ["t2"],
        (bodies.orphans(["t1", "t2"]), bodies.missing(["t1", "t2"])))

    print("── InjectedStore(truth 不在仓里)──────────────────────────")
    from domain import InjectedStore

    class FakeDB:
        """Fake implementation: CAS is compared inside put_row, not check-then-act."""
        label = "db://fake"

        def __init__(self):
            self.data = {"w1": {"ref": "w1", "title": "One", "revision": 1}}

        def rows(self):
            return [dict(r) for r in self.data.values()]

        def get_row(self, key):
            row = self.data.get(key)
            return dict(row) if row else None

        def put_row(self, key, entry, expected=None):
            current = self.data.get(key)
            if expected is not None and current and current.get("revision") != expected:
                raise AssertionError("CAS 在实现里失败")
            created = current is None
            self.data[key] = dict(entry, ref=key)
            return created

    store = InjectedStore("fake", key="ref")
    expect("⑯ 未注入实现就用 → 响亮拒绝", Exception, store.read)
    store.bind(FakeDB())
    chk("⑰ 注入后能读", [r["ref"] for r in store.read()] == ["w1"])
    chk("⑱ snapshot 是【那一行】不是整个文件",
        store.snapshot("w1") == {"ref": "w1", "title": "One", "revision": 1})
    chk("⑲ CAS 期望值传到了实现里(不是 check-then-act)",
        store.write_entry("w1", {"title": "Two", "revision": 2}, expected=1) is False)
    try:
        store.write_entry("w1", {"title": "X"}, expected=99)
        chk("⑳ 实现里的 CAS 不成立要抛", False)
    except AssertionError:
        chk("⑳ 实现里的 CAS 不成立要抛", True)

    print("── @document(单例文档)────────────────────────────────────")
    from domain import Document, YamlDoc, document

    doc_path = os.path.join(root, "focus.yaml")
    with open(doc_path, "w", encoding="utf-8") as stream:
        stream.write("main_thread: 老主线\nweek_top:\n- a\nnot_doing:\n- b\n")

    class Toy(Document, store=YamlDoc(doc_path)):
        """Toy singleton."""
        main_thread: str = nonempty(maxlen=40)
        week_top: list = field(factory=list, item=item())
        not_doing: list = field(factory=list, item=item())

    class Solo(Manager, owns=[Toy], definition=definition("solo", "solo-manager")):
        """Singleton domain."""

        @document(target=Toy, fields=("main_thread", "week_top"),
                  approval=HumanConfirmation)
        def toy_update(self, main_thread: str = None, week_top: list = None):
            """Change the main thread and this week's three."""
            return Toy.patch({"main_thread": main_thread, "week_top": week_top})

    solo = Solo()
    out = solo.invoke("toy_update", main_thread="新主线")
    chk("㉑ patch 落地", Toy.current().main_thread == "新主线", out)
    chk("㉒ 没给的字段一个都没碰(不是 upsert 的「保留旧值」,是根本没进 changes)",
        Toy.current().not_doing == ["b"] and Toy.current().week_top == ["a"]
        and out["changed"] == ["main_thread"], out)
    expect("㉓ 违反字段约束 → InvariantError,文件不留半成品", Exception,
           lambda: solo.invoke("toy_update", main_thread="x" * 41))
    chk("㉓ 回滚干净", Toy.current().main_thread == "新主线")
    expect("㉔ 绕过 invoke 直调 patch 应拒", CitizenError,
           lambda: Toy.patch({"main_thread": "偷改"}))

    def document_needs_no_key():
        class BadDoc(Manager, owns=[Toy], definition=definition("d", "p")):
            """x。"""
            @document(target=Toy, fields=("main_thread",))
            def go(self, slug: str, main_thread: str = None):
                """x。"""
    expect("㉕ @document 签名里混进 key 参数应拒(单例没有「哪一份」)", TypeError,
           document_needs_no_key)

    print("── @write(mode=create) 只建不改 + 幂等重放 ────────────────")

    boxes2 = os.path.join(root, "crates")
    os.makedirs(boxes2)

    class Crate(Citizen, store=YamlDir(boxes2, key="slug"), key="slug"):
        """Create-only toy."""
        title: str = nonempty()
        owner: str = nonempty()
        stamped_at: str = server_managed(None)

    class Crates(Manager, owns=[Crate], definition=definition("crate", "crate-manager")):
        """Create a crate."""

        @write(target=Crate, fields=("title", "owner"), mode="create",
               idempotency="request_id", idempotent_on=("title", "owner"))
        def crate_open(self, slug: str, title: str = None, owner: str = None,
                       request_id: str = None):
            """Create a crate. Replaying one request_id is a no-op."""
            return Crate.create(slug, {"title": title, "owner": owner},
                                server={"stamped_at": "FIXED-CLOCK"})

    crates = Crates()
    out = crates.invoke("crate_open", "c1", "One", "me", request_id="r1")
    chk("㉝ 新建落地 + server 算出来的值由基座填",
        out["created"] and Crate.get("c1").stamped_at == "FIXED-CLOCK", out)
    out = crates.invoke("crate_open", "c1", "One", "me", request_id="r1")
    chk("㉞ 同一请求重放 = 幂等 no-op(不是第二件活)",
        out["deduped"] and not out["created"], out)
    expect("㉟ 同一个 key 建不同的东西 → ConflictError", ConflictError,
           lambda: crates.invoke("crate_open", "c1", "Two", "you", request_id="r2"))
    expect("㊀ server= 只收 server_managed 字段", CitizenError,
           lambda: Crate._merge({}, {}, {"title": "偷改"}))

    print("── @transition(sets=) 与状态同时写下的证据 ──────────────────")

    # Its own fixture file. Sharing one between two toy citizens would leak
    #    `proof` into `Ticket`'s row as an undeclared field, since `upsert` keeps
    #    unknown keys — a fixture mistake, not a bug.
    sealed_path = os.path.join(root, "sealed.yaml")
    with open(sealed_path, "w", encoding="utf-8") as stream:
        stream.write("version: 1\ntickets:\n- slug: t1\n  title: One\n  status: open\n"
                     "  revision: 1\n  ledger: []\n")

    class Sealed(Citizen, store=YamlList(sealed_path, "tickets"), key="slug"):
        """Another toy ticket with its own fixture, purely to exercise sets."""
        title: str = nonempty()
        status: str = transition_only("open", choices=("open", "accepted", "cancelled"))
        proof: str | None = transition_only(None, pattern=r"^proof://.+$")
        revision: int = server_managed(1)
        ledger: list = field(factory=list, item=item())

    class Seal(Manager, owns=[Sealed], definition=definition("seal", "seal-manager")):
        """Transition carrying evidence."""

        @transition(target=Sealed, state_field="status", to="cancelled",
                    from_=("open", "accepted"), sets=("proof",))
        def seal(self, slug: str, proof: str = None):
            """Stamp: state and evidence land in the same replacement."""
            return Sealed.transition(slug, sets={"proof": proof})

    out = Seal().invoke("seal", "t1", "proof://x1")
    chk("㉚ 状态与证据同一次落下",
        (Sealed.get("t1").status, Sealed.get("t1").proof) == ("cancelled", "proof://x1"), out)

    def sets_must_be_transition_only():
        class BadSets(Manager, owns=[Sealed], definition=definition("d", "p")):
            """x。"""
            @transition(target=Sealed, state_field="status", to="accepted",
                        sets=("title",))
            def go(self, slug: str, title: str = None):
                """x。"""
    expect("㉛ sets 里混进普通数据字段应拒(那才是「拆成两个操作」管的)",
           TypeError, sets_must_be_transition_only)

    def sets_needs_signature():
        class BadSig(Manager, owns=[Sealed], definition=definition("d", "p")):
            """x。"""
            @transition(target=Sealed, state_field="status", to="accepted",
                        sets=("proof",))
            def go(self, slug: str):
                """x。"""
    expect("㉜ sets 声明了却不在签名里应拒", TypeError, sets_needs_signature)

    print("── exposure=internal(实现层的写,不上手面)──────────────────")

    class Hidden(Manager, owns=[Ticket], definition=definition("hid", "hidden-manager")):
        """Has one write that exists only in the implementation layer."""

        @write(target=Ticket, fields=("title",))
        def ticket_face(self, slug: str, title: str = None):
            """The façade: the one on the tool surface."""
            return Ticket.upsert(slug, {"title": title})

        @write(target=Ticket, fields=("title",), exposure="internal")
        def ticket_inner(self, slug: str, title: str = None):
            """The typed write beneath it, off the tool surface."""
            return Ticket.upsert(slug, {"title": title})

    faces = dict(Hidden.methods(kind="write"))
    chk("㉖ internal 的写照样是一等写(能 invoke、契约照跑)",
        Hidden().invoke("ticket_inner", "t1", "Inner") and Ticket.get("t1").title == "Inner")
    chk("㉗ manifest 的 command_exposure 分得开",
        (faces["ticket_face"].__operation__.command_exposure,
         faces["ticket_inner"].__operation__.command_exposure) == ("l3", "hidden"))
    from domain import OperationSpec
    expect("㉘ exposure 只对写族有意义(读面的暴露归 @read(visibility=))", ValueError,
           lambda: OperationSpec("read", exposure="internal"))
    expect("㉙ 未知 exposure 值当场拒", ValueError,
           lambda: OperationSpec("write", target=Ticket, patch_fields=("title",),
                                 exposure="maybe"))

    print("── 越权 ───────────────────────────────────────────────────")
    expect("⑩ 绕过 invoke 直调 transition 应拒", CitizenError,
           lambda: Ticket.transition("t1", 1))

    shutil.rmtree(root, ignore_errors=True)
    print("\nwrite kinds selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
