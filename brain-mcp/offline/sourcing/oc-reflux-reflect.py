#!/usr/bin/env python3
"""oc-reflux-reflect.py — reflux v2 每周 reflect(ADR 0021 / docs/research/oc-1n-modeling/reflux-v2-design.md)。

主脑无人值守地从副脑(CC)的对话自进化:读本周 deposit 攒下的 pending(按 [role] 分组),
在**每个角色 profile 下**经【公开 CLI】`hermes chat -q -Q` 跑,让主脑用原生 skill_manage 把该角色
的学习沉淀成【该角色自己的】skill(per-role,git-backed),curator 之后 7 天治理。
记忆那半 deposit(scope=project)已做;本脚本只做 skill 自进化那半。

ADR 0033 步②:从 `run_agent.AIAgent`(内部符号 + `_model_kwargs` hack)转成**公开 CLI** `hermes chat`
—— CLI 自己解析 profile config(model 等),零 `run_agent` import、零 hack。memory 默认开(=skip_memory=False)。
跑在 **agent 容器**(有 hermes bin);经 native cron `--no-agent --script` 触发。
切 profile = 设 HERMES_HOME=该 profile 目录(hermes_cli/profiles.py:853 实证)→ CLI 在该 home 下解析角色配置。

模式:
  (orchestrator,默认)  读 pending → 按 role 分组 → 每 role 起一个 `--role` 子进程
                        (HERMES_HOME=profiles/<role>,无该 profile 的 role[含 general]→落 base 主脑)→ 全完成后 rotate
  --role <r> --digest-file <f>   worker:当前 HERMES_HOME(=该角色 profile)下跑 `hermes chat -q -Q`
  --dry-run             只打印分组/计划,不起 hermes、不 rotate(离线/agent 容器可验)
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time

# 位置鲁棒:本文件两处运行 —— ① in-repo `brain-mcp/bridge/sourcing/`(向上找含 _paths.py+server.py 的根)
# ② 部署到 `hermes-home/scripts/`(扁平,找不到 → 回退容器内挂载的 /one-creator/brain-mcp)。env 最高优先。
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
import _paths  # noqa: F401,E402 — brain-mcp 全子目录入 sys.path(import reflux/memory_tools 等解析)
# oc_paths(OC 母项目台账规范路径,单一真相源)住 team/materialize/model;repo = BRAIN_MCP 上一级。
_TEAM = os.path.join(os.path.dirname(BRAIN_MCP), "team")   # ADR 0055:走 materialize 公共门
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
    """In-profile worker:HERMES_HOME 已被 orchestrator 设成该角色 profile → 经【公开 CLI】
    `hermes chat -q -Q` 在该 profile 下跑(ADR 0033 步②:不再 import run_agent.AIAgent)。
    CLI **自己解析 profile config**(model/provider 等)→ 免掉旧 `_model_kwargs` hack;memory 默认开
    (skip_memory=False 等价 = chat 默认行为),skill_manage 落该 profile 的 skills/。"""
    with open(digest_file, encoding="utf-8") as f:
        digest = f.read()
    # profile 经继承的 HERMES_HOME 选定;model 由 CLI 从 profile config.yaml 自解析。
    # OC_REFLUX_MODEL 覆盖 → -m;OC_REFLUX_MAX_TURNS 控工具轮数。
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


# ── 候选台账(webui promote 红点 + gen-portal-view 枚举的数据源)──────────────────────────
# reflect 跑完 diff skills 目录 → 新建/改动的 skill = 候选,记进全局 hermes-home/.oc-candidates.json
# (role/skill/path/learned_at/note)。门户读它出红点;promote-learned.py 搬运后由 gen-portal 重算消失。
# ★最小标记:只为"能枚举候选"存在,不是重的 provenance 系统。


def _skill_files(skills_dir):
    """skills 树快照 {SKILL.md 路径: 内容哈希}。
    ★必须内容哈希不能 mtime:worker(hermes chat)启动会把 bundled skills 同步进 profile、
    刷全体 mtime → mtime diff 把 ~80 个自带 skill 全误报成"本轮学到的候选"(2026-07-02 live
    实测污染 327 条台账)。内容不变哈希不变,bundled 同步天然免疫。"""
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
    """读 `<skills>/.bundled_manifest`(引擎 bundled 同步清单,`name:hash` 行式)→ name 集合。
    manifest key == SKILL.md frontmatter 的 name(≠目录名,如 audiocraft/ 的 name 是
    audiocraft-audio-generation,live 实证)。用于把首次 bundled 同步"新出现"的自带 skill
    挡在候选之外(内容哈希 diff 挡不住"新文件出现"这种情况)。"""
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
    """SKILL.md → frontmatter 的 name(拿不到 → None)。"""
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
    """把本轮新建/改动的 skill 记进候选台账(按 role+skill 去重)。
    台账落 OC 母项目 home(projects/one-creator/);path 字段仍相对 hermes-home 根(skill 文件在根下)。"""
    led = oc_paths.oc_ledger(base_home, ".oc-candidates.json", ensure_dir=True)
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
        api.usage.record(skill, kind="skill_candidate", hand=role)   # 漏斗③(ADR 0056;record 自身 fail-safe)
    try:
        with open(led, "w", encoding="utf-8") as f:
            json.dump(list(existing.values()), f, ensure_ascii=False, indent=1)
        if owner is not None and os.geteuid() == 0:
            os.chown(led, owner.st_uid, owner.st_gid)
    except OSError:
        pass
    return recorded


def _record_team_drafts(role, changed_paths, note):
    """Line-B-lite 新出口:reflect 产出的 skill 直接进入 team_resource_draft。

    旧 `.oc-candidates.json` 仍保留一段时间供旧 portal/promote 路径兼容;新 `/next` 和
    cockpit review 队列读这里,避免每周 reflect 继续停在 legacy 台账。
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
            effect="批准后进入 team/core/skills 与 capability/core/catalog.yaml,成为受治理的团队能力。",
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
    """best-effort 重生成 portal.json(候选变了 → webui 红点刷新)。ADR 0055:经门,门自解析 materialize 位置。"""
    try:
        api.render_portal()
    except Exception:  # noqa: BLE001
        pass


