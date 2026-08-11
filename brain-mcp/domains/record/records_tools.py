"""brain-mcp · records tools — metadata-only receipt ledger for Cockpit(ADR 0097 W3)。

真相源从 append-only JSONL 换到 `oc.db` 的 `record` 表;**公开面一个字不改**
(`append(receipt_id, type, timestamp, actor, target_refs, outcome, evidence_refs, memory_ref=None)`
· `list_(limit=200)`,错误类型 `Rejected` / `Corrupt`)。

## 语义没变的部分

- `append()` 幂等:同 id 同内容 = no-op;同 id 异内容 = `Rejected`。
- 磁盘上只留白名单字段(`schema_version/receipt_id/type/timestamp/actor/target_refs/outcome/evidence_refs[/memory_ref]`)—
  答案正文、卡内容、记忆正文一律不进这条账本,那是它作为 metadata-only 索引存在的全部理由。

## 语义**刻意改变**的一点(设计文档 W3 已预告)

旧实现 `list_()` 每次都读**整个文件**、验证**每一行**,任一行坏就让整次调用 `Corrupt` ——
这是"审计账本要么完整可信、要么大声说坏了"的立场,代价是 O(总行数)。

新实现只查询并验证**返回的那一页**(`ORDER BY seq DESC LIMIT N`)。这不是偷懒:
写路径本身已经把每条记录过 `_record()` 校验过(INSERT 前),DB 又不像"任何进程都能
`open(path,'a')`追加一行垃圾"那样容易被绕过 —— 绕过写路径直接改库行,比绕过文件锁
`open(...).write()` 难得多。窗口外的历史损坏因此从"每次都查"变成"没有主动信号",
这是**已知、有记录的**代价,不是疏漏。
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import os
import re
import sys

_STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")
if _STORE_DIR not in sys.path:
    sys.path.insert(0, _STORE_DIR)

import oc_store  # noqa: E402


SCHEMA_VERSION = 1
INDEX_FILE = "index.jsonl"          # 导出文件名,保留供测试/工具引用(不再是真相源路径)

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_CONFIRMATION_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_CONFIRMATION_PREFIX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_APPROVAL_SOURCE = re.compile(r"^(command:/|cockpit:)[a-z][a-z0-9-]{0,31}$")
_REF = re.compile(r"^([a-z][a-z0-9+.-]*)://[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$")
_ACTOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:@/-]{0,127}$")
_TARGET_SCHEMES = frozenset(("cockpit", "area", "goal", "project", "team", "memory",
                                                         "infra", "message", "kanban", "workitem"))
_EVIDENCE_SCHEMES = frozenset(("snapshot", "profile", "intent", "kanban", "repo", "work",
                                                             "brain-mcp", "memory", "runlog", "records", "artifact",
                                                             "semantic", "https"))
_OUTCOMES = {
    "answer": frozenset(("answered", "degraded", "failed")),
    "change": frozenset(("applied", "failed")),
    "run": frozenset(("staged", "completed", "failed", "canceled")),
    "workitem": frozenset(("accepted", "canceled")),
}


class Rejected(ValueError):
    """The caller supplied a receipt outside the Records contract."""


class Corrupt(RuntimeError):
    """The durable index cannot be read without dropping audit evidence."""


def _db():
    """测试隔离:`OC_RECORDS_DB` 直接钉死库路径(与旧的 `OC_RECORDS_ROOT` 平级)。
    没设就走 `oc_store` 的默认解析(跟着 principal/home 走)。
    """
    override = os.environ.get("OC_RECORDS_DB")
    return os.path.abspath(os.path.expanduser(override)) if override else None


def _conn():
    return oc_store.connect_closing(_db())


def _root():
    """兼容 `selftest_store_scope`(ADR 0091 W1-c 的多家分区验证)。

    records 不再有专属子目录 —— 真相源现在是与 workitem/session/lease 共享的 `oc.db`,
    "根"就是那个库文件本身。它随 principal 换根的机制完全交给 `oc_store.db_path()`,
    本函数**不再自己解析家**(那条职责已经在 W2 交出去了)。
    """
    return _db() or oc_store.db_path()


def _timestamp(value):
    text = str(value or "").strip()
    try:
        parsed = datetime.datetime.fromisoformat(text[:-1] + "+00:00" if text.endswith("Z") else text)
    except ValueError as exc:
        raise Rejected("timestamp must be ISO-8601") from exc
    if parsed.tzinfo is None:
        raise Rejected("timestamp must include a timezone")
    return text


def _refs(values, field, schemes, required=True):
    if not isinstance(values, (list, tuple)):
        raise Rejected(f"{field} must be a list")
    if required and not values:
        raise Rejected(f"{field} must not be empty")
    if len(values) > 20:
        raise Rejected(f"{field} exceeds 20 refs")
    out = []
    for value in values:
        ref = str(value or "").strip()
        match = _REF.fullmatch(ref)
        if not match or match.group(1) not in schemes:
            raise Rejected(f"{field} contains an invalid semantic ref")
        if ref not in out:
            out.append(ref)
    return out


def _record(receipt_id, type, timestamp, actor, target_refs, outcome,
            evidence_refs, memory_ref=None):
    rid = str(receipt_id or "").strip()
    if not _ID.fullmatch(rid):
        raise Rejected("receipt_id must be a stable 1-128 character id")
    kind = str(type or "").strip()
    if kind not in _OUTCOMES:
        raise Rejected(f"type must be one of {sorted(_OUTCOMES)}")
    result = str(outcome or "").strip()
    if result not in _OUTCOMES[kind]:
        raise Rejected(f"outcome '{result}' is invalid for type '{kind}'")
    who = str(actor or "").strip()
    if not _ACTOR.fullmatch(who):
        raise Rejected("actor must be a stable machine-readable identity")
    memory = None
    if memory_ref is not None:
        memory = _refs([memory_ref], "memory_ref", frozenset(("memory",)))[0]
    record = {
        "schema_version": SCHEMA_VERSION,
        "receipt_id": rid,
        "type": kind,
        "timestamp": _timestamp(timestamp),
        "actor": who,
        "target_refs": _refs(target_refs, "target_refs", _TARGET_SCHEMES),
        "outcome": result,
        "evidence_refs": _refs(evidence_refs, "evidence_refs", _EVIDENCE_SCHEMES),
    }
    if memory is not None:
        record["memory_ref"] = memory
    return record


def _decode_row(row):
    """行 → record dict。坏 JSON / 未知字段 → `Corrupt`(与旧实现同语义)。"""
    try:
        raw = json.loads(row["doc"])
    except (TypeError, ValueError) as exc:
        raise Corrupt(f"records index is corrupt at receipt {row['id']!r}") from exc
    try:
        record = _record(
            raw.get("receipt_id"), raw.get("type"), raw.get("timestamp"),
            raw.get("actor"), raw.get("target_refs"), raw.get("outcome"),
            raw.get("evidence_refs"), raw.get("memory_ref"))
    except (AttributeError, Rejected) as exc:
        raise Corrupt(f"records index is corrupt at receipt {row['id']!r}") from exc
    if raw != record:
        raise Corrupt(f"records index has unknown fields at receipt {row['id']!r}")
    return record


def _caller():
    """本次调用的 principal。**取不到就是匿名(`""`),不兜底成创始人。**

    CLAUDE.md 硬规则:「认不出身份 = 匿名,不是创始人。任何『兜底成 founder』的默认都是灾难。」
    """
    try:
        import principal_ctx
        return str(principal_ctx.current_or("") or "")
    except Exception:  # noqa: BLE001 —— 裸 host / 未挂 tenancy
        return ""


def append(receipt_id, type, timestamp, actor, target_refs, outcome,
           evidence_refs, memory_ref=None):
    """Idempotently append one metadata-only receipt.

    Reusing an id with identical data is a no-op. Reusing it with different data
    is rejected so retries cannot silently rewrite history.

    ★ storage-convergence M4:落 `owner` 列(**由调用者身份决定,不是入参**)。
      `actor` 与 `owner` 不是一回事:前者是"谁干的"(可能是 `agent://cto`),
      后者是"这条归谁"(必是一个 principal)。合并会让"agent 替 A 干活"的回执无主。
    """
    record = _record(receipt_id, type, timestamp, actor, target_refs, outcome,
                     evidence_refs, memory_ref)
    encoded = json.dumps(record, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    targets = record["target_refs"]
    with _conn() as conn:
        with oc_store.txn(conn):
            existing = conn.execute(
                "SELECT doc FROM record WHERE id=?", (record["receipt_id"],)).fetchone()
            if existing is not None:
                current = json.loads(existing["doc"])
                if current != record:
                    raise Rejected("receipt_id already exists with different data")
                return {"ok": True, "deduped": True, "record": current,
                        "ref": f"records://{record['receipt_id']}"}
            conn.execute(
                "INSERT INTO record(id, at, kind, actor, target_ref, outcome, owner, doc)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (record["receipt_id"], record["timestamp"], record["type"], record["actor"],
                 targets[0] if targets else None, record["outcome"], _caller(), encoded))
    return {"ok": True, "deduped": False, "record": record,
            "ref": f"records://{record['receipt_id']}"}


def _drop_empty_payload_values(value):
    if isinstance(value, dict):
        out = {}
        keys = list(value)
        if any(not isinstance(key, str) or not key.strip() for key in keys):
            raise Rejected("draft_payload keys must be non-empty strings")
        for key in sorted(keys):
            item = _drop_empty_payload_values(value[key])
            if item is not None:
                out[key] = item
        return out or None
    if isinstance(value, (list, tuple)):
        out = []
        for item in value:
            normalized = _drop_empty_payload_values(item)
            if normalized is not None:
                out.append(normalized)
        return out or None
    if value is None:
        return None
    if isinstance(value, str):
        return value if value.strip() else None
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise Rejected("draft_payload numbers must be finite")
        return value
    raise Rejected("draft_payload must be JSON-compatible")


def _draft_hash12(draft_payload):
    if not isinstance(draft_payload, dict):
        raise Rejected("draft_payload must be an object")
    normalized = _drop_empty_payload_values(draft_payload)
    if not normalized:
        raise Rejected("draft_payload must contain at least one non-empty field")
    encoded = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"),
                         sort_keys=True, allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()[:12]


def _confirmation_id(prefix, draft_hash):
    candidate = f"{prefix}-{draft_hash}"
    if _CONFIRMATION_ID.fullmatch(candidate):
        return candidate
    keep = 64 - len(draft_hash) - 1
    shortened = str(prefix)[:keep].rstrip("._:-")
    candidate = f"{shortened}-{draft_hash}"
    if not _CONFIRMATION_ID.fullmatch(candidate):
        raise Rejected("confirmation_prefix is too long or invalid")
    return candidate


def _source_receipt_segment(source):
    if source.startswith("command:/"):
        return "command", source.split(":/", 1)[1]
    if source.startswith("cockpit:"):
        return "cockpit", source.split(":", 1)[1]
    raise Rejected("source must be command:/<name> or cockpit:<name>")


def _existing_record(receipt_id):
    with _conn() as conn:
        row = conn.execute("SELECT id, doc, owner FROM record WHERE id=?",
                           (receipt_id,)).fetchone()
    if row is None:
        return None
    who = _caller()
    owner = row["owner"] if "owner" in row.keys() else ""
    if owner not in ("", who):
        raise Rejected("confirmation_id already exists for another owner")
    return _decode_row(row)


def approval_prepare(source, confirmation_id=None, target_refs=None, evidence_refs=None,
                     confirmation_prefix=None, draft_payload=None):
    """Create a narrow metadata-only approval receipt for command-confirmed writes."""
    src = str(source or "").strip()
    if not _APPROVAL_SOURCE.fullmatch(src):
        raise Rejected("source must be command:/<name> or cockpit:<name>")
    if confirmation_id and (confirmation_prefix or draft_payload is not None):
        raise Rejected("use either confirmation_id or confirmation_prefix+draft_payload")
    draft_hash = None
    if confirmation_id:
        cid = str(confirmation_id or "").strip()
    else:
        prefix = str(confirmation_prefix or "").strip()
        if not prefix or draft_payload is None:
            raise Rejected("confirmation_id or confirmation_prefix+draft_payload is required")
        if not _CONFIRMATION_PREFIX.fullmatch(prefix):
            raise Rejected("confirmation_prefix must be stable and machine-readable")
        draft_hash = _draft_hash12(draft_payload)
        cid = _confirmation_id(prefix, draft_hash)
    if not _CONFIRMATION_ID.fullmatch(cid):
        raise Rejected("confirmation_id must be stable and machine-readable")
    source_kind, source_name = _source_receipt_segment(src)
    receipt_id = f"approval:{source_kind}:{source_name}:{cid}"
    targets = target_refs if target_refs else [f"cockpit://approval/{receipt_id}"]
    evidence = evidence_refs if evidence_refs else [f"brain-mcp://approval/{receipt_id}"]
    who = _caller()
    actor = f"principal://{who}" if who else "principal://anonymous"
    existing = _existing_record(receipt_id)
    if existing is not None:
        comparable = {k: existing[k] for k in (
            "schema_version", "receipt_id", "type", "actor", "target_refs",
            "outcome", "evidence_refs") if k in existing}
        expected = {
            "schema_version": SCHEMA_VERSION,
            "receipt_id": receipt_id,
            "type": "answer",
            "actor": actor,
            "target_refs": _refs(targets, "target_refs", _TARGET_SCHEMES),
            "outcome": "answered",
            "evidence_refs": _refs(evidence, "evidence_refs", _EVIDENCE_SCHEMES),
        }
        if comparable != expected:
            raise Rejected("confirmation_id already exists with different approval context")
        response = {
            "ok": True,
            "approval_ref": f"records://{receipt_id}",
            "approval_choice": "once",
            "approval_source": src,
            "confirmation_id": cid,
            "record": existing,
            "deduped": True,
        }
        if draft_hash is not None:
            response["draft_hash12"] = draft_hash
        return response
    result = append(
        receipt_id, "answer",
        datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
        actor, targets, "answered", evidence)
    response = {
        "ok": True,
        "approval_ref": result["ref"],
        "approval_choice": "once",
        "approval_source": src,
        "confirmation_id": cid,
        "record": result["record"],
        "deduped": result.get("deduped") is True,
    }
    if draft_hash is not None:
        response["draft_hash12"] = draft_hash
    return response


def list_(limit=200):
    """Return newest receipts first, **scoped to the caller**.

    ⚠️ 只校验**返回的这一页**,不再是整本账;见模块 docstring。
    `count` 是**该 principal 可见范围内**的全量(不因分页失真,也不泄漏别人的条数)。

    ## 归属(storage-convergence M4)

    此前本函数**不过滤**,而 `records_api` 的闸是 `is_orchestrator()`(ADR 0091 后恒真)
    —— 四层都没有归属,任何已认证用户能读到全部用户的回执。现在按 `owner` 收窄:

      · 有身份 → 只出自己的 **+ 未归属的存量**(`owner=''`)。
        存量不隐藏是刻意的:迁移前的行本来就没有主,把它们藏起来等于**静默丢历史**,
        而"多看到一条自己参与过的旧回执"远不如"审计账本突然少了一半"危险。
      · **匿名(取不到 principal)→ 只出未归属的**,绝不出任何有主的行。
    """
    try:
        maximum = int(limit)
    except (TypeError, ValueError) as exc:
        raise Rejected("limit must be an integer") from exc
    if maximum < 1 or maximum > 500:
        raise Rejected("limit must be between 1 and 500")
    who = _caller()
    where = "WHERE owner = '' OR owner = ?" if who else "WHERE owner = ''"
    params = (who,) if who else ()
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, doc FROM record %s ORDER BY seq DESC LIMIT ?" % where,
            params + (maximum,)).fetchall()
        total = int(conn.execute(
            "SELECT count(*) FROM record %s" % where, params).fetchone()[0])
    return {"records": [_decode_row(row) for row in rows], "count": total}
