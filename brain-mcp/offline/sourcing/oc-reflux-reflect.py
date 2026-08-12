#!/usr/bin/env python3
"""oc-reflux-reflect.py: a weekly reflect pass for the reflux v2 loop.

A resident provider periodically consumes each hand's pending
back-flowed learning for the week, grouped by role, and runs it under
each role's own profile through the public chat CLI, letting that
provider hand use its own native skill-management capability to
distill that role's learning into a skill belonging to that role alone
— per-role, git-backed, with a curator governance pass seven days later.
The memory half of this loop (project-scoped deposits) is already
implemented; this script handles the skill self-evolution half only.

Switched from an internal agent construction path (an internal symbol
plus a model-kwargs hack) to the public chat CLI instead — the CLI
resolves a profile's own config (model and so on) itself, needing zero
internal import and zero hack. Memory writes stay on by default. Runs
inside an agent container with the CLI binary present; triggered by a
native cron entry running as a plain script with no agent wrapper.
Switching profile means setting the home-directory environment variable
to that profile's own directory, verified against the real profile-
resolution code — the CLI resolves that role's config under whichever
home directory is set.

Modes:
  orchestrator (default): reads pending items, groups by role, starts
    one role-scoped subprocess per role (pointed at that role's own
    profile directory; a role with no profile of its own, including a
    general role, falls back to the base brain's home directory), then
    rotates once every role has finished.
  --role <r> --digest-file <f>: a worker, running hermes chat -q -Q
    under whichever home directory is currently set (that role's own
    profile).
  --dry-run: prints only the grouping and plan, never starting hermes
    or rotating — verifiable offline or inside the agent container.

"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

# location-robust: this file runs from two places — inside the repo
# (walking upward to find the root containing both a paths module and a
# server entry point), or deployed flat into a provider home's scripts
# directory (falling back to a read-only source mount if not found
# there). An environment variable override takes priority over both
_OWN = os.path.dirname(os.path.abspath(__file__))


def _find_brain_root(start):
    d = start
    for _ in range(5):
        if os.path.isfile(os.path.join(d, "_paths.py")) and os.path.isfile(os.path.join(d, "server.py")):
            return d
        d = os.path.dirname(d)
    return None


BRAIN_MCP = (os.environ.get("OC_BRAIN_MCP_DIR")
             or _find_brain_root(_OWN)
             or "/one-creator/brain-mcp")
if BRAIN_MCP not in sys.path:
    sys.path.insert(0, BRAIN_MCP)
import _paths  # noqa: F401,E402 — adds every brain-mcp subdirectory
# to the import path, so importing reflux, memory_tools, and similar
# modules resolves correctly
# the OC parent project's canonical path module, the single source of
# truth for standard paths, lives under team/materialize/model; the
# repo root is brain-mcp's own parent directory
_TEAM = os.path.join(os.path.dirname(BRAIN_MCP), "team")   # goes through
# the shared materialize gate
if _TEAM not in sys.path:
    sys.path.insert(0, _TEAM)
from materialize import api  # noqa: E402
oc_paths = api.paths

FRAMING = (
    "【每周 skill 自进化 · 角色:{role}】下面是本周你的操作员经 Claude Code 以 **{role}** 身份完成的"
    "高价值工作摘要。项目实质已写进项目记忆,**无需重复记**。请你只做一件事:只把其中"
    "**可执行、可复用的做法/流程/踩过的坑**用 skill_manage 沉淀成或更新**你({role})自己的 skill**"
    "(含 pitfall),供未来同类活复用。项目事实、当前状态、会议结论、工具文档、长文资料不要炼成 skill;"
    "它们应留在 project memory / project docs / resource。判据:只沉淀真正会改变未来做法的 procedural 结论。"
    "一次性的别记。**绝不更新 USER.md / 用户画像**"
    "(这是手干的活,不是操作员说的话)。做完简述你新增/更新了哪些 skill。\n\n本周摘要:\n{digest}"
)


def _profiles_dir():
    base = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    return os.path.join(base, "profiles")


def run_worker(role, digest_file):
    """An in-profile worker: the orchestrator has already pointed the home
    directory at this role's own profile, so this runs through the
    public chat CLI under that profile — no longer importing the
    internal agent class. The CLI resolves that profile's own config
    (model, provider, and so on) itself, eliminating the old model-
    kwargs hack; memory writes stay on by default (equivalent to the
    chat command's own default behavior), and skill management writes
    into that profile's own skills directory."""
    with open(digest_file, encoding="utf-8") as f:
        digest = f.read()
    # the profile is selected through the inherited home-directory
    # environment variable; the CLI resolves the model itself from that
    # profile's own config file. An override environment variable maps
    # to the model flag; a separate variable controls the tool-turn cap
    cmd = ["hermes", "chat", "-q", FRAMING.format(role=role, digest=digest),
           "-Q", "--max-turns", str(int(os.environ.get("OC_REFLUX_MAX_TURNS", "12")))]
    if os.environ.get("OC_REFLUX_MODEL"):
        cmd += ["-m", os.environ["OC_REFLUX_MODEL"]]
    r = subprocess.run(cmd, capture_output=True, text=True,
                       timeout=int(os.environ.get("OC_REFLUX_TIMEOUT", "600")))
    ok = r.returncode == 0
    payload = {"role": role, "ok": ok, "assistant": (r.stdout or "")[:1500]}
    if not ok:
        payload["error"] = (r.stderr or "")[-400:]
    print(json.dumps(payload, ensure_ascii=False))


# the candidate ledger — the data source behind the webui's promote
# notification badge and a portal-view listing
# after a reflect pass, the provider's own skills directory is diffed
# before and after — a new or changed skill becomes a candidate; its
# metadata is written into a storage ledger (role, skill, path, learned
# time, note), never stuffing business bookkeeping back into the
# provider's own home directory. A minimal marker, existing only to make
# candidates enumerable — not a heavyweight provenance system


def _skill_files(skills_dir):
    """A snapshot of the skills tree, mapping each skill file's path to a
    content hash.

    Must be a content hash, never a modification time: starting the
    worker syncs bundled skills into the profile, touching every file's
    modification time — a timestamp-based diff would misreport roughly
    80 built-in skills as "learned this round" every single time. This
    actually happened once in production, polluting 327 ledger entries
    in a single incident. Unchanged content means an unchanged hash, so
    a bundled sync is naturally immune to this.
    """
    import hashlib
    snap = {}
    for root, _d, files in os.walk(skills_dir):
        if "SKILL.md" in files:
            p = os.path.join(root, "SKILL.md")
            try:
                with open(p, "rb") as f:
                    snap[p] = hashlib.sha1(f.read()).hexdigest()
            except OSError:
                pass
    return snap


def _bundled_names(skills_dir):
    """Reads a bundled-sync manifest file — the engine's own record of
    synced built-in skills, one name-hash pair per line — into a set of
    names.

    A manifest key matches a skill file's own frontmatter name, not its
    directory name — verified in production that these can differ.
    Used to keep a built-in skill appearing for the first time during a
    bundled sync out of the candidate set, since a content-hash diff
    alone can't catch the case of a brand-new file simply appearing.
    """
    names = set()
    m = os.path.join(skills_dir, ".bundled_manifest")
    try:
        with open(m, encoding="utf-8") as f:
            for line in f:
                if ":" in line:
                    names.add(line.split(":", 1)[0].strip())
    except OSError:
        pass
    return names


def _frontmatter_name(skill_md_path):
    """Extracts a skill file's frontmatter name; returns None if it can't
be read."""
    try:
        head = open(skill_md_path, encoding="utf-8").read(600)
    except OSError:
        return None
    if head.startswith("---"):
        for line in head.splitlines()[1:12]:
            if line.strip() == "---":
                break
            if line.startswith("name:"):
                return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def _frontmatter_field(skill_md_path, field):
    try:
        head = open(skill_md_path, encoding="utf-8").read(1200)
    except OSError:
        return None
    if head.startswith("---"):
        prefix = field + ":"
        for line in head.splitlines()[1:24]:
            if line.strip() == "---":
                break
            if line.startswith(prefix):
                return line.split(":", 1)[1].strip().strip('"').strip("'")
    return None


def _record_candidates(base_home, role, changed_paths, note, owner):
    """Records this round's new or changed skills into the candidate ledger,
    deduplicated by role and skill.

    Addressed through the storage ledger; path only ever describes a
    skill's relative location inside the provider's own home directory.
    """
    led = oc_paths.oc_ledger(".oc-candidates.json", ensure_dir=True)
    data = []
    if os.path.isfile(led):
        try:
            data = json.load(open(led, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = []
    if not isinstance(data, list):
        data = []
    existing = {(e.get("role"), e.get("skill")): e for e in data if isinstance(e, dict)}
    learned_at = time.strftime("%Y-%m-%d", time.localtime())
    recorded = []
    for p in changed_paths:
        skill_dir = os.path.dirname(p)
        skill = os.path.basename(skill_dir)
        existing[(role, skill)] = {"role": role, "skill": skill,
                                   "path": os.path.relpath(skill_dir, base_home),
                                   "learned_at": learned_at, "note": (note or "")[:160]}
        recorded.append(skill)
        api.usage.record(skill, kind="skill_candidate", hand=role)   # funnel stage
        # three; the recording call itself is fail-safe
    try:
        with open(led, "w", encoding="utf-8") as f:
            json.dump(list(existing.values()), f, ensure_ascii=False, indent=1)
        if owner is not None and os.geteuid() == 0:
            os.chown(led, owner.st_uid, owner.st_gid)
    except OSError:
        pass
    return recorded


def _record_team_drafts(role, changed_paths, note):
    """A newer exit path: skills produced by reflect land directly in the
    team resource draft queue.

    An older candidates file is kept around for a while for backward
    compatibility with the old portal and promote paths; the newer
    review flow and the cockpit's own review queue both read from here
    instead, so the weekly reflect pass isn't permanently stuck feeding
    only the legacy ledger.
    """
    try:
        import team_drafts
    except Exception as e:  # noqa: BLE001
        return [{"error": f"team_drafts unavailable:{e}"}]

    out = []
    for p in changed_paths:
        name = _frontmatter_name(p) or os.path.basename(os.path.dirname(p))
        try:
            content = open(p, encoding="utf-8").read()
        except OSError as e:
            out.append({"skill": name, "error": str(e)})
            continue
        desc = _frontmatter_field(p, "description") or (note or f"Line-B reflect candidate: {name}")[:120]
        res = team_drafts.create_draft(
            "skill_candidate",
            f"Line-B 候选 skill: {name}",
            (note or "Line-B reflux reflect 从项目 memory 中提炼出的 procedural 经验。")[:500],
            effect="批准后进入 team/core/skills 与 team/core/catalog.yaml,成为受治理的团队能力。",
            name=name,
            skill_content=content,
            description=desc,
            role=role,
            hand="*",
            project_scope="*",
            division="engineering",
            source="reflux_reflect",
            created_by="hermes",
            project="one-creator",
        )
        out.append({"skill": name, "draft_id": (res.get("draft") or {}).get("draft_id"),
                    "ok": bool(res.get("ok")), **({"error": res.get("error")} if res.get("error") else {})})
    return out


def _regen_portal():
    """Best-effort regeneration of the portal JSON file, so the webui's
notification badge refreshes once candidates change. Goes through the
shared gate, which resolves the materialize location itself."""
    try:
        api.render_portal()
    except Exception:  # noqa: BLE001
        pass


def run_orchestrator(dry_run):
    import reflux
    groups = reflux.build_digest_by_role()
    if not groups:
        # an empty queue still counts as a healthy run — a heartbeat
        # judges the loop alive or dead by how recent its own reflect-
        # run event is, and skipping is not the same as broken
        if not dry_run:
            api.usage.record("weekly-reflect", kind="reflect_run", outcome="ok")
        print(json.dumps({"skipped": "no pending reflections — nothing to reflect"}, ensure_ascii=False))
        return
    pdir = _profiles_dir()
    base_home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    plan, ran = [], []
    for role, digest in groups.items():
        profile_home = os.path.join(pdir, role)
        # a role with its own profile lands there; otherwise, including
        # a general role, it falls back to the base brain's own home
        # directory
        target_home = profile_home if os.path.isdir(profile_home) else base_home
        plan.append({"role": role, "target_home": target_home,
                     "own_profile": os.path.isdir(profile_home),
                     "lines": digest.count("\n") + 1})
        if dry_run:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
            tf.write(digest)
            df = tf.name
        os.chmod(df, 0o644)  # the worker may drop privileges to the
        # provider home's own owner, so this ensures it can still read
        # the digest file
        env = {**os.environ, "HERMES_HOME": target_home, "HERMES_PROFILE": role}
        # on UID handling: the agent container runs as root, while the
        # provider home directory is owned by a host-aligned user
        # instead. A worker writing a skill or memory must write as that
        # owning user, otherwise the resulting root-owned files become
        # unreadable by the rest of the stack running as that user, and
        # a git-backed backup ends up inconsistent — breaking
        # portability. Only root can change to another user id; a non-
        # root context, such as an offline test, simply runs as whatever
        # user it already is
        popen_kw, owner = {}, None
        try:
            owner = os.stat(target_home if os.path.isdir(target_home) else base_home)
            if os.geteuid() == 0 and owner.st_uid != 0:
                popen_kw = {"user": owner.st_uid, "group": owner.st_gid}
        except (OSError, AttributeError):
            pass
        # diffs the before/after skills snapshot, recording candidates
        # for the webui's promote notification badge
        skills_dir = os.path.join(target_home, "skills")
        before = _skill_files(skills_dir)
        try:
            r = subprocess.run([sys.executable, os.path.abspath(__file__),
                                "--role", role, "--digest-file", df],
                               env=env, timeout=900, **popen_kw)
            entry = {"role": role, "rc": r.returncode, "as_uid": popen_kw.get("user", "self")}
            bundled = _bundled_names(skills_dir)
            changed = [p for p, m in _skill_files(skills_dir).items()
                       if before.get(p) != m and _frontmatter_name(p) not in bundled]
            if changed:
                note = (digest.strip().splitlines() or [""])[0]
                entry["candidates"] = _record_candidates(base_home, role, changed, note, owner)
                entry["drafts"] = _record_team_drafts(role, changed, note)
            ran.append(entry)
        except subprocess.TimeoutExpired:
            ran.append({"role": role, "rc": "timeout"})
        finally:
            try:
                os.unlink(df)
            except OSError:
                pass
    if dry_run:
        print(json.dumps({"dry_run": True, "plan": plan}, ensure_ascii=False, indent=2))
        return
    # once every role has been processed, pending is archived so next
    # week starts clean — archived, not deleted, so it stays reversible
    rotated = reflux._rotate_pending()
    if any(e.get("candidates") for e in ran):   # any new candidate
    # triggers a portal.json refresh for the webui's notification badge
        _regen_portal()
    # funnel stage two: this reflect run's own success or failure gets
    # recorded — any role returning a nonzero exit code or timing out
    # counts as an error; a failure isn't folded into the aggregate but
    # stays visible to the heartbeat
    all_ok = all(e.get("rc") == 0 for e in ran)
    api.usage.record("weekly-reflect", kind="reflect_run", outcome="ok" if all_ok else "error")
    print(json.dumps({"ok": True, "ran": ran, "rotated_to": rotated}, ensure_ascii=False))


def main(argv):
    ap = argparse.ArgumentParser(description="reflux v2 weekly reflect (ADR 0021)")
    ap.add_argument("--role", default=None)
    ap.add_argument("--digest-file", default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.role and a.digest_file:
        run_worker(a.role, a.digest_file)
    else:
        run_orchestrator(a.dry_run)


if __name__ == "__main__":
    main(sys.argv[1:])
