"""card_mailbox — 卡就是信箱:一张卡上的四条通信边(S5/S6/S7,2026-08-11)。

第 2 层(WorkItem 内的通信)按**边**切,不按**文种**切。ADR 0061 按文种切
(spec/plan/acceptance/report/tasks),那套文种来自 spec-kit / BMAD 的文档标准本体论;
而使命句写的是「在人与 agent 协作的**每一道边界**上管理上下文」—— 边界,不是文种。

穷举 WorkItem 内的边,只有四条:

    INHERITED   上游卡 → 本卡        agent   Brain 编译,派生物
    NOTES       手 → 下一只手        agent   持 lease 的手
    FINDING     手 → 人 + 下游       human   持 lease 的手,append-only   ★
    ACCEPTANCE  手 → 人              human   判据建卡写死,证据手填

意图**不在这一层**:`/ask` 是命令面 2×2 的左上格、零存储,产物 `ask{}` 挂 **WorkItem**
不挂 Card(ADR 0095 不动)。`plan` 也不在:plan 不是通信,plan 是卡的分解本身 = DAG。

## 四条边里两条完全原生(glue-only,实测核对过才造)

| 边 | 落点 | 造不造 |
|---|---|---|
| `NOTES` | **原生 `SECTION:NOTES`**,`--notes` / `--append-notes` | ❌ 不造,连 SECTION 名都一样 |
| `ACCEPTANCE` | **原生 `AC:BEGIN/END`**,`--ac` / `--check-ac` | ❌ 不造 |
| `INHERITED` | 自定义 SECTION | ✅ 造(派生物,上游没有这个概念) |
| `FINDING` | 自定义 SECTION | ✅ 造(append-only 由 Brain 保证) |

`FINAL_SUMMARY` 原生存在但**不用来装 FINDING**:它是 replace 语义的"收尾",
而 FINDING 是干活当中持续 append 的发现。语义不同,别因为形状像就并进去。

## 写权:每一次写都先过租约(法则 2)

`oc.db` 的 `work_lease.verify` 是唯一定序点。**`.locks/` 不是** —— 它挡"同时写坏
一个文件",挡不住"两只手都以为领到了同一张卡"。

自定义 SECTION 由 Brain **直接改文件**(CLI 不认识它们),因此必须与 `backlog_backend`
共用同一把 `_WRITE_LOCK`:本进程内串行,跨进程还有 Backlog 的 `.locks/` 兜一层。
"""
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = _HERE
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

import work_lease as LEASE  # noqa: E402

# ── 卡后端端口 ───────────────────────────────────────────────────────────
#
# ★ 2026-08-11:原来是 `import backlog_backend as B`(domains/execution),
#   撞结构不变量 2「域之间不互相 import,跨域只经 ref」。
#
#   而且耦合比一次 import 更深:用到的四样里有**两个私有成员**
#   (`_cli` 与 `_WRITE_LOCK`)—— work 域伸手进 execution 的内部,
#   还持着它的写锁。那是一条**隐式契约**:"谁改卡,谁必须与后端的写串行"。
#   端口化不是绕开耦合,是把那条隐式契约**变成显式的四格**:
#
#       get_card / list_cards  读
#       run_cli                写(经后端自己的 CLI)
#       write_lock             与后端的写串行 —— 必须是**同一把锁**,不能各持各的
#
#   接线在 `app/wiring.py`。没注入就响亮失败,不给默认实现。
_BACKEND = {}
_OUTBOX = {}


def register_card_backend(*, get_card=None, list_cards=None, run_cli=None, write_lock=None):
    """组装层注入卡后端(今天是 `execution/backlog_backend`)。"""
    _BACKEND.update({k: v for k, v in
                     {"get_card": get_card, "list_cards": list_cards,
                      "run_cli": run_cli, "write_lock": write_lock}.items()
                     if v is not None})


def register_outbox(emit):
    """组装层注入 OUTBOX(今天是 `domains/work/run_outbox`)——**可选**。

    只为「NOTES/FINDING 写了要留一条痕迹,好让 `work_changes` 知道有新内容」这一件事。
    不注入就静默不发(见 `_emit_note` 的 try/except)—— 少一条"有新内容"的提示,
    不该把一次成功的写卡变成失败,那正是 `workitem_service._write_receipt` 同一条纪律。
    """
    if emit is not None:
        _OUTBOX["emit"] = emit


def _emit_note(project, unit, card_id, holder, edge, text):
    emit = _OUTBOX.get("emit")
    if emit is None:
        return
    try:
        preview = str(text or "").strip().replace("\n", " ")[:200]
        emit("%s/%s" % (project, unit), card_id, "note",
            payload={"edge": edge, "by": holder, "preview": preview})
    except Exception:  # noqa: BLE001 —— 记不上一条"有新内容"的提示,不该拖累已经成功的写
        pass


