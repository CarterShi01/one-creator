"""brain-mcp · learning reflux — ADR 0021: 嘴在手上时,把学习闭合回脑(可移植)。

ADR 0020 把交互/发起闭合在手(CC),但 Hermes 的核心价值是「从跟你对话里学习」的闭环
(记忆 + background_review 造 skill + 用户模型)——而那条闭环**只被人↔Hermes 主交互轮喂**
(cron/subagent 全 skip_memory=True)。嘴搬到手后它会断粮,且交互沉进 CC 本地存储 = 撞使命
「不锁死=思维资产可移植」。本模块把学习回流回脑,两条路:

  ① DETERMINISTIC deposit(常开,手侧重建 background_review 的「主动持久化」那半):
     CC 在会话末把「会改变未来跨任务决策」的高价值结论经 brain-mcp 写进**项目记忆**
     (hermes-home/memory/<slug>/memory.md,git 备份/可移植),并排进每周「待回放」摘要。
     —— 复用 memory_tools.write(),不碰人工策展的 MEMORY.md/USER.md。

  ② skill 自进化(reflux v2,每周,见 ADR 0021 2026-06-14 修订 + docs/research/oc-1n-modeling/reflux-v2-design.md):
     **本模块只管 deposit 与 digest**;真正的「喂活脑」由 agent 容器侧的
     brain-mcp/oc-reflux-reflect.py 经公开 CLI `hermes chat`(ADR 0033 步②,memory 默认开)做(per-role:在每个
     角色 profile 下把该角色本周 digest 沉淀成该角色自己的 skill,curator 治理)。
     —— v1 的 ":8642 POST 伪造 primary turn" 已删(reinvented-wheel + 耦合内部默认值,审计判 off-track)。

记忆/技能分层:记忆按【项目】共享(deposit scope=project),skill 按【职责】私有(reflect 落各角色 profile)。
deposit 给每条带 [slug][role] 标签,供 reflect 按角色确定性分组(role = 卡的 assignee,不靠 LLM 猜)。

CLI:
  python reflux.py deposit "<高价值结论>" [--slug one-creator] [--role dev] [--title "..."]
  python reflux.py digest [--by-role]      # 打印当前待回放摘要(不发;--by-role 按角色分组)
"""
import json
import os
import sys
import time

import memory_center as MC
import memory_tools as M  # sibling — reuse the portable write path (never touches curated MEMORY/USER)
import principal_ctx
import storage_port


def _emit_usage(**kw):
    """学习漏斗埋点(ADR 0056)→ oc_usage 账本,经 materialize 公共门(ADR 0055)。
    fail-safe:遥测绝不阻塞 deposit 主流程(门不可达/沙箱无 team 目录 → 静默)。"""
    try:
        team = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))))), "team")
        if team not in sys.path:
            sys.path.insert(0, team)
        from materialize import api
        api.usage.record(**kw)
    except Exception:  # noqa: BLE001 — telemetry must never break the caller
        pass


# ── paths ──────────────────────────────────────────────────────────────────


def _reflux_dir():
    """Where the weekly pending digest + shipped archive live (git-backed in hermes-home).

    Anchored UNDER the memories root (memory_tools._root()) on purpose: that tree is owned by
    whoever does the durable memory writes (the brain-mcp host-UID user that serves CC's
    reflux_deposit). Putting reflux beside a fresh HERMES_HOME/reflux risks a UID mismatch —
    if a root `docker exec` ever created it first, the non-root deposit user can't write."""
    base = os.environ.get("OC_REFLUX_DIR")
    if not base:
        base = (storage_port.container("ledger.reflux")
                if storage_port.configured() else os.path.join(M._root(), ".reflux"))
    return os.path.abspath(os.path.expanduser(base))


def _pending_path():
    return os.path.join(_reflux_dir(), "pending.md")


def _default_slug():
    """The project this brain instance belongs to (board slug). Reflux deposits default here."""
    return os.environ.get("OC_REFLUX_SLUG") or os.environ.get("OC_PROJECT") or "one-creator"


# ── ① deterministic deposit ────────────────────────────────────────────────


