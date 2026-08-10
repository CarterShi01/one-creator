"""brain-mcp · **声明字段 orphan 闸**(storage-convergence 配套三道闸之二)。

## 它挡的是什么

一个反复出现的模式:**声明层跑在实现层前面一到两步,而没有任何机制标记这个距离。**

实测(2026-08-07 全仓扫描)抓到的样本:

| 死字段 | 本该承的重 | 实际 |
|---|---|---|
| `infra hands.capacity.max_active` | 基建频道的 gap 卡「产能够不够」 | 4 条全填,**零消费者** → 那张卡无源 |
| `infra machines.trust_zone` | ADR 0082 的三档穿透分级 | 5 台全填,**零消费者** → 只能靠人读 runbook |
| `project.members` | 项目授权 | 有 schema、有消费者、**没有写路径** → 5 个项目 0 个写 |
| `tier` 1/2/3 | 资源治理优先级 | 只有 `tier:0` 被读 |
| `objects_backed` | 「代码里要先有这些名字」 | 判据退化成"该域有没有项目" |

`validate_projects` 会为 `description: TODO(...)` 报 warning,却**不会为"这个字段全仓没人读"
报任何东西**。于是声明与实现之间的距离只能靠人记得,而人记不住。

## 判据与它的诚实边界

- **正例**:字段名在**声明目录之外**出现过 ≥1 次(代码 / 生成器 / 投影 / 契约)。
- **豁免必须写理由** —— 同 `selftest_scope_exhaustive` 的立场:
  **豁免不是白名单,是举证**。读的时候能判断这条豁免是否还成立。
- ⚠️ **这是文本匹配,不是数据流分析**:它能抓住"完全没人提过",抓不住"提了但没真用"。
  这条边界是刻意的 —— 一个便宜且不会误报的闸,比一个精确但没人维护的闸有用。
  精确性靠 `EXEMPT` 里的理由补:写不出理由,通常就说明它真的是死的。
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

# 扫哪些声明 schema 的字段。只取 A 块(声明期)—— 运行期的归属由别的闸管。
SCHEMAS = [
    ("infra/core/hands.schema.json", "infra/core"),
    ("infra/core/machines.schema.json", "infra/core"),
    ("infra/core/components.schema.json", "infra/core"),
    # ★ 2026-08-10(ADR 0107):七份 manifest **共用**的中心 schema。
    #   它此前不在扫描范围里 —— 也就是说本仓最容易长出孤儿字段的地方
    #   (被七个域共同填写、由生成器无条件转录进 `.gen`、再流进
    #   disclosure/persona),恰恰是唯一没被这道闸覆盖的地方。
    #   `manager.tasks` 就是这么长出来的:七处声明、零处消费。
    ("domain/core/domain-manifest.schema.json", "domain/core"),
]

# 已迁到对象模型的公民:字段面从**类**反射,不再有 `.schema.json` 文件可读。
# 闸的意图一个字没变(声明了字段却没人消费 = 孤儿),换的只是字段面从哪来。
# ★ 2026-08-10(ADR 0103 · A-3):project 的 schema 已删,它的字段真相在
#   `project/model.py`。infra 三份仍是手写 schema(ADR 0104 裁定它刻意无写契约)。
REFLECTED = [
    ("project/model.py", "project.model:Project", "project/core"),
]

# 搜消费者时**排除**声明自己的家(否则 schema 提到自己就算有消费者了)。
EXCLUDE_DIRS = (".git", "node_modules", "__pycache__", ".gen", "dist", "e2e/report",
                "team/.gen", "docs/research", "docs/adr")

# ── 豁免:每条写明为什么它没有代码消费者也没问题 ─────────────────────────────
EXEMPT = {
    "description": "人读字段,遍地都是,搜出来全是噪声;它的消费者是人。",
    "title": "人读的展示名,消费者是人与生成的全景表,不是判定逻辑。",
    "name": "对象身份,被 api 层按位置读而不是按名字读。",
    "schema_version": "契约版本,由 schema 自身消费。",
    "note": "人读注解,刻意不参与任何判定 —— 它存在就是为了放不适合结构化的话。",
    "recovery": "恢复说明是给人的 runbook 素材;doctor 只读 `doctor.check` 那半。",
    "declared_in": "指针字段,指向声明它的那个文件,给人追溯用。",
}

# ── ① 收集声明字段 ──────────────────────────────────────────────────────────
import json  # noqa: E402


def field_names(node, out):
    """递归取 `properties` 的键。只取键名,不管类型 —— 我们问的是"有没有人提过它"。"""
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

# 已迁公民:字段面从类反射(`domain.schema.of_citizen_document` 产出的形状
# 与手写 schema 同构,所以下面 `field_names()` 原样能用)。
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

# ── ② 找消费者 ──────────────────────────────────────────────────────────────
def has_consumer(name):
    """字段名在声明目录之外出现过吗。用 git grep —— 它自带 .gitignore 语义,比自己走目录准。

    ⚠️ **已知限制:它看不穿同名。** 判据是「这个 token 在别处出现过」,
    所以一个与别的概念共用名字的孤儿字段会被判成"有消费者"。
    实例:`manager.tasks`(ADR 0107)零消费者,但 `tasks` 这个词同时是
    workflow 的步骤表与 Hermes 卡片,`git grep` 判不出哪一处在读哪一个。
    **闸绿 ≠ 没有孤儿** —— 名字够独特的那些它守得住,同名的守不住。
    """
    done = subprocess.run(
        ["git", "grep", "-l", "--fixed-strings", name, "--",
         "*.py", "*.ts", "*.sh", "*.yml", "*.yaml"],
        capture_output=True, text=True, cwd=REPO)
    if done.returncode not in (0, 1):
        return None                                   # git 不可用 = 判不出,不假装判得出
    hits = [line for line in (done.stdout or "").splitlines() if line.strip()]
    for hit in hits:
        normalized = hit.replace("\\", "/")
        if any(part in normalized for part in EXCLUDE_DIRS):
            continue
        if normalized.startswith(("infra/core/", "project/core/", "goal/core/")):
            continue                                   # 声明自己的家不算消费者
        # ★ 2026-08-10(ADR 0107):manifest 的**填写侧**同样不算消费者。
        #   七份 `*/domain.yaml` 与六份 `*/manager.py` 的 `manifest={}` 残留槽
        #   都是在**填**这份 schema,不是在**读**它。
        #   不排除的话,一个七处声明、零处消费的字段会被判成"有消费者"——
        #   而这道闸问的恰恰是"有没有人读",不是"这个词出现过没有"。
        #   `manager.tasks` 就是这么躲过去的。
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

# ── ③ ★ 主断言 ─────────────────────────────────────────────────────────────
#
# **已知的两个 orphan 单列**:它们不是"忘了接",是**接哪儿还没决定**。
# 列在这里 = 让这个决定有一个到期日,而不是无限期地看起来正常。
KNOWN_ORPHANS = {
    "capacity": "infra hands 的 `capacity.max_active`:该接基建频道 gap 卡「产能够不够」"
                "(concept-hierarchy §5)。**接消费点或删,别留着**。",
    "max_active": "同 capacity。",
    "trust_zone": "machines 的信任域:该接 ADR 0082 三档穿透分级。**接消费点或删**。",
    "presence": "运行期事实住在声明期文件里(A/B 边界唯一一处越界)。"
                "要么升为运行期数据,要么明确降为人读注解。",
    # ★ 本闸自己抓出来的第三个,我事先不知道 —— 这正是它存在的理由。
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

# ── ④ 豁免要写理由 ─────────────────────────────────────────────────────────
check("每条豁免都写了理由,且不是空话",
      all(len(v) > 15 for v in EXEMPT.values()),
      [k for k, v in EXEMPT.items() if len(v) <= 15])
check("豁免不多于声明字段总数的一半(豁免太多 = 这个闸在空转)",
      len(EXEMPT) * 2 <= len(declared), (len(EXEMPT), len(declared)))

print(f"\norphan fields selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