def _backend(name):
    port = _BACKEND.get(name)
    if port is None:
        raise RuntimeError(
            "卡后端的 %s 端口未注入 —— work 不直接依赖 execution,"
            "brain-mcp 应在 wiring 里 register_card_backend(%s=…)" % (name, name))
    return port


class _B:
    """把端口包成旧的 `B.` 形状 —— 调用点一个字不用改,读起来仍是"问后端要"。"""

    @staticmethod
    def get_card(*a, **kw):
        return _backend("get_card")(*a, **kw)

    @staticmethod
    def list_cards(*a, **kw):
        return _backend("list_cards")(*a, **kw)

    @staticmethod
    def _cli(*a, **kw):
        return _backend("run_cli")(*a, **kw)

    @property
    def _WRITE_LOCK(self):
        return _backend("write_lock")


B = _B()

# 每条边的接收者分辨率。同一张卡,两种投影,**零重复真相**:
# 手只吃 agent 那半(意图保真、不被过程噪音淹),人只看 human 那半(exception-first、一眼可决)。
AUDIENCE = {
    "INHERITED": "agent",
    "NOTES": "agent",
    "FINDING": "human",
    "ACCEPTANCE": "human",
}
NATIVE = {"NOTES", "ACCEPTANCE"}          # 上游原生承载,OC 不造
DERIVED = {"INHERITED"}                    # 派生物:手改了下次重算即覆盖
APPEND_ONLY = {"FINDING"}

_AC = re.compile(r"<!--\s*AC:BEGIN\s*-->(.*?)<!--\s*AC:END\s*-->", re.S)


class WriteRefused(PermissionError):
    """写闸拒绝。**带原因** —— 手需要知道是"没租约"还是"run 被取代",两者的下一步不同。"""


# ── 读:四条边 + 双投影 ────────────────────────────────────────────────────────

def edges(project, unit, card_id):
    """一张卡的四条边:`{INHERITED, NOTES, FINDING, ACCEPTANCE}`,缺的是空串。"""
    card = B.get_card(project, unit, card_id)
    if not card:
        return None
    sec = card.get("sections") or {}
    out = {k: (sec.get(k) or "").strip() for k in ("INHERITED", "NOTES", "FINDING")}
    with open(card["path"], encoding="utf-8") as fh:
        text = fh.read()
    m = _AC.search(text)
    out["ACCEPTANCE"] = (m.group(1).strip() if m else "")
    return out


def project_for(project, unit, card_id, audience):
    """按接收者投影。`audience ∈ {"agent","human"}`。

    ★ 两种投影**无交集、并集 = 全部四条边**。这是"同一份卡、两种分辨率"的机器化表达:
      任何一条边同时出现在两侧,就意味着有一份真相被复制了两遍,而复制就是漂移的起点。
    """
    all_edges = edges(project, unit, card_id)
    if all_edges is None:
        return None
    return {k: v for k, v in all_edges.items() if AUDIENCE.get(k) == audience}


# ── 写:每一次都先过租约 ──────────────────────────────────────────────────────

def _gate(project, unit, card_id, holder, run_id, section):
    """写闸。返回卡路径;拒绝则抛 `WriteRefused`。"""
    if section in DERIVED:
        raise WriteRefused("`%s` 是派生物,只有编译器能写(手写了下次重算即覆盖)" % section)
    board = "%s/%s" % (project, unit)
    v = LEASE.verify(board, card_id, holder, run_id)
    if not v.get("ok"):
        raise WriteRefused("没有有效租约,拒绝写 `%s`:%s" % (section, v.get("reason")))
    card = B.get_card(project, unit, card_id)
    if not card:
        raise WriteRefused("卡不存在:%s" % card_id)
    return card["path"]


def append_finding(project, unit, card_id, holder, run_id, text):
    """往 `FINDING` 追加一条。**append-only**:只加不改,已有内容一个字节不动。

    这是四条边里唯一"人和下游都读"的一条,也是关单分流的**唯一输入**。
    """
    path = _gate(project, unit, card_id, holder, run_id, "FINDING")
    line = "- " + str(text).strip().replace("\n", " ")
    with B._WRITE_LOCK:
        with open(path, encoding="utf-8") as fh:
            body = fh.read()
        body = _append_section(body, "FINDING", line, audience="human", append_only=True)
        _atomic_write(path, body)
    _emit_note(project, unit, card_id, holder, "FINDING", text)
    return {"ok": True}


