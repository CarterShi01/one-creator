"""brain-mcp · projects registry — hub 侧每项目之家(身份 + 项目维度记忆的归属)。

方案 A / ADR 0004+0005 的落地。每个项目 = `hermes-home/projects/<slug>/`:
  · project.yaml  — 身份记录(slug=board、local_workdir 本地句柄、remote 标志、git_remote)
                    项目侧只留 .oc/project 一行 slug 锚;身份中心化在此。
  · memory.md     — 项目维度记忆(由 memory_tools 读写)。

它是【全集】注册表:本地 + 远程项目都在。webui workspace 列表是【本地子集】
(有 local_workdir 句柄、本机能 cd 进去的那些)。整个 projects/ 随 hermes-home
版本控制、备份到 one-creator-notebook(私有)→ 中心化、可查、版本化、零隐私代价。

依赖极薄(只 stdlib),离线可测:project.py 导入它做"目录→slug 反查",
所以这里【不硬依赖 pyyaml】,用扁平 yaml 子集自解析(project.yaml 是平 k:v)。

两个维度别混(原生只有这俩 + 它):
  · profile 维度:MEMORY.md/USER.md(原生,学习型,profile 的 HERMES_HOME)
  · 项目静态上下文:AGENTS.md/.hermes.md/CLAUDE.md(原生 build_context_files_prompt 从 cwd 读,留在 repo)
  · 项目维度记忆:projects/<slug>/memory.md(本模块,中心化,脑经 brain-mcp 读)— 原生缺,这里补
"""
import os

# project.yaml 的字段(扁平 k:v,顺序即写出顺序)
_FIELDS = ("slug", "board", "local_workdir", "substrate", "remote", "git_remote", "remote_host", "note")