def run_orchestrator(dry_run):
    import reflux
    groups = reflux.build_digest_by_role()
    if not groups:
        # 空队列也是一次健康的 run(ADR 0056:心跳靠 reflect_run 事件年龄判环活死,skip ≠ 断)
        if not dry_run:
            api.usage.record("weekly-reflect", kind="reflect_run", outcome="ok")
        print(json.dumps({"skipped": "no pending reflections — nothing to reflect"}, ensure_ascii=False))
        return
    pdir = _profiles_dir()
    base_home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    plan, ran = [], []
    for role, digest in groups.items():
        profile_home = os.path.join(pdir, role)
        # role 有自己 profile → 落该 profile;否则(含 'general')→ 落 base 主脑 home
        target_home = profile_home if os.path.isdir(profile_home) else base_home
        plan.append({"role": role, "target_home": target_home,
                     "own_profile": os.path.isdir(profile_home),
                     "lines": digest.count("\n") + 1})
        if dry_run:
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as tf:
            tf.write(digest)
            df = tf.name
        os.chmod(df, 0o644)  # worker 可能降权到 hermes-home owner → 让它读得到 digest
        env = {**os.environ, "HERMES_HOME": target_home, "HERMES_PROFILE": role}
        # ★UID:agent 容器跑 root,但 hermes-home 属主是 host 对齐用户(如 1003)。worker 写 skill/memory
        # 必须以该 UID 落盘,否则 root 属主文件 = 全栈 1003 读不了 + git-backup 不一致 = 破坏可移植。
        # root 才能 setuid;非 root(如离线测试)就按当前用户跑。
        popen_kw, owner = {}, None
        try:
            owner = os.stat(target_home if os.path.isdir(target_home) else base_home)
            if os.geteuid() == 0 and owner.st_uid != 0:
                popen_kw = {"user": owner.st_uid, "group": owner.st_gid}
        except (OSError, AttributeError):
            pass
        # diff skills 前后快照 → 记候选(给 webui promote 红点)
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
    # 全部角色处理完 → 归档 pending,下周从干净开始(可回滚不删)
    rotated = reflux._rotate_pending()
    if any(e.get("candidates") for e in ran):   # 有新候选 → 刷新 portal.json(webui 红点)
        _regen_portal()
    # 漏斗②(ADR 0056):本次 reflect 的成败入账(任一角色 rc!=0/timeout → error;失败不计入聚合但心跳可见)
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
