#!/usr/bin/env python3
"""oc-reflux-reflect.py — reflux v2 每周 reflect(ADR 0021 / docs/research/oc-1n-modeling/reflux-v2-design.md)。

主脑无人值守地从副脑(CC)的对话自进化:读本周 deposit 攒下的 pending(按 [role] 分组),
在**每个角色 profile 下**跑文档化的 `AIAgent(skip_memory=False)`,让主脑用原生 skill_manage 把该角色
的学习沉淀成【该角色自己的】skill(per-role,git-backed),curator 之后 7 天治理。
记忆那半 deposit(scope=project)已做;本脚本只做 skill 自进化那半。

零 vendor patch:只 import 公开 `run_agent.AIAgent`(`skip_memory` 文档化构造参数)+ native skill_manage。
跑在 **agent 容器**(只有它能 import run_agent);经 native cron `--no-agent --script` 触发。
切 profile = 设 HERMES_HOME=该 profile 目录(hermes_cli/profiles.py:853 实证)。

模式:
  (orchestrator,默认)  读 pending → 按 role 分组 → 每 role 起一个 `--role` 子进程
                        (HERMES_HOME=profiles/<role>,无该 profile 的 role[含 general]→落 base 主脑)→ 全完成后 rotate
  --role <r> --digest-file <f>   worker:当前 HERMES_HOME(=该角色 profile)下 AIAgent(skip_memory=False).chat()
  --dry-run             只打印分组/计划,不起 AIAgent、不 rotate(离线/agent 容器可验)
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

# reflux 模块(deposit/digest/rotate)——agent 容器把 ./brain-mcp 挂到 /one-creator/brain-mcp:ro
BRAIN_MCP = os.environ.get("OC_BRAIN_MCP_DIR", "/one-creator/brain-mcp")
if BRAIN_MCP not in sys.path:
    sys.path.insert(0, BRAIN_MCP)

FRAMING = (
    "【每周 skill 自进化 · 角色:{role}】下面是本周你的操作员经 Claude Code 以 **{role}** 身份完成的"
    "高价值工作摘要。项目实质已写进项目记忆,**无需重复记**。请你只做一件事:把其中**可复用的做法/"
    "流程/踩过的坑**,用 skill_manage 沉淀成或更新**你({role})自己的 skill**(含 pitfall),供未来同类活复用。"
    "判据:只沉淀真正会改变未来做法的高价值结论;一次性的别记。**绝不更新 USER.md / 用户画像**"
    "(这是手干的活,不是操作员说的话)。做完简述你新增/更新了哪些 skill。\n\n本周摘要:\n{digest}"
)


def _import_aiagent():
    """run_agent 在 agent 容器里(Hermes 安装)。容错:若默认 sys.path 没有,试常见位置。"""
    try:
        from run_agent import AIAgent
        return AIAgent
    except ImportError:
        for cand in (os.environ.get("OC_HERMES_AGENT_DIR"),
                     "/home/hermes/.hermes/hermes-agent",
                     "/opt/hermes-agent", "/app"):
            if cand and os.path.isdir(cand):
                sys.path.insert(0, cand)
                try:
                    from run_agent import AIAgent
                    return AIAgent
                except ImportError:
                    continue
        raise


def _profiles_dir():
    base = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    return os.path.join(base, "profiles")


def _model_kwargs():
    """读当前 profile(HERMES_HOME)自己 config.yaml 的 model 块 → AIAgent 的 model 相关 kwarg。

    裸 AIAgent 构造不会自动解析 profile config(那是 CLI/gateway 的活)→ 这里替它读,让每个角色
    用**它自己配的模型**反思(如 dev=tc-code/LKEAP 省钱、architect 可配强模型),而非一刀切。
    OC_REFLUX_MODEL 若设则覆盖模型名(provider/base_url/api_key 仍用 profile 的)。读不到 config → 兜底。"""
    home = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
    kw = {}
    try:
        import yaml
        with open(os.path.join(home, "config.yaml"), encoding="utf-8") as f:
            m = ((yaml.safe_load(f) or {}).get("model")) or {}
        if m.get("default"):
            kw["model"] = m["default"]            # 模型名/别名在 model.default
        for k in ("provider", "base_url", "api_key"):
            if m.get(k):
                kw[k] = m[k]
    except Exception:  # noqa: BLE001 — config 读不到就走兜底,别让 reflect 崩
        pass
    override = os.environ.get("OC_REFLUX_MODEL")
    if override:
        kw["model"] = override
    kw.setdefault("model", "brain-model")          # 兜底:cli-proxy-api 别名(计量,非 OAuth)
    return kw


def run_worker(role, digest_file):
    """In-profile worker:HERMES_HOME 已被 orchestrator 设成该角色 profile;skill_manage 落该 profile 的 skills/。"""
    with open(digest_file, encoding="utf-8") as f:
        digest = f.read()
    AIAgent = _import_aiagent()
    agent = AIAgent(quiet_mode=True, skip_memory=False, session_id=f"oc-reflux-{role}", **_model_kwargs())
    out = agent.chat(FRAMING.format(role=role, digest=digest))
    print(json.dumps({"role": role, "ok": True, "assistant": (out or "")[:1500]}, ensure_ascii=False))


def run_orchestrator(dry_run):
    import reflux
    groups = reflux.build_digest_by_role()
    if not groups:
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
        popen_kw = {}
        try:
            owner = os.stat(target_home if os.path.isdir(target_home) else base_home)
            if os.geteuid() == 0 and owner.st_uid != 0:
                popen_kw = {"user": owner.st_uid, "group": owner.st_gid}
        except (OSError, AttributeError):
            pass
        try:
            r = subprocess.run([sys.executable, os.path.abspath(__file__),
                                "--role", role, "--digest-file", df],
                               env=env, timeout=900, **popen_kw)
            ran.append({"role": role, "rc": r.returncode, "as_uid": popen_kw.get("user", "self")})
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