def append_override_finding(project, unit, card_id, actor, text):
    """把控制面的作废理由追加到 `FINDING`，不冒充一只持 lease 的手。

    这是 `kanban_cancel` 唯一的越权写口：cancel 本来就是创始人接管动作，成功后租约
    已释放，若仍要求旧 holder/run_id，作废理由将永远无法落盘。它只允许 append、
    只写人侧可见的 FINDING，并带明确 actor；不能改 NOTES/INHERITED/ACCEPTANCE。
    """
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    if str(card.get("status") or "").strip().lower() != "blocked":
        return {"ok": False, "error": "控制面只可在 blocked Card 追加 HITL 答复"}
    reason = str(text or "").strip().replace("\n", " ")
    if not reason:
        return {"ok": False, "error": "作废理由不能为空"}
    who = str(actor or "unknown").strip().replace("\n", " ")
    line = "- 【作废 · %s】%s" % (who, reason)
    with B._WRITE_LOCK:
        with open(card["path"], encoding="utf-8") as fh:
            body = fh.read()
        body = _append_section(body, "FINDING", line, audience="human", append_only=True)
        _atomic_write(card["path"], body)
    _emit_note(project, unit, card_id, who, "FINDING", reason)
    return {"ok": True}


def write_notes(project, unit, card_id, holder, run_id, text, append=True):
    """`NOTES` 边 —— **走上游原生 `--notes` / `--append-notes`**,不自己改文件。

    能复用就不造(glue-only):上游连 SECTION 名都叫 `NOTES`,`--append-notes` 就是
    我们要的 append 语义。自己写文件只会多一处要跟上游对齐的地方。
    """
    _gate(project, unit, card_id, holder, run_id, "NOTES")
    flag = "--append-notes" if append else "--notes"
    with B._WRITE_LOCK:
        proc = B._cli(project, unit, ["task", "edit", str(card_id), flag, str(text)])
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-300:]}
    _emit_note(project, unit, card_id, holder, "NOTES", text)
    return {"ok": True}


def _board_parts(board):
    project, sep, unit = str(board or "").partition("/")
    if not sep or not project.strip() or not unit.strip():
        raise ValueError("board 必须是 project/unit")
    return project.strip(), unit.strip()


def pending_rows(board, card_id):
    """Return the whole NOTES edge in the row shape consumed by pending.parse.

    A NOTES section can contain multiple fenced HITL entries, so it must stay a
    single body.  Splitting it into lines destroys the JSON fences.
    """
    project, unit = _board_parts(board)
    found = edges(project, unit, card_id)
    if found is None:
        return []
    body = str(found.get("NOTES") or "")
    return [{"id": None, "card": card_id, "author": None,
             "body": body, "created_at": None}] if body else []


def append_runner_notes(board, card_id, holder, run_id, text):
    """Board-shaped wrapper for a lease-fenced Runner NOTES append."""
    project, unit = _board_parts(board)
    return write_notes(project, unit, card_id, holder, run_id, text, append=True)


def append_control_notes(board, card_id, actor, text):
    """Append a validated control-plane answer to NOTES after a Card is blocked.

    A blocked Card no longer has a live worker lease, so a human answer cannot
    pass ``write_notes``.  This is the narrow counterpart of
    ``append_override_finding``: callers must authenticate the actor and
    validate the pending request before invoking it.  It is not exposed as a
    generic MCP comment or note mutation.
    """
    project, unit = _board_parts(board)
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    body = str(text or "").strip()
    who = str(actor or "").strip()
    if not body or not who:
        return {"ok": False, "error": "actor 与正文不能为空"}
    with B._WRITE_LOCK:
        proc = B._cli(project, unit, ["task", "edit", str(card_id),
                                      "--append-notes", body])
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout)[-300:]}
    _emit_note(project, unit, card_id, who, "NOTES", body)
    return {"ok": True}


def set_inherited(project, unit, card_id, text):
    """写 `INHERITED`。**整节覆写,不合并** —— 它是派生物,不是账本。

    没有 holder/run_id 参数:这条边**不属于任何一只手**,由编译器写(S6)。
    """
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    with B._WRITE_LOCK:
        with open(card["path"], encoding="utf-8") as fh:
            body = fh.read()
        body = _append_section(body, "INHERITED", str(text).strip(),
                               audience="agent", derived=True, replace=True)
        _atomic_write(card["path"], body)
    return {"ok": True}


def _append_section(body, name, text, audience="agent", append_only=False,
                    derived=False, replace=False):
    pat = re.compile(r"(<!--\s*SECTION:%s:BEGIN\s*-->)(.*?)(<!--\s*SECTION:%s:END\s*-->)"
                     % (name, name), re.S)
    m = pat.search(body)
    if m:
        old = m.group(2).strip()
        new = text if replace else ((old + "\n" + text).strip() if old else text)
        return body[:m.start(2)] + "\n" + new + "\n" + body[m.end(2):]
    marks = "audience:%s" % audience
    if append_only:
        marks += " append-only:true"
    if derived:
        marks += " derived:true"
    # ⚠️ 标记放在 BEGIN **之外**(实测踩过):放在 BEGIN 同一行会被 SECTION 正则连同正文
    #    一起捕获,于是编译 INHERITED 时上游的 `audience:human append-only:true` 会
    #    **混进下游正文** —— 元数据被当成内容,而且下游 agent 会读到一句莫名其妙的话。
    return body.rstrip() + (
        "\n\n## %s\n<!-- %s -->\n<!-- SECTION:%s:BEGIN -->\n%s\n<!-- SECTION:%s:END -->\n"
        % (name.title(), marks, name, text, name))


