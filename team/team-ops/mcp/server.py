#!/usr/bin/env python3
"""team-ops-mcp — team-builder 的工具层(stdio MCP)。

把 team-ops 9 站流水线的节点脚本(pipeline/* + checkup)包成 **typed 工具**,
让 team-builder(Hermes profile)像调函数一样调,而不是从 prose 重构 bash。
工具描述 = team-builder 看到的「描述路由面」(Hermes 按描述让 agent 选对工具)。

设计:docs/design/team-builder-agent.md(R1)。glue-only:本服务只 wrap 既有脚本,
不重造分析/扫描引擎;脚本未装第三方件时各自降级(不死路)。

运行(profile 经 stdio 拉起):
    python3 team/team-ops/mcp/server.py
注册:team-builder profile config.yaml 的 mcp_servers 加一条 stdio command 指向本文件。
"""
import glob
import json
import os
import socket
import subprocess
import sys

from mcp.server.fastmcp import FastMCP

# repo 根:team/team-ops/mcp/server.py 往上四级。容器内 = /one-creator;宿主 = 真实 repo 根。
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PIPE = os.path.join(REPO, "team", "team-ops", "pipeline")
CHECKUP = os.path.join(REPO, "team", "team-ops", "checkup.py")

mcp = FastMCP("team-ops")


def _storage():
    if REPO not in sys.path:
        sys.path.append(REPO)
    import storage
    return storage if storage.configured() else None


def _squad_path(slug):
    storage = _storage()
    if storage is not None:
        storage.require_activation(storage.OC_CORE_SCOPE)
        return os.fspath(storage.location("project.squad", project=slug).path)
    home = _hermes_home()
    return os.path.join(home, "projects", slug, "squad.yaml") if home else None


def _run(cmd, timeout=90):
    """跑一个脚本,返回结构化结果。stdout 若是 JSON 则解析进 data,否则放 text。
    永不抛:失败也返回 {ok:false,...},让 agent 拿到清晰反馈而非异常。"""
    try:
        p = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "cmd": cmd, "timeout_s": timeout}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": str(e), "cmd": cmd}
    out = (p.stdout or "").strip()
    res = {"ok": p.returncode == 0, "exit_code": p.returncode}
    if p.stderr and p.stderr.strip():
        res["stderr_tail"] = p.stderr.strip()[-600:]
    try:
        res["data"] = json.loads(out)
    except (ValueError, TypeError):
        res["text"] = out
    return res


@mcp.tool()
def team_discover(kind: str, query: str) -> dict:
    """搜外部生态,发现可复用的能力(发现≠安装)。

    kind: 要找哪类资源 —— "skill"(技能,经 OpenAgentSkill 排序+安全门 + awesome-list)
          / "mcp"(官方 MCP Registry server)/ "plugin"(plugin marketplace)
          / "profile"(现成 subagent/agent 定义)。
    query: 关键词或一句"要干的活"(如 "scrape website")。
    返回:候选列表(skill 模式带 match 分/安全门/权限提示)。命中后走 team_vet → team_write 入库。
    """
    if kind not in {"skill", "mcp", "plugin", "profile"}:
        return {"ok": False, "error": f"kind 必须是 skill/mcp/plugin/profile,收到 {kind!r}"}
    return _run(["python3", os.path.join(PIPE, "discover", "discover.py"), kind, query])


@mcp.tool()
def team_evaluate(repo: str) -> dict:
    """评估一个开源项目的健康度,喂"复用 vs 自写"决策门。

    repo: "owner/name" 形式的 GitHub repo(如 "unclecode/crawl4ai")。
    返回:{license, stars, forks, open_issues, desc}(打 deps.dev,免 key)。
    注:OpenSSF 安全分此端点不给,要分需另跑 Scorecard CLI。
    """
    return _run(["python3", os.path.join(PIPE, "evaluate", "health.py"), repo])


@mcp.tool()
def team_vet(target: str, kind: str = "skill") -> dict:
    """第三方安全 vet:装进队伍前扫一遍(注入/凭证外发/secret)。

    target: 已下载到本地的候选目录路径。
    kind: "skill" 或 "mcp"(决定用哪个专扫)。
    返回:findings + 门结论。扫描器未装时降级为安装提示(非死路);有 findings = HITL 门。
    第三方=不可信代码,装本身仍是创始人 HITL。
    """
    return _run(["bash", os.path.join(PIPE, "vet", "vet.sh"), target, "--kind", kind])


