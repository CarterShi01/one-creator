"""brain-mcp · learning reflux — ADR 0021: 嘴在手上时,把学习闭合回脑(可移植)。

ADR 0020 把交互/发起闭合在手(CC),但 Hermes 的核心价值是「从跟你对话里学习」的闭环
(记忆 + background_review 造 skill + 用户模型)——而那条闭环**只被人↔Hermes 主交互轮喂**
(cron/subagent 全 skip_memory=True)。嘴搬到手后它会断粮,且交互沉进 CC 本地存储 = 撞使命
「不锁死=思维资产可移植」。本模块把学习回流回脑,两条路:

  ① DETERMINISTIC deposit(常开,手侧重建 background_review 的「主动持久化」那半):
     CC 在会话末把「会改变未来跨任务决策」的高价值结论经 brain-mcp 写进**项目记忆**
     (hermes-home/memories/projects/<slug>/memory.md,git 备份/可移植),并排进每周「待回放」摘要。
     —— 复用 memory_tools.write(),不碰人工策展的 MEMORY.md/USER.md。

  ② AUTONOMOUS replay(每周,喂活 Hermes 原生闭环):外部调度把「待回放」摘要当一条 *primary*
     turn 注入 Hermes API server(:8642 /v1/chat/completions,memory-enabled),让大脑自己跑
     记忆 nudge + background_review(+ 日后 Honcho 用户模型)。

★关键设计约束(别踩坑):replay 必须打到 **skip_memory=False** 的入口。Hermes 自己的 cron job
  跑在 skip_memory=True(scheduler.py:1758,刻意防 cron 污染用户表征)——用它=学习石沉大海。
  API server 的 agent(api_server.py:1010,无 skip_memory=默认 False)是确认过的 primary turn 入口。

CLI:
  python reflux.py deposit "<高价值结论>" [--slug one-creator] [--title "..."]
  python reflux.py digest                 # 打印当前待回放摘要(不发)
  python reflux.py replay [--dry-run]      # 把摘要注入 Hermes(--dry-run 只构造不发)
"""
import json
import os
import time
import urllib.error
import urllib.request

import memory_tools as M  # sibling — reuse the portable write path (never touches curated MEMORY/USER)

# ── paths ──────────────────────────────────────────────────────────────────


def _reflux_dir():
    """Where the weekly pending digest + shipped archive live (git-backed in hermes-home).

    Anchored UNDER the memories root (memory_tools._root()) on purpose: that tree is owned by
    whoever does the durable memory writes (the brain-mcp host-UID user that serves CC's
    reflux_deposit). Putting reflux beside a fresh HERMES_HOME/reflux risks a UID mismatch —
    if a root `docker exec` ever created it first, the non-root deposit user can't write."""
    base = os.environ.get("OC_REFLUX_DIR")
    if not base:
        base = os.path.join(M._root(), ".reflux")
    return os.path.abspath(os.path.expanduser(base))


def _pending_path():
    return os.path.join(_reflux_dir(), "pending.md")


def _default_slug():
    """The project this brain instance belongs to (board slug). Reflux deposits default here."""
    return os.environ.get("OC_REFLUX_SLUG") or os.environ.get("OC_PROJECT") or "one-creator"


# ── ① deterministic deposit ────────────────────────────────────────────────


