"""brain-mcp · Cockpit L2 会话存储 —— 索引与每轮的问题原文,**不存答案正文**。

权威设计:`docs/design/action-plane.md` §3(三层模型)· §5.4(会话存哪)· §7.3(三条边界)。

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
**未经审查的自由文本**推进外部 git 仓(one-creator-notebook)。§7.3 ③ 的隔离原则与
`notebook/inbox/` 同条:只有经过上浮门的结论才有资格进注入面/长期档。

代价是它**不进备份**(与 `kanban.db` 同档,创始人 2026-07-03 已就那类接受)。
要备份就得先过上浮门,而那正是「上浮结论」那个行动的活。
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone

INDEX_FILE = "index.json"
ANCHOR_KINDS = frozenset({"project", "workitem", "goal", "area", "idea"})
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SESSION_ID = re.compile(r"^sess-[0-9a-f-]{8,40}$")

MAX_SESSIONS_PER_OWNER = 200
MAX_TURNS_PER_SESSION = 100
MAX_QUESTION_CHARS = 2000
PREVIEW_CHARS = 60


def _root():
    base = os.environ.get("OC_SESSIONS_ROOT")
    if not base:
        # 实施计划 W6:多家模式下按调用者解析家;默认关时 `home_for` 恒回基础 home,
        # 与改造前逐字节相同。取不到 tenancy 层(裸 host / 早期 import)则退回旧逻辑。
        home = _home_for_caller() or os.environ.get("HERMES_HOME")
        # ★ 刻意不落 memories/ —— 那是 git 备份白名单,见模块 docstring。
        base = (os.path.join(home, "cockpit", "sessions") if home else
                "~/workspace/one-creator/hermes-home/cockpit/sessions")
    return os.path.abspath(os.path.expanduser(base))


def _home_for_caller():
    """当前调用者的家。多家模式关 → 基础 home;拿不到 → None(调用方退回旧逻辑)。"""
    try:
        import principal_ctx
        import home as _home
        return _home.home_for(principal_ctx.current_or(None))
    except Exception:  # noqa: BLE001
        return None


def _path():
    return os.path.join(_root(), INDEX_FILE)


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _load():
    try:
        with open(_path(), encoding="utf-8") as stream:
            document = json.load(stream)
    except (OSError, ValueError):
        # 首次启动 / 文件损坏 —— 从空开始。会话索引是便利,不该让整个面挂掉。
        return []
    items = document.get("sessions") if isinstance(document, dict) else None
    return items if isinstance(items, list) else []


def _flush(sessions):
    root = _root()
    os.makedirs(root, exist_ok=True)
    payload = {"schema_version": 1, "sessions": sessions}
    # 原子替换:半截文件比没有文件更坏(下次启动会静默丢掉全部历史)。
    handle, tmp = tempfile.mkstemp(dir=root, prefix=".sessions-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False)
        os.replace(tmp, _path())
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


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
    sessions = _load()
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
    sessions.insert(0, session)
    # 按 owner 收上限:私域也不做无界仓库。淘汰最旧的**自己的**,不动别人的。
    mine = [item for item in sessions if item.get("owner") == owner]
    if len(mine) > MAX_SESSIONS_PER_OWNER:
        doomed = {item["id"] for item in mine[MAX_SESSIONS_PER_OWNER:]}
        sessions = [item for item in sessions if item["id"] not in doomed]
    _flush(sessions)
    return {"ok": True, "session": _public(session)}


def list_(owner):
    mine = [item for item in _load() if item.get("owner") == owner]
    mine.sort(key=lambda item: item.get("updated_at", ""), reverse=True)
    return {"ok": True, "sessions": [_ref(item) for item in mine]}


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
    for item in _load():
        if item.get("id") == session_id and item.get("owner") == owner:
            return {"ok": True, "session": _public(item)}
    # 不存在与不属于你返回**同一个** not_found —— 不泄漏"这条会话存在但不是你的"。
    return {"ok": False, "error": "not_found"}


def append_turn(owner, session_id, question, run_id, flow_id=None):
    text = str(question or "").strip()
    if not text or not str(run_id or "").strip():
        return {"ok": False, "error": "question 与 run_id 必填"}
    sessions = _load()
    for item in sessions:
        if item.get("id") != session_id or item.get("owner") != owner:
            continue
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
        _flush(sessions)
        return {"ok": True, "session": _public(item)}
    return {"ok": False, "error": "not_found"}


def remove(owner, session_id):
    sessions = _load()
    kept = [item for item in sessions
            if not (item.get("id") == session_id and item.get("owner") == owner)]
    if len(kept) == len(sessions):
        return {"ok": False, "error": "not_found"}
    _flush(kept)
    return {"ok": True}