@mcp.tool()
def team_checkup(mode: str = "resource") -> dict:
    """团队体检(横切治理):查结构债,出"该治理什么"报告。

        mode: "resource"(孤儿/缺描述/重复描述/scope 膨胀,静态、零 LLM、最快)
              / "roster"(26 次 LLM 路由快测,需 cli-proxy)
            / "roster-full"(624 次 LLM 完整稳定混淆评测,昂贵、显式使用)
          / "usage"(对 kanban board 聚合派工量/0 派工角色,需 board)。
    据报告走 methodology/STEWARDSHIP.md 的加/改/合/下线纪律。
    """
    if mode == "resource":
        return _run(["python3", CHECKUP], timeout=120)
    if mode == "roster":
        return _run(["python3", CHECKUP, "--routing"], timeout=180)
    if mode == "roster-full":
        return _run(["python3", CHECKUP, "--full-routing"], timeout=900)
    if mode == "usage":
        return _run(["python3", CHECKUP, "--usage"], timeout=120)
    return {"ok": False, "error": f"mode 必须是 resource/roster/roster-full/usage,收到 {mode!r}"}


@mcp.tool()
def team_roster_read(what: str = "roster", slug: str = "") -> dict:
    """读当前团队真相源(回答团队现状前必读,绝不凭印象)。

    what: "roster"(角色+描述+绑定)/ "resources"(装备登记)/ "squad"(某项目启用子集,需 slug)。
    slug: what="squad" 时的项目 slug。
    返回:对应真相源文件内容。
    """
    if what == "roster":
        path = os.path.join(REPO, "team", "core", "roster.yaml")
    elif what == "resources":
        path = os.path.join(REPO, "capability", "core", "catalog.yaml")
        if not os.path.isfile(path):
            path = os.path.join(REPO, "team", "core", "resources.yaml")
    elif what == "squad":
        if not slug:
            return {"ok": False, "error": "what=squad 需传 slug"}
        path = _squad_path(slug)
        if not path:
            return {"ok": False, "error": "找不到 squad authority"}
    else:
        return {"ok": False, "error": f"what 必须是 roster/resources/squad,收到 {what!r}"}
    if not os.path.isfile(path):
        return {"ok": False, "error": f"不存在: {path}"}
    rel = os.path.relpath(path, REPO) if path.startswith(REPO) else path
    with open(path, encoding="utf-8") as f:
        return {"ok": True, "path": rel, "content": f.read()}


@mcp.tool()
def team_apply(message: str, deploy_only: bool = False, install_args: str = "") -> dict:
    """落地动作:把 team/ 真相源的改动 path-scoped 本地提交 + 脑侧部署(立即生效)。

    message: commit message(deploy_only=True 时忽略)。
    deploy_only: 不提交,只重新部署(gen-profiles → install-team)。
    install_args: install-team 额外参数(如 "--all")。
    返回:commit short-sha + 部署结果。⚠️ git push 主干不在此(容器无 push 凭证,只能在宿主做);
    调本工具前若涉及不可逆/对外动作,先给创始人方案 + diff,YES 才调。
    """
    cmd = ["bash", os.path.join(PIPE, "apply", "apply.sh")]
    cmd += ["--deploy-only"] if deploy_only else [message]
    if install_args.strip():
        cmd += install_args.split()
    return _run(cmd, timeout=300)


def _probe_hand(eng):
    """探一个引擎/手的在线状态(§8.1,best-effort,绝不抛)。
    status≠active → planned;self → online;tcp → 端口可达;local-config → 凭证在=configured。"""
    if eng.get("status") != "active":
        return "planned"
    probe = (eng.get("card") or {}).get("probe") or {}
    kind = probe.get("kind")
    if kind == "self":
        return "online"
    if kind == "tcp":
        target = os.path.expandvars(probe.get("target", ""))
        host, _, port = target.rpartition(":")
        if not host or not port.isdigit():
            return "unprobed"
        try:
            socket.create_connection((host, int(port)), timeout=2).close()
            return "online"
        except OSError:
            return "offline"
    if kind == "local-config":
        cands = glob.glob("/home/*/.hermes/claude-code/.claude.json") + glob.glob("/home/*/.hermes/claude-code/.credentials.json")
        return "configured" if any(os.path.isfile(c) for c in cands) else "unprobed"
    return "unprobed"


