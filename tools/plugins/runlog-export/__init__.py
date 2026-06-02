"""runlog-export — persist Hermes conversations into the git notebook.

WHY THIS EXISTS (CLAUDE.md「允许例外:自研一小块」):
  Hermes keeps the canonical transcript in SQLite (~/.hermes/state.db, NOT git).
  Its only built-in file export (sessions.write_json_snapshots) writes JSON into
  the hardcoded ~/.hermes/sessions dir, which also holds gateway/debug files — so
  it can't be redirected into the notebook without dragging operational noise in.
  There is no off-the-shelf "export conversation as markdown into a chosen dir"
  hook, so we write this thin glue. It is an isolated, removable adapter:
  delete the two compose mounts + the plugins.enabled line and it's gone clean.

WHAT IT DOES:
  On `on_session_end` — fired at the END OF EVERY run_conversation turn in the
  SHARED agent loop (conversation_loop.py), so it works for the WebUI, CLI, and
  gateway alike. (We deliberately do NOT use on_session_finalize: that only
  fires from the gateway/CLI front-ends, never the WebUI's in-process path, so
  WebUI chats would never be captured.) Read that session from state.db via
  Hermes's own SessionDB API and render a markdown transcript into
  <HERMES_HOME>/memories/runlogs/. Because ./notebook is bind-mounted at
  <HERMES_HOME>/memories, the file lands in notebook/runlogs/ and the existing
  10s autocommit pushes it to GitHub.

  The file is keyed by session id and rewritten each turn, so it always holds
  the full current conversation (including the latest reply). Cost: the notebook
  sees one commit per ~10s while a chat is active (it's the "detail" layer —
  MEMORY.md stays the curated index, untouched).

  Raw transcript = the "detail" layer (CLAUDE.md 记忆分层). MEMORY.md/USER.md
  remain the curated, bounded index — this plugin never touches them.

COUPLING / tech debt (documented per CLAUDE.md):
  - Hermes-private plugin hook API (the sanctioned extension point).
  - state.db schema, accessed only through SessionDB (not raw SQL).
  Both are isolated here; if Hermes changes them, only this file breaks.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import datetime, timezone

logger = logging.getLogger("runlog-export")

# Filenames are keyed by session id, so re-finalize (e.g. /new then later a
# shutdown) just rewrites the same file. Slug keeps them filesystem-safe.
_SLUG_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _slug(text: str, limit: int = 60) -> str:
    text = _SLUG_RE.sub("-", (text or "").strip()).strip("-")
    return text[:limit] or "untitled"


def _runlogs_dir():
    """<HERMES_HOME>/memories/runlogs == ./notebook/runlogs on the host."""
    from hermes_constants import get_hermes_home
    return get_hermes_home() / "memories" / "runlogs"


# Conservative fail-safe used ONLY if Hermes's own redactor can't be imported.
# These files are pushed to GitHub, so the fallback must never pass raw secrets
# through. Covers common token shapes + KEY=VALUE / KEY: VALUE assignments.
_FALLBACK_SECRET_RE = re.compile(
    r"sk-[A-Za-z0-9_-]{8,}"
    r"|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"
    r"|AKIA[0-9A-Z]{12,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{5,}"  # JWT
    r"|(?i:bearer)\s+[A-Za-z0-9._-]{12,}"
)
_FALLBACK_ASSIGN_RE = re.compile(
    r"(?i)((?:api[_-]?key|secret|token|password|passwd)[\"'\s]*[:=]\s*[\"']?)"
    r"([^\s\"'\n]{6,})"
)


def _fallback_redact(text: str) -> str:
    if not text:
        return text
    text = _FALLBACK_ASSIGN_RE.sub(lambda m: m.group(1) + "***", text)
    return _FALLBACK_SECRET_RE.sub("***", text)


def _redact(text):
    """Force redaction on — these files are pushed to GitHub. Prefer Hermes's
    comprehensive redactor; if it can't be imported, fail SAFE to the built-in
    fallback rather than emitting raw text."""
    if not text:
        return text
    try:
        from agent.redact import redact_sensitive_text
        return redact_sensitive_text(text, force=True)
    except Exception:
        return _fallback_redact(text)


def _content_to_text(content) -> str:
    """Messages may carry a string or a list of multimodal blocks."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict):
                parts.append(block.get("text") or block.get("type") or "")
            else:
                parts.append(str(block))
        return "\n".join(p for p in parts if p)
    return str(content)