def deposit(content, slug=None, role=None, title=None, queue=True):
    """Persist a high-value learning to portable project memory AND queue it for weekly reflect.

    `role` = the role/seat this learning belongs to (= the card's assignee, e.g. 'dev'); it tags the
    queued line so the weekly reflect groups by role and self-evolves skills into THAT role's profile
    (记忆按项目共享 / skill 按职责私有,见 ADR 0021)。无 role → 'general'(归到通用,不绑某职责)。
    Returns {persisted, queued} — `persisted` is memory_tools.write()'s result (the durable,
    git-backed write); `queued` records the append to the weekly digest (None if queue=False)."""
    content = (content or "").strip()
    if not content:
        return {"error": "empty content"}
    slug = slug or _default_slug()
    principal = principal_ctx.current_or("") or ""
    if not MC.can_see(slug, principal):
        return {"error": "not_authorized"}
    role = (role or "general").strip() or "general"
    persisted = M.write(content, scope="project", slug=slug, title=title)
    queued = None
    if queue and "error" not in persisted:
        os.makedirs(_reflux_dir(), exist_ok=True)
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime())
        line = f"- ({stamp}) [{slug}][{role}] {title + ': ' if title else ''}{content}\n"
        try:
            with open(_pending_path(), "a", encoding="utf-8") as f:
                f.write(line)
            queued = {"ok": True, "pending": os.path.relpath(_pending_path(), _reflux_dir())}
        except OSError as e:  # noqa: BLE001 — queue is best-effort; the durable write already happened
            queued = {"error": f"queue failed: {e}"}
    if "error" not in persisted:
        _emit_usage(name=slug, kind="learn_deposit", hand=role)   # 漏斗①(ADR 0056)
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


# ── ② weekly reflect INPUT: group the pending digest by role ─────────────────
# The reflect itself — `hermes chat` per role (ADR 0033 step②) → role-scoped skill
# self-evolution — lives agent-side in brain-mcp/oc-reflux-reflect.py (only that
# container can import run_agent). This module only prepares + rotates its input.


def _parse_role(line):
    """Pull the [role] out of a pending line `- (stamp) [slug][role] ...`.

    v1 lines (only `[slug]`, no role) fall back to 'general' — backward compatible."""
    try:
        after = line.split(")", 1)[1].lstrip()      # "[slug][role] ..."
        if after.startswith("["):
            parts = after.split("]")                  # ['[slug', '[role', ' ...']
            if len(parts) >= 2 and parts[1].lstrip().startswith("["):
                return parts[1].lstrip().lstrip("[").strip() or "general"
    except (IndexError, ValueError):
        pass
    return "general"


def build_digest_by_role(max_chars=8000):
    """Parse the pending queue → {role: digest_text}, grouped by the [role] tag.

    Each role's digest is what the weekly reflect feeds to `hermes chat` (memory on) under THAT
    role's profile, so skill self-evolution lands in the right seat (ADR 0021 记忆/技能分层)。"""
    p = _pending_path()
    if not os.path.isfile(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if ln.strip()]
    except OSError:
        return {}
    groups = {}
    for ln in lines:
        groups.setdefault(_parse_role(ln), []).append(ln)
    return {role: "\n".join(ls)[-max_chars:] for role, ls in groups.items()}


# ── CLI ─────────────────────────────────────────────────────────────────────


def _main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="OC learning reflux (ADR 0021)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("deposit", help="persist a high-value learning + queue for weekly reflect")
    d.add_argument("content")
    d.add_argument("--slug", default=None)
    d.add_argument("--role", default=None, help="seat this learning belongs to (= card assignee, e.g. dev)")
    d.add_argument("--title", default=None)
    d.add_argument("--no-queue", action="store_true")
    dg = sub.add_parser("digest", help="print the current pending digest (does not send)")
    dg.add_argument("--by-role", action="store_true", help="group by role (what reflect consumes)")
    a = ap.parse_args(argv)

    if a.cmd == "deposit":
        print(json.dumps(deposit(a.content, slug=a.slug, role=a.role, title=a.title,
                                 queue=not a.no_queue), ensure_ascii=False, indent=2))
    elif a.cmd == "digest":
        if a.by_role:
            print(json.dumps(build_digest_by_role(), ensure_ascii=False, indent=2)
                  if build_digest_by_role() else "(pending digest is empty)")
        else:
            print(build_digest() or "(pending digest is empty)")


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
