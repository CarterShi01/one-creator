"""brain-mcp: the orphan declared-field gate, the second of a companion
trio of storage-convergence gates.

## What this guards against

A recurring pattern: the declaration layer runs one or two steps ahead
of the implementation layer, with no mechanism at all marking that gap.

Real samples caught by a full-repo scan:

| dead field | what it should have carried | what actually happened |
|---|---|---|
| an infra hand-capacity field | the infra channel's own "is capacity enough" gap card | four entries filled in, zero consumers — that card had nothing feeding it |
| an infra machine trust-zone field | a three-tier permeability classification | five machines filled in, zero consumers — a person had to read a runbook instead |
| a project members field | project authorization | had a schema, had a real consumer, had no write path at all — five projects, zero writes |
| a tier field with three values | resource-governance priority | only one tier value was ever read |
| an objects-backed field | "these names must exist in code first" | the criterion degraded into just "does this domain have any projects" |

An existing validator warns about a literal TODO left in a description,
but raises nothing at all for "nobody in this entire repo ever reads
this field." So the gap between declaration and implementation could
only ever be tracked by someone remembering it — and people don't.

## The criterion, and its honest limits

- Passing: the field name appears at least once outside the declaration
  directory itself — in code, a generator, a projection, or a contract.
- An exemption must carry a written reason, the same stance taken by an
  exhaustive ownership-scope selftest elsewhere: an exemption is not an
  allowlist, it's a burden of proof. A reader can judge, later, whether
  that reason still holds.
- This is text matching, not data-flow analysis: it catches "nobody has
  ever mentioned this at all," never "mentioned but never actually
  used." That boundary is deliberate — a cheap gate with no false
  positives is more useful than a precise one nobody maintains.
  Precision is supplied instead by the reasons written in the exemption
  list: an entry with no defensible reason is usually a sign that it
  really is dead.

"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(BRAIN)

# which declaration schemas' fields get scanned. Only declaration-
# time schemas — runtime ownership is governed by a different gate
SCHEMAS = [
    ("infra/core/hands.schema.json", "infra/core"),
    ("infra/core/machines.schema.json", "infra/core"),
    ("infra/core/components.schema.json", "infra/core"),
    # a central schema shared by seven separate manifests. It used to
    # be outside this gate's scan range at all — meaning the single
    # place in this repo most prone to growing orphan fields (filled in
    # by seven domains at once, unconditionally transcribed by a
    # generator into a derived output, flowing onward into disclosure
    # and persona logic) was precisely the one place this gate never
    # covered. A real orphan field grew exactly this way: declared in
    # seven places, consumed in zero
    ("domain/core/domain-manifest.schema.json", "domain/core"),
]

# citizens already migrated to the object model have their fields
# reflected out of a class instead, with no schema file left to read.
# This gate's intent hasn't changed at all — a declared field nobody
# consumes is still an orphan — only where the field list comes from
# has changed. project's schema was removed once its field truth moved
# into its own model module; the three infra schemas are still hand-
# written, since an earlier decision deliberately left infra without a
# write contract
REFLECTED = [
    ("project/model.py", "project.model:Project", "project/core"),
]

# excludes the declaration's own home directory when searching for
# consumers, otherwise a schema mentioning its own field would count as
# its own consumer
EXCLUDE_DIRS = (".git", "node_modules", "__pycache__", ".gen", "dist", "e2e/report",
                "team/.gen", "docs/research", "docs/adr")

# exemptions: each entry states explicitly why having no code
# consumer is fine
EXEMPT = {
    "description": "人读字段,遍地都是,搜出来全是噪声;它的消费者是人。",
    "title": "人读的展示名,消费者是人与生成的全景表,不是判定逻辑。",
    "name": "对象身份,被 api 层按位置读而不是按名字读。",
    "schema_version": "契约版本,由 schema 自身消费。",
    "note": "人读注解,刻意不参与任何判定 —— 它存在就是为了放不适合结构化的话。",
    "recovery": "恢复说明是给人的 runbook 素材;doctor 只读 `doctor.check` 那半。",
    "declared_in": "指针字段,指向声明它的那个文件,给人追溯用。",
}

# step one: collecting declared fields
import json  # noqa: E402


def field_names(node, out):
    """Recursively collects the keys under properties. Only key names
matter, never types — the question being asked is only whether anyone
has ever mentioned it."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                out.update(value.keys())
            field_names(value, out)
    elif isinstance(node, list):
        for item in node:
            field_names(item, out)


declared = {}
for rel, home in SCHEMAS:
    path = os.path.join(REPO, rel)
    if not os.path.isfile(path):
        continue
    names = set()
    field_names(json.load(open(path, encoding="utf-8")), names)
    for name in names:
        declared.setdefault(name, home)

# a migrated citizen's field list is reflected from its class — the
# shape a schema-derivation helper produces is structurally identical
# to a hand-written schema, so the field-name extraction below works on
# it unchanged
for _rel, target, home in REFLECTED:
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    module_name, class_name = target.split(":")
    citizen = getattr(__import__(module_name, fromlist=[class_name]), class_name)
    from domain import schema as _reflect                             # noqa: PLC0415
    names = set()
    field_names(_reflect.of_citizen_document(citizen), names)
    for name in names:
        declared.setdefault(name, home)