def _atomic_write(path, body):
    """tmp + rename。

    ⚠️ 上游写卡是 `Bun.write` **就地写**(`file-system/operations.ts:745`),
    所以它自己要靠 `task-watcher.ts:91` 的重试兜半截读。**我们不学这个** ——
    Brain 是唯一写者,顺手把它做成原子的,读侧就少一类要防的失败。
    """
    tmp = path + ".oc-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(body)
    os.replace(tmp, path)


# ── S6:FINDING 沿 DAG 编译成下游的 INHERITED ─────────────────────────────────

def compile_inherited(project, unit, card_id, compiler=None):
    """读本卡 `dependencies[]` 上游卡的 `FINDING`,裁剪后整节覆写本卡 `INHERITED`。

    触发点是**下游卡拿到 lease 的同一次调用**(`work_next` 拿到租约之后、返回之前),
    不新增往返。

    `compiler(card, findings) -> str` 可注入。缺省是**确定性直通**(全量带出处),
    不调模型 —— 理由与 ADR 0089 让规划可插拔同源:**编译策略是策略,不是内核**,
    而内核里不该有模型(协调环里放模型 = 不可重放)。生产上由 Brain 注入 LLM 编译器。

    ⚠️ 只吃**直接依赖**,不做传递闭包。多跳传递会不会失真尚未验证(S6 §8.3 的遗留局限),
    在验证之前不扩大半径。
    """
    card = B.get_card(project, unit, card_id)
    if not card:
        return {"ok": False, "error": "卡不存在:%s" % card_id}
    findings = []
    for dep in card.get("dependencies") or []:
        up = B.get_card(project, unit, dep)
        if not up:
            continue
        text = ((up.get("sections") or {}).get("FINDING") or "").strip()
        if text:
            findings.append({"card": up.get("id"), "title": up.get("title"), "text": text})
    if not findings:
        set_inherited(project, unit, card_id, "（上游没有留下 FINDING。）")
        return {"ok": True, "kept": 0, "candidates": 0}
    candidates = sum(1 for f in findings for ln in f["text"].splitlines()
                     if ln.strip() and not ln.strip().startswith("<!--"))
    body = (compiler or _passthrough)(card, findings)
    set_inherited(project, unit, card_id, body)
    kept = sum(1 for ln in body.splitlines()
               if ln.strip() and not ln.strip().startswith("<!--"))
    # kept/candidates 是 §8.2 那条"分区正确性"验收的**输入**:它量的不是裁剪率好不好,
    # 是让人能一眼看出"丢了多少、留了多少",再去逐条问丢得对不对。
    return {"ok": True, "kept": kept, "candidates": candidates}


def _passthrough(card, findings):
    """缺省编译器:全量带出处。**不裁剪** —— 裁剪需要判断,判断需要模型,
    而这个模块必须能在没有模型的环境里跑(选测、离线、降级)。
    """
    out = []
    for f in findings:
        out.append("<!-- from:%s -->" % f["card"])
        out.extend(line for line in f["text"].splitlines() if line.strip())
    return "\n".join(out)


# ── S7:关单分流器 ────────────────────────────────────────────────────────────

HARVEST_TARGETS = ("adr", "design", "memory", "archive")


def harvest_list(project, unit):
    """关单清单:全部卡的 `FINDING` 逐条摊平,每条待人四选一。

    **只问 FINDING,不问其余三节。** 它天生就是"跑起来才发现的" = 已过滤的候选集;
    其余三节确定退役(INHERITED 是派生物、NOTES 是过程、ACCEPTANCE 已用于关卡判定)。

    这正是「关单收割一次都没跑通」的形状修法:输入从"重读全部卡"降成"FINDING 的条目列表"。

    **不做硬门**(ADR 0062:判断权在人)。本函数只产清单,不替人判、也不阻止关卡 ——
    硬门会逼出敷衍的 `none`,那比没有门更糟。
    """
    items = []
    for card in B.list_cards(project, unit, include_archive=True):
        text = ((card.get("sections") or {}).get("FINDING") or "").strip()
        for line in text.splitlines():
            line = line.strip().lstrip("-").strip()
            if line and not line.startswith("<!--"):
                items.append({"card": card.get("id"), "title": card.get("title"),
                              "finding": line, "targets": list(HARVEST_TARGETS)})
    return items
