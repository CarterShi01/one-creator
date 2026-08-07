"""brain-mcp · Cockpit L2 会话存储 —— 索引与每轮的问题原文,**不存答案正文**。

权威设计:`docs/design/action-plane.md` §3(三层模型)· §5.4(会话存哪)· §7.3(三条边界)。
存储层见 ADR 0097 W3:从单文件 `index.json`(整仓一次性读写)换到 `oc.db` 的
`session` 表(一行一条会话,`doc` 存完整 JSON)。**公开面一个字不改**。

## 为什么住在私域而不是 panel

panel 跑在**公网暴露机**上,设计上是无持久状态的 relay。§5.1 的切分判据是
「凡是需要**记住**的,交给私域;凡是**这一屏之内答完**的,留在 panel」—— 会话持久化
按定义就是"记住"。放 panel 等于:① 给公网面加了第一个落盘文件;② 换机器/重装即丢;
③ 北京机被攻陷时连历史一起丢。

## 存什么、不存什么

存:`SessionRef`(id / owner / anchor / preview / 时间戳 / 跑过哪些行动)+ 每轮的
**问题原文 + run 指针**。

不存:**答案正文**。答案在 panel 的 `BotRunStore` 里、有 TTL(终态 24h);过期之后
列表仍答得出"我当时问了什么",答案则诚实标成已过期,**不从别处伪造一份**。

## 落点刻意在 `memories/` 之外

`hermes-home/.gitignore` 是 default-deny 且白名单了 `memories/` —— 落在那里等于把
**未经审查的自由文本**推进外部 git 仓(oc-brain-bus)。§7.3 ③ 的隔离原则与
`notebook/inbox/` 同条:只有经过上浮门的结论才有资格进注入面/长期档。

代价是它**不进备份**(与 `kanban.db` 同档,创始人 2026-07-03 已就那类接受)。
要备份就得先过上浮门,而那正是「上浮结论」那个行动的活。ADR 0097 W3 沿用同一条
判据:`session` 表**不导出**(见 `docs/design/runtime-storage-plane.md` §4)。

## 换存储没有改变的边界

每次读改写单条会话现在是"一行的 SELECT → Python 改 → UPDATE",包在 `BEGIN IMMEDIATE`
事务里 —— 与旧实现"整个 JSON 数组读出来、改一条、原子替换整个文件"的原子性等级相同,
只是不再需要为改一条会话把其余几百条一起搬一遍。
"""
from __future__ import annotations

import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone

_STORE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "store")
if _STORE_DIR not in sys.path:
    sys.path.insert(0, _STORE_DIR)

import oc_store  # noqa: E402

INDEX_FILE = "index.json"           # 历史常量,不再是真相源路径,保留供引用
ANCHOR_KINDS = frozenset({"project", "workitem", "goal", "area", "idea"})
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SESSION_ID = re.compile(r"^sess-[0-9a-f-]{8,40}$")

MAX_SESSIONS_PER_OWNER = 200
MAX_TURNS_PER_SESSION = 100
MAX_QUESTION_CHARS = 2000
PREVIEW_CHARS = 60


def _db():
    override = os.environ.get("OC_SESSIONS_DB")
    return os.path.abspath(os.path.expanduser(override)) if override else None


def _conn():
    return oc_store.connect_closing(_db())


def _root():
    """兼容 `selftest_store_scope`:会话表随 `oc_store.db_path()` 按 principal 分家,
    本函数不再自己解析 —— 与 `records_tools._root()` 同一条纪律。"""
    return _db() or oc_store.db_path()


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _preview(question):
    line = " ".join(str(question or "").split())
    return line[:PREVIEW_CHARS] + "…" if len(line) > PREVIEW_CHARS else line


def _public(session):
    return {key: value for key, value in session.items() if key != "owner"}


def _ref(session):
    return {key: value for key, value in session.items() if key not in ("owner", "turns")}


def clean_anchor(anchor):
    """anchor 必须落在闭集;形状不对返回 None —— 由调用方拒绝,**不静默丢掉**
    (丢了会变成一条挂不上的孤儿会话,而挂靠正是这套设计强过扁平列表的地方)。"""
    if anchor is None:
        return None
    if not isinstance(anchor, dict):
        return False
    kind, slug = anchor.get("kind"), anchor.get("slug")
    if kind not in ANCHOR_KINDS or not isinstance(slug, str) or not SLUG.match(slug):
        return False
    out = {"kind": kind, "slug": slug}
    label = anchor.get("label")
    if isinstance(label, str) and label.strip():
        out["label"] = label.strip()[:80]
    return out