def deposit(content, slug=None, title=None, queue=True):
    """Persist a high-value learning to portable project memory AND queue it for weekly replay.

    Returns {persisted, queued} — `persisted` is memory_tools.write()'s result (the durable,
    git-backed write); `queued` records the append to the weekly digest (None if queue=False)."""
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    slug = slug or _default_slug()
    persisted = M.write(content, scope="project", slug=slug, title=title)
    queued = None
    if queue and "error" not in persisted:
        os.makedirs(_reflux_dir(), exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        line = f"- ({stamp}) [{slug}] {title + ': ' if title else ''}{content}\n"
        try:
            with open(_pending_path(), "a", encoding="utf-8") as f:
                f.write(line)
            queued = {"ok": True, "pending": os.path.relpath(_pending_path(), _reflux_dir())}
        except OSError as e:  # noqa: BLE001 — queue is best-effort; the durable write already happened
            queued = {"error": f"queue failed: {e}"}
    return {"persisted": persisted, "queued": queued}


def build_digest(max_chars=8000):
    """Read the pending-reflection accumulator → the digest text to replay (or '' if empty)."""
    p = _pending_path()
    if not os.path.isfile(p):
        return ""
    try:
        with open(p, encoding="utf-8") as f:
            text = f.read().strip()
    except OSError:
        return ""
    if len(text) > max_chars:  # keep most-recent lines under the cap
        text = text[-max_chars:]
        text = text[text.index("\n") + 1:] if "\n" in text else text
    return text


def _rotate_pending():
    """Archive the shipped digest so the next week starts clean (recoverable, never deleted)."""
    p = _pending_path()
    if not os.path.isfile(p):
        return None
    shipped_dir = os.path.join(_reflux_dir(), "shipped")
    os.makedirs(shipped_dir, exist_ok=True)
    dest = os.path.join(shipped_dir, time.strftime("%Y%m%d-%H%M%S.md", time.localtime()))
    try:
        os.replace(p, dest)
        return os.path.relpath(dest, _reflux_dir())
    except OSError:
        return None


# ── ② autonomous replay (inject as a primary, memory-enabled Hermes turn) ───

_SYSTEM_FRAMING = (
    "【每周学习回放】下面是你的操作员经 Claude Code(手)完成的本周高价值工作摘要。"
    "交互发生在手上,但学习要回流回你(脑)。请你据此:① 用 memory 工具更新你对该项目与操作员的"
    "长期记忆;② 若浮现可复用的方法/教训/踩过的坑,沉淀成或更新一个 skill。"
    "只记真正会改变未来跨任务决策的高价值结论(联邦记忆:细节留原处、只上浮结论)。"
)


def build_request(digest, *, model=None, session_key="oc-weekly-reflect",
                  session_id="oc-weekly-reflect", system=None):
    """Construct the (url-less) POST pieces for an API-server chat turn. Pure → unit-testable."""
    body = {
        "model": model or os.environ.get("OC_REFLUX_MODEL", "brain-model"),
        "messages": [
            {"role": "system", "content": system or _SYSTEM_FRAMING},
            {"role": "user", "content": digest},
        ],
        "stream": False,
    }
    headers = {
        "Content-Type": "application/json",
        "X-Hermes-Session-Key": session_key,   # long-term memory scoping (api_server.py)
        "X-Hermes-Session-Id": session_id,     # short-term transcript continuity across weeks
    }
    return body, headers


def replay(*, base_url=None, api_key=None, model=None, digest=None,
           session_key="oc-weekly-reflect", session_id="oc-weekly-reflect",
           timeout=240, dry_run=False, rotate=True):
    """Inject the weekly digest as a PRIMARY (memory-enabled) Hermes turn.

    base_url defaults to the in-container API server; api_key to API_SERVER_KEY env.
    dry_run → return the constructed request without sending (offline-testable).
    On a real, successful send the pending digest is rotated to shipped/."""
    # The memory-enabled turn must hit the Hermes gateway. Inside the brain-mcp
    # container that's `hermes-agent:8642` (the same target other services use via
    # HERMES_API_URL) — NOT localhost (a different container ⇒ Connection refused).
    # Prefer explicit OC_REFLUX_BASE_URL, then the shared HERMES_API_URL convention,
    # then localhost as a last resort (bare host / dev).
    base_url = (base_url or os.environ.get("OC_REFLUX_BASE_URL")
                or os.environ.get("HERMES_API_URL")
                or "http://localhost:8642").rstrip("/")
    api_key = api_key if api_key is not None else os.environ.get("API_SERVER_KEY", "")
    if digest is None:
        digest = build_digest()
    if not digest.strip():
        return {"skipped": "no pending reflections — nothing to replay"}

    body, headers = build_request(digest, model=model, session_key=session_key,
                                  session_id=session_id)
    url = f"{base_url}/v1/chat/completions"
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if dry_run:
        return {"dry_run": True, "url": url, "headers": headers, "body": body,
                "digest_chars": len(digest)}

    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as e:
        return {"ok": False, "status": e.code, "error": e.read().decode("utf-8")[:500]}
    except Exception as e:  # noqa: BLE001 — network/timeout → report, don't crash the cron
        return {"ok": False, "url": url, "error": f"{type(e).__name__}: {e}",
                "hint": "gateway unreachable — set OC_REFLUX_BASE_URL (or HERMES_API_URL) "
                        "to the Hermes API server and ensure its /v1/chat/completions is enabled"}

    try:
        parsed = json.loads(raw)
        assistant = (parsed.get("choices") or [{}])[0].get("message", {}).get("content", "")
    except (ValueError, KeyError, IndexError):
        assistant = raw[:1000]
    out = {"ok": status == 200, "status": status, "assistant": assistant[:2000],
           "digest_chars": len(digest)}
    if out["ok"] and rotate:
        out["rotated_to"] = _rotate_pending()
    return out


# ── CLI ─────────────────────────────────────────────────────────────────────


def _main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="OC learning reflux (ADR 0021)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("deposit", help="persist a high-value learning + queue for weekly replay")
    d.add_argument("content")
    d.add_argument("--slug", default=None)
    d.add_argument("--title", default=None)
    d.add_argument("--no-queue", action="store_true")
    sub.add_parser("digest", help="print the current pending digest (does not send)")
    r = sub.add_parser("replay", help="inject the pending digest as a primary Hermes turn")
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--model", default=None)
    a = ap.parse_args(argv)

    if a.cmd == "deposit":
        print(json.dumps(deposit(a.content, slug=a.slug, title=a.title,
                                 queue=not a.no_queue), ensure_ascii=False, indent=2))
    elif a.cmd == "digest":
        print(build_digest() or "(pending digest is empty)")
    elif a.cmd == "replay":
        print(json.dumps(replay(dry_run=a.dry_run, model=a.model),
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