def _fmt_ts(ts) -> str:
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc).strftime(
            "%Y-%m-%d %H:%M:%SZ"
        )
    except Exception:
        return str(ts)


def _render(meta: dict, messages: list) -> str:
    sid = meta.get("id", "")
    title = meta.get("title") or "(untitled)"
    lines = [
        f"# {title}",
        "",
        f"- session_id: `{sid}`",
        f"- model: `{meta.get('model') or '?'}`",
        f"- started: {_fmt_ts(meta.get('started_at'))}",
        f"- ended: {_fmt_ts(meta.get('ended_at')) if meta.get('ended_at') else '(open)'}",
        f"- messages: {meta.get('message_count', len(messages))}",
        f"- end_reason: {meta.get('end_reason') or '-'}",
        "",
        "---",
        "",
    ]
    for msg in messages:
        role = msg.get("role", "?")
        ts = _fmt_ts(msg.get("timestamp")) if msg.get("timestamp") else ""
        body = _redact(_content_to_text(msg.get("content")))
        if role == "tool":
            head = f"### tool result: {msg.get('tool_name') or msg.get('tool_call_id') or ''}".rstrip()
        else:
            head = f"## {role}"
        lines.append(f"{head}  {('· ' + ts) if ts else ''}".rstrip())
        if body.strip():
            lines.append("")
            lines.append(body.rstrip())
        # Assistant tool calls — record what the hand was asked to do.
        for call in (msg.get("tool_calls") or []):
            fn = (call.get("function") or {}) if isinstance(call, dict) else {}
            name = fn.get("name") or (call.get("name") if isinstance(call, dict) else "")
            args = _redact(_content_to_text(fn.get("arguments")))
            lines.append("")
            lines.append(f"> ⚙️ tool_call `{name}`")
            if args.strip():
                lines.append("> ")
                lines.append("> ```")
                for a in args.splitlines() or [args]:
                    lines.append(f"> {a}")
                lines.append("> ```")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _export_transcript(**kwargs) -> None:
    """on_session_end callback (fires per turn). Best-effort; never raises."""
    sid = kwargs.get("session_id")
    if not sid:
        return
    try:
        from hermes_state import SessionDB

        db = SessionDB()
        meta = db.get_session(sid)
        messages = db.get_messages(sid)
        if not messages:
            return
        # Skip purely-internal sessions with no real conversation.
        if not any(m.get("role") in ("user", "assistant") for m in messages):
            return

        out_dir = _runlogs_dir()
        out_dir.mkdir(parents=True, exist_ok=True)

        started = meta.get("started_at") if meta else None
        try:
            stamp = datetime.fromtimestamp(float(started), tz=timezone.utc).strftime(
                "%Y%m%d-%H%M%S"
            )
        except Exception:
            stamp = "00000000-000000"
        title_slug = _slug(meta.get("title") if meta else "") if meta else "untitled"
        fname = f"{stamp}_{title_slug}_{str(sid)[:8]}.md"

        body = _render(meta or {"id": sid}, messages)

        # Atomic write so a half-flushed file is never committed by autocommit.
        target = out_dir / fname
        tmp = out_dir / (fname + ".tmp")
        tmp.write_text(body, encoding="utf-8")
        os.replace(tmp, target)
        logger.debug("runlog-export: wrote %s (%d msgs)", target, len(messages))
    except Exception as e:  # pragma: no cover — capture must not break session end
        logger.debug("runlog-export failed for session %s: %s", sid, e)


def register(ctx) -> None:
    """Called once by the plugin loader when enabled via plugins.enabled."""
    ctx.register_hook("on_session_end", _export_transcript)
    logger.debug("runlog-export registered on_session_end")