check("扫到了声明字段(schema 读得到)", len(declared) > 10, len(declared))

# step two: finding consumers
def has_consumer(name):
    """Whether a field name appears anywhere outside the declaration
    directory. Uses a git-aware grep, which respects gitignore semantics
    automatically and is more accurate than walking directories by hand.

    A known limitation: it can't see through a name collision. The
    criterion is simply "this token appeared somewhere else," so an
    orphan field sharing a name with an unrelated concept gets judged as
    having a consumer. A real example: a field with zero real consumers
    shares its name with both a workflow step table and an unrelated
    card concept, and a text-based grep can't tell which use is which.
    A green gate does not mean no orphans — it holds for names distinct
    enough to be unambiguous, and doesn't hold for a name collision.
    """
    done = subprocess.run(
        ["git", "grep", "-l", "--fixed-strings", name, "--",
         "*.py", "*.ts", "*.sh", "*.yml", "*.yaml"],
        capture_output=True, text=True, cwd=REPO)
    if done.returncode not in (0, 1):
        return None                                   # git unavailable
        # means unresolvable, and this never pretends otherwise
    hits = [line for line in (done.stdout or "").splitlines() if line.strip()]
    for hit in hits:
        normalized = hit.replace("\\", "/")
        if any(part in normalized for part in EXCLUDE_DIRS):
            continue
        if normalized.startswith(("infra/core/", "project/core/", "goal/core/")):
            continue                                   # the declaration's
            # own home directory never counts as a consumer
        # the manifest's own filling side is excluded as a consumer too:
        # seven domain declaration files and six manager modules' leftover
        # manifest slots are all filling this schema, never reading it.
        # Without this exclusion, a field declared in seven places and
        # consumed in zero would still count as having a consumer —
        # while the question this gate asks is precisely "does anyone
        # read this," not "does this word appear somewhere." This is
        # exactly how a real orphan field slipped through undetected
        if normalized.endswith("/domain.yaml") or normalized.endswith("/manager.py"):
            continue
        return True
    return False


orphans, unknown = [], []
for name, home in sorted(declared.items()):
    if name in EXEMPT:
        continue
    result = has_consumer(name)
    if result is None:
        unknown.append(name)
    elif not result:
        orphans.append("%s(声明于 %s)" % (name, home))

check("git grep 可用(判不出时不假装判得出)", not unknown, unknown)

# step three: the main assertion
#
# two known orphans are listed separately: they aren't "forgotten to
# wire up," they're "where to wire them hasn't been decided yet." Listing
# them here gives that decision a due date, rather than letting it look
# permanently fine by default
KNOWN_ORPHANS = {
    "explicit_refs": "Context compiler validates and expands this dynamic URI list; static grep cannot infer the read.",
    "session_policy": "Reserved Context environment policy validated at compile time; provider adapters cannot override it.",
    "capacity": "infra hands 的 `capacity.max_active`:该接基建频道 gap 卡「产能够不够」"
                "(concept-hierarchy §5)。**接消费点或删,别留着**。",
    "max_active": "同 capacity。",
    "trust_zone": "machines 的信任域:该接 ADR 0082 三档穿透分级。**接消费点或删**。",
    "presence": "运行期事实住在声明期文件里(A/B 边界唯一一处越界)。"
                "要么升为运行期数据,要么明确降为人读注解。",
    # a third one this gate caught on its own, unknown in advance —
    # exactly the reason it exists
    "machine_type": "machines 的 physical/virtual/container/external。**schema 里是必填**、"
                    "5 台机全填,却零消费者。它本该喂恢复策略(容器重建 vs 物理机换件"
                    "不是一回事)或产能视角。**接消费点或从 required 里拿掉**。",
}
surprise = [o for o in orphans if o.split("(")[0] not in KNOWN_ORPHANS]
check("★ 没有**新的** orphan 字段(声明了就要有人读)", not surprise, surprise)

known_hit = sorted(o.split("(")[0] for o in orphans if o.split("(")[0] in KNOWN_ORPHANS)
print("\n已知 orphan(等决定,不是等修):")
for name in known_hit:
    print("  · %s —— %s" % (name, KNOWN_ORPHANS[name]))
if not known_hit:
    print("  (无 —— 已知 orphan 都接上了,可以从 KNOWN_ORPHANS 里删掉)")

# step four: an exemption must carry a written reason
check("每条豁免都写了理由,且不是空话",
      all(len(v) > 15 for v in EXEMPT.values()),
      [k for k, v in EXEMPT.items() if len(v) <= 15])
check("豁免不多于声明字段总数的一半(豁免太多 = 这个闸在空转)",
      len(EXEMPT) * 2 <= len(declared), (len(EXEMPT), len(declared)))

print(f"\norphan fields selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