@mcp.tool()
def team_hands() -> dict:
    """列出现在接入的 L2 执行手(+ hand:none 脑 worker)+ 各自能力卡 + 在线状态(§8.1)。

    派活/选手前调:据此把活派到对的手 —— coding/多文件→CC · Windows 桌面→Codex · 纯脑咨询治理→Hermes。
    数据源:team/bridge/hands.yaml 的能力卡(strengths/constraints/seat/when_to_use)+ 现场探活。
    status:online(在线)/configured(配好但未真探)/offline/planned(未真接)/unprobed。
    """
    try:
        import yaml
        with open(os.path.join(REPO, "team", "core", "hands.yaml"), encoding="utf-8") as f:
            engines = (yaml.safe_load(f) or {}).get("hands") or {}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"读 hands.yaml 失败: {e}"}
    hands = [{"name": n, "status": _probe_hand(e), "card": e.get("card") or {}} for n, e in engines.items()]
    return {"ok": True, "hands": hands}


def _hermes_home():
    storage = _storage()
    if storage is not None:
        return os.fspath(storage.provider_home("hermes").path)
    h = os.environ.get("HERMES_HOME")
    if h and os.path.isdir(os.path.join(h, "projects")):
        return h
    for c in glob.glob("/home/*/.hermes"):
        if os.path.isdir(os.path.join(c, "projects")):
            return c
    return None


@mcp.tool()
def team_project_context(slug: str) -> dict:
    """聊某个具体项目的 team 建设时先调:拿该项目的 live 实况,据此给项目特定判断(§8.1)。

    slug: 项目 slug(= board 名)。返回**脑侧聚合的原料**(不替你算缺口 —— 缺口你据此自己判断):
    - squad:    该项目启用了哪些角色/装备(projects/<slug>/squad.yaml)
    - identity: 项目画像(可选 about.yaml + 项目 memory 近期决策尾段)
    - board:    看板各状态卡数(kanban/boards/<slug>/kanban.db;无专属板=null)
    用法:回答"X 项目团队缺什么/谁来干"前先调,据 squad+identity+board 判断该项目真正缺的能力。
    """
    if not slug:
        return {"ok": False, "error": "需传 slug"}
    storage = _storage()
    hh = _hermes_home()
    if not hh:
        return {"ok": False, "error": "找不到 Hermes provider home"}
    pdir = (os.fspath(storage.container_path("project.registry", project=slug))
            if storage is not None else os.path.join(hh, "projects", slug))
    out = {"ok": True, "slug": slug}
    # squad
    try:
        import yaml
        sp = _squad_path(slug)
        out["squad"] = yaml.safe_load(open(sp, encoding="utf-8")) if os.path.isfile(sp) else None
    except Exception as e:  # noqa: BLE001
        out["squad"] = {"error": str(e)}
    # identity = 可选 about.yaml(人工策展)+ 项目 memory 近期尾段(reflux 沉淀)
    identity = {}
    ap = (os.fspath(storage.location("project.about", project=slug).path)
          if storage is not None else os.path.join(pdir, "about.yaml"))
    if os.path.isfile(ap):
        try:
            import yaml
            identity["about"] = yaml.safe_load(open(ap, encoding="utf-8"))
        except Exception:  # noqa: BLE001
            pass
    mp = (os.path.join(os.fspath(storage.location(
        "project.memory", project=slug).path), "memory.md")
          if storage is not None else os.path.join(pdir, "memory.md"))
    if os.path.isfile(mp):
        identity["memory_tail"] = open(mp, encoding="utf-8").read()[-2000:]
    out["identity"] = identity or None
    # board:每 slug 独立 kanban.db,只读聚合各状态卡数
    bdb = os.path.join(hh, "kanban", "boards", slug, "kanban.db")
    if os.path.isfile(bdb):
        try:
            import sqlite3
            con = sqlite3.connect(f"file:{bdb}?mode=ro", uri=True, timeout=3)
            out["board"] = dict(con.execute("select status, count(*) from tasks group by status").fetchall())
            con.close()
        except Exception as e:  # noqa: BLE001
            out["board"] = {"error": str(e)}
    else:
        out["board"] = None
    return out


if __name__ == "__main__":
    mcp.run()
