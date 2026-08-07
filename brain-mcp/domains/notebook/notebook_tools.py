"""brain-mcp · notebook tools — OC's knowledge base (notebook/), exposed to CC.

The notebook (plain-md + git, its own repo;摄入→蒸馏→写回) is OC's compounding
knowledge. Exposing it = OC's "吸收多源经验" becomes recall-able from ANY tool
(ADR 0005).承重墙 = plain-md + git,工具无关。

Zone 0: grep / read the mounted notebook md. NO model call. Read is path-contained
to the notebook dir (no escaping).
"""
import datetime as _dt
import glob
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def _nb_dir():
    base = os.environ.get("OC_NOTEBOOK_DIR")
    if not base:
        # restructure: HERE 现为 brain-mcp/domains/notebook/ → repo 根上溯三级(host 兜底;容器用 /notebook)
        base = "/notebook" if os.path.isdir("/notebook") else os.path.join(HERE, "..", "..", "..", "notebook")
    return os.path.abspath(os.path.expanduser(base))


def _md_files():
    d = _nb_dir()
    return [p for p in glob.glob(os.path.join(d, "**", "*.md"), recursive=True)
            if os.sep + ".git" + os.sep not in p]


def search(query, max_hits=40):
    """Grep the notebook for `query` → matching lines with file + line number."""
    q = (query or "").strip().lower()
    if not q:
        return {"error": "empty query"}
    d = _nb_dir()
    hits = []
    for path in _md_files():
        try:
            with open(path, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    if q in line.lower():
                        hits.append({"file": os.path.relpath(path, d), "line": i,
                                     "text": line.strip()[:300]})
                        if len(hits) >= max_hits:
                            break
        except OSError:
            continue
        if len(hits) >= max_hits:
            break
    return {"query": query, "root": d, "count": len(hits), "hits": hits}


def read(relpath, limit=20000):
    """Read one notebook md (path-contained to the notebook dir)."""
    d = _nb_dir()
    full = os.path.abspath(os.path.join(d, relpath or ""))
    if full != d and not full.startswith(d + os.sep):
        return {"error": "path escapes notebook"}
    try:
        with open(full, encoding="utf-8") as f:
            s = f.read()
    except OSError as e:
        return {"error": f"read failed: {e}"}
    return {"file": relpath, "content": s if len(s) <= limit else s[:limit] + "\n…(truncated)"}


def list_(limit=300):
    d = _nb_dir()
    files = [os.path.relpath(p, d) for p in sorted(_md_files())]
    return {"root": d, "count": len(files), "files": files[:limit]}


# ── capture:座舱 → 笔记收件箱(唯一写入面)────────────────────────────────
#
# 设计见 docs/design/action-plane.md §4.1 / §8.2。三条安全约束,每条都对应下面一段代码:
#
# ① **文件名由这里生成,绝不接受调用方输入。** 公网侧的 capture 请求**没有** slug/path/filename
#    字段(见 oc-cockpit/contract/notebook.ts 的注释)。这一条直接消灭 `../../` 那一类穿越 ——
#    intent 那边真踩过:slug 一路流到 os.path.join 且不 sanitize,而那类文件正是要被注入进
#    大脑提示词的东西。
# ② **append-only:只新建,永不覆写。** 撞名就加序号。笔记是人的资产,自动化没有覆盖它的权力。
# ③ **落 inbox/,不在任何 agent 的自动读取面里。** 只由 approvals=manual 的 notebook-manager
#    profile 归档 → prompt injection 的回路在这里物理断开。
#
# 注:这里刻意不做"智能归档"(猜该进 knowledge/ 还是 growth/)。cockpit 只负责**接住**,
# 提炼交给 notebook-manager(claude-obsidian 自带 fleeting→permanent 的 Zettelkasten 流程)。

INBOX = "inbox"
NOTE_KINDS = ("fleeting", "deposit", "idea")
MAX_BODY = 20000


def _safe_segment(value):
    """把一段外来标识收成单层安全目录名。返回 '' 表示不可用(调用方据此落根)。"""
    cleaned = "".join(ch for ch in (value or "") if ch.isalnum() or ch in "._-")
    cleaned = cleaned.strip("._-")[:40]
    # '.' / '..' 在过滤后仍可能残留成空或点串 —— 一律判废,不试图"修好"它
    return "" if not cleaned or set(cleaned) <= {"."} else cleaned


def _yaml_scalar(value):
    """frontmatter 标量。笔记正文进不了 frontmatter,这里只处理短字段。"""
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    return '"' + text[:300] + '"'


def capture(note_kind="fleeting", body="", title=None, source_ref=None,
            author=None, inbox_scope="", origin="cockpit",
            context_view=None, context_selection=None):
    """把一条杂思/结论/idea 追加到笔记收件箱。只新建文件,从不修改既有笔记。"""
    if note_kind not in NOTE_KINDS:
        return {"error": f"unknown note_kind: {note_kind}"}
    text = (body or "").strip()
    if not text:
        return {"error": "empty body"}
    if len(text) > MAX_BODY:
        return {"error": f"body exceeds {MAX_BODY} chars"}
    # deposit = 上浮进长期记忆的那道门,没有出处的"结论"三周后就是又一条无源杂思
    if note_kind == "deposit" and not (source_ref or "").strip():
        return {"error": "deposit requires source_ref"}

    root = _nb_dir()
    # inbox_scope 只允许 'partner/<id>' 这一种形状,且逐段消毒 —— 不接受任意深度路径
    segments = [INBOX]
    for raw in (inbox_scope or "").split("/"):
        if not raw:
            continue
        seg = _safe_segment(raw)
        if not seg:
            return {"error": "invalid inbox_scope"}
        segments.append(seg)
        if len(segments) > 3:
            return {"error": "inbox_scope too deep"}
    target_dir = os.path.abspath(os.path.join(root, *segments))
    # 消毒之后仍然复查一次:纵深防御,不靠单一环节的正确性
    if target_dir != root and not target_dir.startswith(root + os.sep):
        return {"error": "path escapes notebook"}

    stamp = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    try:
        os.makedirs(target_dir, exist_ok=True)
        # ② 撞名加序号,永不覆写。'x' 模式 = 存在即失败,把竞态交给文件系统而不是先 exists 再写。
        for attempt in range(100):
            name = f"{stamp}-{note_kind}.md" if attempt == 0 else f"{stamp}-{note_kind}-{attempt}.md"
            full = os.path.join(target_dir, name)
            try:
                fh = open(full, "x", encoding="utf-8")
            except FileExistsError:
                continue
            with fh:
                fh.write(_frontmatter(note_kind, title, source_ref, author, origin,
                                      context_view, context_selection, stamp))
                fh.write(text.rstrip() + "\n")
            break
        else:
            return {"error": "too many notes in the same second"}
    except OSError as e:
        return {"error": f"write failed: {e}"}

    relpath = os.path.relpath(full, root).replace(os.sep, "/")
    return {"ok": True, "note_kind": note_kind, "relpath": relpath,
            "bytes": len(text.encode("utf-8")), "root": root}


def _frontmatter(note_kind, title, source_ref, author, origin,
                 context_view, context_selection, stamp):
    lines = ["---", f"kind: {note_kind}", f"created: {stamp}"]
    if title:
        lines.append(f"title: {_yaml_scalar(title)}")
    if origin:
        lines.append(f"origin: {_yaml_scalar(origin)}")
    if author:
        lines.append(f"author: {_yaml_scalar(author)}")
    if source_ref:
        lines.append(f"source: {_yaml_scalar(source_ref)}")
    # 白捡的 provenance:三周后翻到这条,你还知道当时在看什么
    if context_view or context_selection:
        view = _yaml_scalar(context_view or "")
        selection = _yaml_scalar(context_selection or "")
        lines.append(f"context: {{ view: {view}, selection: {selection} }}")
    lines += ["status: inbox", "---", ""]
    return "\n".join(lines)