def derive_substrate(workdir):
    """从事实推导项目底座档位(ADR 0061 ⑨,声明=推导结果,漂移由 doctor 抓):
      t0 = 裸目录(无 .git;文档退役/回滚无保障) · t1 = 本地 git · t2 = git + remote(跨机可达)。
    workdir 缺/本机不可达 → None(未知;远程项目本机无句柄,按 remote/git_remote 字段另判)。
    优先 git CLI(准确,含 worktree);无 git 二进制时 stdlib 回退。"""
    import subprocess
    wd = _norm(workdir)
    if not wd or not os.path.isdir(wd):
        return None
    try:
        r = subprocess.run(["git", "-C", wd, "rev-parse", "--git-dir"],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            return "t0"
        r2 = subprocess.run(["git", "-C", wd, "remote"],
                            capture_output=True, text=True, timeout=10)
        return "t2" if (r2.returncode == 0 and r2.stdout.strip()) else "t1"
    except (OSError, subprocess.TimeoutExpired):
        # stdlib 回退:.git 目录读 config 找 [remote;.git 文件(linked worktree)保守 t1
        g = os.path.join(wd, ".git")
        if not os.path.exists(g):
            return "t0"
        cfg = os.path.join(g, "config")
        try:
            if os.path.isfile(cfg) and "[remote " in open(cfg, encoding="utf-8", errors="ignore").read():
                return "t2"
        except OSError:
            pass
        return "t1"


def root():
    """projects 注册表根 = hermes-home/projects/(memories/ 的同级,不在其下)。"""
    base = os.environ.get("OC_PROJECTS_ROOT")
    if not base:
        hh = os.environ.get("HERMES_HOME")
        base = (hh.rstrip("/") + "/projects") if hh else \
            "~/workspace/one-creator/hermes-home/projects"
    return os.path.abspath(os.path.expanduser(base))


def project_dir(slug):
    return os.path.join(root(), slug)


def yaml_path(slug):
    return os.path.join(project_dir(slug), "project.yaml")


def memory_path(slug):
    return os.path.join(project_dir(slug), "memory.md")


def squad_path(slug):
    """本项目手上开了哪些资源 = projects/<slug>/squad.yaml(ADR 0039,运行态,按 slug,
    脑侧权威;手经 brain-mcp 读、物化到平台可见位)。与 memory.md/project.yaml 同处。"""
    return os.path.join(project_dir(slug), "squad.yaml")


# ── 扁平 yaml(k: v)读写,无 pyyaml 依赖 ─────────────────────────────────────

def _coerce(v):
    s = v.strip().strip('"').strip("'")
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    if s in ("null", "~", ""):
        return None
    return s


def _load_yaml(path):
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if ":" not in line:
                    continue
                k, v = line.split(":", 1)
                out[k.strip()] = _coerce(v)
    except OSError:
        return None
    return out


def _dump_yaml(data):
    lines = ["# OC project registry record (brain-mcp/projects_registry.py)"]
    for k in _FIELDS:
        if k not in data:
            continue
        v = data[k]
        if v is None:
            sv = ""
        elif v is True:
            sv = "true"
        elif v is False:
            sv = "false"
        else:
            sv = str(v)
        lines.append(f"{k}: {sv}")
    # 保留 _FIELDS 之外的自定义键(向前兼容)
    for k, v in data.items():
        if k not in _FIELDS:
            lines.append(f"{k}: {'' if v is None else v}")
    return "\n".join(lines) + "\n"


# ── 注册表 API ───────────────────────────────────────────────────────────────

def read(slug):
    """读 <slug>/project.yaml → dict,不存在返回 None。"""
    if not slug:
        return None
    return _load_yaml(yaml_path(slug))


def write(slug, data):
    """写 <slug>/project.yaml(创建目录)。data 至少含 slug;board 默认=slug。"""
    d = dict(data)
    d.setdefault("slug", slug)
    d.setdefault("board", d["slug"])
    d.setdefault("remote", False)
    os.makedirs(project_dir(slug), exist_ok=True)
    with open(yaml_path(slug), "w", encoding="utf-8") as f:
        f.write(_dump_yaml(d))
    return d


def ensure(slug, **fields):
    """幂等 upsert:已存在则只补缺失键(不覆盖既有),不存在则建。返回最终 record。"""
    cur = read(slug) or {}
    merged = dict(cur)
    for k, v in fields.items():
        if v is not None and not cur.get(k):
            merged[k] = v
    merged.setdefault("slug", slug)
    merged.setdefault("board", slug)
    merged.setdefault("remote", bool(cur.get("remote", fields.get("remote", False))))
    # substrate = 派生缓存(从事实推导,ADR 0061 ⑨):可推导就刷新(不同于其他字段的"只补缺失")
    sub = derive_substrate(merged.get("local_workdir"))
    if sub:
        merged["substrate"] = sub
    elif merged.get("remote") and merged.get("git_remote"):
        merged.setdefault("substrate", "t2")   # 远程项目:本机无句柄,有 git_remote 即跨机可达
    return write(slug, merged)


def list_all():
    """所有项目 record(读每个 <slug>/project.yaml)。projects/ 不存在 → []。"""
    r = root()
    if not os.path.isdir(r):
        return []
    out = []
    for slug in sorted(os.listdir(r)):
        d = os.path.join(r, slug)
        if not os.path.isdir(d):
            continue
        rec = read(slug) or {"slug": slug, "board": slug, "remote": False}
        rec.setdefault("slug", slug)
        out.append(rec)
    return out


def _norm(p):
    if not p:
        return None
    return os.path.abspath(os.path.expanduser(str(p))).rstrip("/")


def slug_for_workdir(workdir):
    """反查(本地权威):某 local_workdir == workdir 的项目 → 其 slug,否则 None。
    这是【目录→board】反向映射的中心化实现:本地项目身份不再靠读 repo 内 marker,
    改由注册表显式映射。远程项目本机没这条路径,反查不到 → 调用方回退显式 project=。"""
    target = _norm(workdir)
    if not target:
        return None
    for rec in list_all():
        if _norm(rec.get("local_workdir")) == target:
            return rec.get("slug")
    return None


# ── CLI(oc-init onboard 用:幂等确保某项目的 registry 记录;同机/共享 hermes-home 直写)──
if __name__ == "__main__":
    import sys as _sys
    if len(_sys.argv) >= 3 and _sys.argv[1] == "ensure":
        _slug = _sys.argv[2].strip()
        _wd = _sys.argv[3] if len(_sys.argv) > 3 else None
        rec = ensure(_slug, local_workdir=_wd)
        print(f"✓ registry {yaml_path(_slug)} "
              f"(slug={rec['slug']} board={rec['board']} local_workdir={rec.get('local_workdir', '')} "
              f"substrate={rec.get('substrate', '?')})")
    else:
        print("用法: projects_registry.py ensure <slug> [local_workdir]", file=_sys.stderr)
        _sys.exit(2)