def create(owner, runtime="panel", anchor=None):
    checked = clean_anchor(anchor)
    if checked is False:
        return {"ok": False, "error": "anchor 形状或 kind 不在闭集"}
    at = _now()
    session = {
        "schema_version": 1,
        "id": "sess-%s" % uuid.uuid4().hex[:24],
        "hermes_session_id": None,
        "runtime": runtime if runtime in ("panel", "hermes") else "panel",
        "preview": "",
        "created_at": at,
        "updated_at": at,
        "flow_ids": [],
        "turns": [],
        "owner": owner,
    }
    if checked:
        session["anchor"] = checked
    with _conn() as conn:
        with oc_store.txn(conn):
            conn.execute(
                "INSERT INTO session(id, owner, created_at, updated_at, doc) VALUES (?,?,?,?,?)",
                (session["id"], str(owner or ""), at, at,
                 json.dumps(session, ensure_ascii=False)))
            # 按 owner 收上限:私域也不做无界仓库。淘汰最旧的**自己的**(按创建顺序),
            # 不动别人的 —— 与旧实现"insert(0,...) 再砍尾巴"是同一条淘汰顺序。
            conn.execute(
                "DELETE FROM session WHERE owner=? AND id NOT IN ("
                "  SELECT id FROM session WHERE owner=? ORDER BY created_at DESC, id DESC LIMIT ?)",
                (str(owner or ""), str(owner or ""), MAX_SESSIONS_PER_OWNER))
    return {"ok": True, "session": _public(session)}


def list_(owner):
    with _conn() as conn:
        rows = conn.execute(
            "SELECT doc FROM session WHERE owner=? ORDER BY updated_at DESC",
            (str(owner or ""),)).fetchall()
    return {"ok": True, "sessions": [_ref(json.loads(row["doc"])) for row in rows]}


def grouped(owner):
    """按 anchor 聚合。未挂靠的落**最后**一组 —— 那是兜底不是主视图
    (`contract/session.ts`:别抄 ChatGPT 那条扁平列表,那是它的妥协不是优点)。"""
    buckets = {}
    order = []
    for ref in list_(owner)["sessions"]:
        anchor = ref.get("anchor")
        key = "%s:%s" % (anchor["kind"], anchor["slug"]) if anchor else ""
        if key not in buckets:
            buckets[key] = {"anchor": anchor, "sessions": []}
            order.append(key)
        buckets[key]["sessions"].append(ref)
    anchored = [buckets[key] for key in order if key]
    free = [buckets[key] for key in order if not key]
    return {"ok": True, "groups": anchored + free}


def get(owner, session_id):
    with _conn() as conn:
        row = conn.execute(
            "SELECT doc FROM session WHERE id=? AND owner=?",
            (str(session_id or ""), str(owner or ""))).fetchone()
    if row is None:
        # 不存在与不属于你返回**同一个** not_found —— 不泄漏"这条会话存在但不是你的"。
        return {"ok": False, "error": "not_found"}
    return {"ok": True, "session": _public(json.loads(row["doc"]))}


def append_turn(owner, session_id, question, run_id, flow_id=None):
    text = str(question or "").strip()
    if not text or not str(run_id or "").strip():
        return {"ok": False, "error": "question 与 run_id 必填"}
    with _conn() as conn:
        with oc_store.txn(conn):
            row = conn.execute(
                "SELECT doc FROM session WHERE id=? AND owner=?",
                (str(session_id or ""), str(owner or ""))).fetchone()
            if row is None:
                return {"ok": False, "error": "not_found"}
            item = json.loads(row["doc"])
            at = _now()
            turn = {"question": text[:MAX_QUESTION_CHARS], "run_id": str(run_id), "at": at}
            if flow_id:
                turn["flow_id"] = str(flow_id)
            item["turns"] = (item.get("turns") or [])[-(MAX_TURNS_PER_SESSION - 1):] + [turn]
            item["updated_at"] = at
            # preview 取**首轮**:列表要回答"这是关于什么的对话",而那由它怎么开始决定;
            # 取最后一轮会让同一条会话不断改名,找不回来。
            if not item.get("preview"):
                item["preview"] = _preview(text)
            if flow_id and flow_id not in item.get("flow_ids", []):
                item["flow_ids"] = list(item.get("flow_ids") or []) + [str(flow_id)]
            conn.execute(
                "UPDATE session SET updated_at=?, doc=? WHERE id=? AND owner=?",
                (at, json.dumps(item, ensure_ascii=False), str(session_id or ""), str(owner or "")))
    return {"ok": True, "session": _public(item)}


def remove(owner, session_id):
    with _conn() as conn:
        with oc_store.txn(conn):
            removed = conn.execute(
                "DELETE FROM session WHERE id=? AND owner=?",
                (str(session_id or ""), str(owner or ""))).rowcount
    if not removed:
        return {"ok": False, "error": "not_found"}
    return {"ok": True}
