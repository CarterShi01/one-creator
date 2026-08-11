"""brain-mcp · projects registry — 项目名册的读点(声明层 ⊕ Hermes 这只手的物化落点)。

方案 A / ADR 0004+0005 的落地,经 ADR 0069 分层后语义摆正为**两层合并读**:

  ① 声明层(权威,慢变,人写,单向下行)— one-creator repo 的 `project/core/<slug>.yaml`,
     经 `gen-projects-view.py` 编成 `project/.gen/projects.v1.json`。
     字段:title · category · description(路由面)· division · exposure · board。
     本模块**只读那份 JSON**(纯 stdlib)—— 不引 pyyaml 的纪律不破。

  ② 物化落点(可弃,每手一份)— `hermes-home/projects/<slug>/`:
     · project.yaml  — **这只手对该项目的本地绑定**:local_workdir · substrate ·
                       remote · git_remote · remote_host · note(私域备注,永不出境)。
                       同一项目在 Hermes 容器里是 /workspace/x、在 Windows 上是 D 盘某目录
                       —— 故它们是物化产物,不是项目属性。
     · squad.yaml    — 本项目开了哪些角色/能力(ADR 0039)。

**方向单向**:声明 → 这里。声明字段永不写回 project.yaml(见 `write()` 的 `_DECL_ONLY` 剥离)
—— 否则两层各採一份,又回到漂移。

语义差别(别混):
  · `read(slug)`   = 该项目**在这只手上物化了没有**(没物化 → None)。projects_sync 靠它
                     判"要不要 seed",语义不能变;物化了则叠上声明(声明优先)。
  · `list_all()`   = **名册全集** = 物化 ∪ 声明。声明了但本手未物化的项目仍算数
                     (ADR 0069 按需物化:哪些手物化了 = 该项目的参与面)。

它是【全集】注册表:本地 + 远程项目都在。webui workspace 列表是【本地子集】
(有 local_workdir 句柄、本机能 cd 进去的那些)。整个 projects/ 随 hermes-home
版本控制、备份到 oc-brain-bus(私有)→ 中心化、可查、版本化、零隐私代价。

依赖极薄(只 stdlib),离线可测:project.py 导入它做"目录→slug 反查",
所以这里【不硬依赖 pyyaml】,用扁平 yaml 子集自解析(project.yaml 是平 k:v)。

两个维度别混(原生只有这俩 + 它):
  · profile 维度:MEMORY.md/USER.md(原生,学习型,profile 的 HERMES_HOME)
  · 项目静态上下文:AGENTS.md/.hermes.md/CLAUDE.md(原生 build_context_files_prompt 从 cwd 读,留在 repo)
  · 项目维度记忆:hermes-home/memory/<slug>/memory.md(memory 域中心空间)— 原生缺,brain-mcp 补
"""
import os
import sys

# ADR 0097 W6:原子写 + 跨进程锁。`atomic_file` 与本模块同样只依赖 stdlib,
# 不破"依赖极薄"的纪律。防御性加载 `_paths`——本模块历来靠调用方先 import _paths,
# 这里补一道不依赖调用方纪律的保险(同 workitem_store.py 的写法)。
_BRAIN = os.path.dirname(os.path.abspath(__file__))
while _BRAIN != os.path.dirname(_BRAIN) and not os.path.isfile(os.path.join(_BRAIN, "_paths.py")):
    _BRAIN = os.path.dirname(_BRAIN)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402
import atomic_file  # noqa: E402
import storage_port  # noqa: E402

# project.yaml 的字段(扁平 k:v,顺序即写出顺序)—— 物化层字段,只有这些落盘。
_FIELDS = ("slug", "board", "local_workdir", "substrate", "remote", "git_remote", "remote_host", "note")

# 声明层提供的字段(ADR 0069)。board 两层都有 —— 读时声明胜,但它仍得落盘(在 _FIELDS 里)。
#
# ★ `members`(实施计划 W5):谁参与这个项目。它是「谁能看见这个项目下别人的活」的判据。
#   忘了把它加进这个元组 = schema 里声明了、CI 也过、但**运行期永远读不出来** ——
#   表现为"members 写了没用",且没有任何报错指向根因。2026-08-04 实测踩过这一条。
_DECL_FIELDS = ("title", "category", "description", "division", "exposure", "board", "members")
# 只属声明层的字段:**绝不写进** project.yaml(否则 _dump_yaml 的"保留自定义键"会把
# 合并进来的声明回灌物化层,两层各採一份 = 漂移又回来了)。
_DECL_ONLY = tuple(k for k in _DECL_FIELDS if k not in _FIELDS)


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
    """Project materialization collection, selected by the custody boundary."""
    if storage_port.configured():
        return storage_port.collection("project.registry")
    base = os.environ.get("OC_PROJECTS_ROOT")
    if not base:
        hh = os.environ.get("HERMES_HOME")
        base = (hh.rstrip("/") + "/projects") if hh else os.path.join(
            os.path.dirname(_BRAIN), "hermes-home", "projects")
    return os.path.abspath(os.path.expanduser(base))


def project_dir(slug):
    if storage_port.configured():
        return storage_port.container("project.registry", project=slug)
    return os.path.join(root(), slug)


def yaml_path(slug):
    if storage_port.configured():
        return storage_port.location("project.registry", project=slug)
    return os.path.join(project_dir(slug), "project.yaml")


def memory_path(slug):
    """旧项目记忆路径。仅供迁移/兼容探测;运行期 memory_tools 不再注册它。"""
    return os.path.join(project_dir(slug), "memory.md")


def squad_path(slug):
    """本项目手上开了哪些资源 = projects/<slug>/squad.yaml(ADR 0039,运行态,按 slug,
    脑侧权威;手经 brain-mcp 读、物化到平台可见位)。与 project.yaml 同处。"""
    if storage_port.configured():
        return storage_port.location("project.squad", project=slug)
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


# ── 声明层读入(ADR 0069)──────────────────────────────────────────────────────

def decl_path():
    """声明层派生视图 = one-creator repo 的 project/.gen/projects.v1.json。

    读 `.gen` 而非 `core/<slug>.yaml`:那是 JSON、stdlib 可读(core 里有 `description: >`
    块标量,本模块的扁平 yaml 解析器读不了,而引 pyyaml 会破掉本模块的零依赖纪律)。
    这也与 team 侧同构 —— webui 读 `team/.gen/roster.v1.json`,不各自解析 core。
    OC_PROJECT_DECL 可覆盖(测试隔离 / 容器内挂载点不同)。
    """
    p = os.environ.get("OC_PROJECT_DECL")
    if p:
        return os.path.abspath(os.path.expanduser(p))
    # ⚠️ 2026-08-10 修:这里原是**三层** dirname。W1 重构(`7c6d1b9b`)把本模块从
    #    `brain-mcp/` 挪进 `brain-mcp/domains/project/`,深了一层,于是 repo 算成了
    #    `brain-mcp/`,拼出 `brain-mcp/project/.gen/projects.v1.json` —— **那个文件不存在**。
    #
    #    后果被 `declarations()` 的「静默降级」吃掉了:读不到就返回 `{}`,不抛不喊。
    #    于是 `list_all()` 的**「声明了但本手没物化」那一半自 W1 起从未生效** ——
    #    ADR 0069「按需物化」的前提是坏的,而没有任何一条闸会红。
    #    (`appliers.py --selftest` 会红,但它不在回归脚本里。)
    #
    #    不再自己数层数:模块顶部已经有一条**按 `_paths.py` 上溯**找 brain-mcp 根的走法,
    #    repo 就是它的父目录。目录再挪一层也不会错。
    return os.path.join(os.path.dirname(_BRAIN), "project", ".gen", "projects.v1.json")


def declarations():
    """slug → 声明字段 dict。读不到(裸 checkout / 未生成 / 坏 JSON)→ {}。

    **静默降级**是刻意的:声明层是增量,缺了只是拿不到 title/description,
    不该让"目录→slug 反查"这条核心路径挂掉。
    """
    import json
    try:
        with open(decl_path(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    out = {}
    for d in (data.get("projects") or []):
        s = d.get("slug")
        if s:
            out[s] = {k: v for k, v in d.items() if k in _DECL_FIELDS and v is not None}
    return out


# ── 注册表 API ───────────────────────────────────────────────────────────────

def members_of(slug, _decls=None):
    """某个项目的成员名单(实施计划 W5)。声明层直读。

    ★ **不经 `read()`** —— 那个函数在项目"本手未物化"时返回 None,而成员资格是
      **声明层**的事实,与这只手物化没物化无关。走 read() 会让一台没物化该项目的机器
      判出"零成员",进而把归属判成无主。
    """
    decl = (declarations() if _decls is None else _decls).get(str(slug or "")) or {}
    members = decl.get("members")
    return [str(m) for m in members if str(m or "").strip()] if isinstance(members, list) else []


def projects_for_member(user):
    """某个用户能看见的项目 slug(members 的反向索引,**读时算**)。

    不落第二份真相:它完全由各项目的 `members` 推出,没有独立存储。
    这替掉了公网 panel 的 env `OC_PARTNER_USERS[].projects` —— 那份既要重启才能改,
    又与声明层各採一份。
    """
    who = str(user or "")
    if not who:
        return []
    decls = declarations()
    return sorted(slug for slug in decls if who in members_of(slug, _decls=decls))


def read(slug, _decls=None):
    """读 <slug>/project.yaml → dict,**未物化到本手则返回 None**(语义不变:
    projects_sync 靠它判"要不要 seed")。物化了则叠加声明层,声明优先。"""
    if not slug:
        return None
    rec = _load_yaml(yaml_path(slug))
    if rec is None:
        return None
    decl = (declarations() if _decls is None else _decls).get(slug)
    if decl:
        rec = dict(rec)
        rec.update(decl)          # 声明层优先(ADR 0069:声明是权威,物化是缓存)
    return rec


def _lock_path(slug):
    return os.path.join(project_dir(slug), ".registry.lock")


def _write_locked(slug, data):
    """`write()` 的内部实现,**假定调用方已持有 `_lock_path(slug)` 的锁**。
    不单独导出 —— 独立调用会绕开互斥,详见 `write()`/`ensure()` 的锁语义。"""
    d = {k: v for k, v in data.items() if k not in _DECL_ONLY}
    d.setdefault("slug", slug)
    d.setdefault("board", d["slug"])
    d.setdefault("remote", False)
    os.makedirs(project_dir(slug), exist_ok=True)
    atomic_file.write_text(yaml_path(slug), _dump_yaml(d))
    return d


def write(slug, data):
    """写 <slug>/project.yaml(创建目录)。data 至少含 slug;board 默认=slug。

    写前剥掉只属声明层的字段(ADR 0069 单向下行):read() 会把它们合并进来,
    若原样写回就等于把声明复制进物化层,两层各揣一份 = 漂移复发。

    ADR 0097 W6:原子写(temp+fsync+rename)+ 跨进程锁 —— 此前是裸 `open(path,"w")`
    截断写,并发写入或崩在中途都会留下半截/空文件,下次 `read()` 直接读出损坏数据
    且不报错(`_load_yaml` 对损坏内容静默降级)。
    """
    with atomic_file.file_lock(_lock_path(slug)):
        return _write_locked(slug, data)


def ensure(slug, **fields):
    """幂等 upsert:已存在则只补缺失键(不覆盖既有),不存在则建。返回最终 record。

    ADR 0097 W6:`read()`→合并→`write()` 这段窗口锁起来,而不是只锁 `write()`
    自己那一下 —— 否则两个并发 `ensure()` 各自读到同一份旧值、算出不重叠的补全,
    后写的会拿着过期的 `cur` 整份覆盖回去,先写的那次补全**静默丢失**(不报错,
    表现为"明明 ensure 过却看起来没生效")。锁必须包住"读"到"写"的整段,
    只锁 `write()` 内部堵不住这个窗口。
    """
    with atomic_file.file_lock(_lock_path(slug)):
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
        return _write_locked(slug, merged)


def list_all():
    """**名册全集** = 本手物化的 ∪ 声明层声明的(ADR 0069 按需物化)。

    声明了但本手没物化的项目照样在册,只是没有 local_workdir/substrate —— 下游
    (records_sweep 的 drift/sweep 等)本就按"无本地句柄即跳过"处理,不受影响。
    """
    decls = declarations()
    out, seen = [], set()
    r = root()
    if os.path.isdir(r):
        for slug in sorted(os.listdir(r)):
            if not os.path.isdir(os.path.join(r, slug)):
                continue
            rec = read(slug, _decls=decls)
            if rec is None:                       # 目录在但没 project.yaml
                rec = {"slug": slug, "board": slug, "remote": False}
                rec.update(decls.get(slug) or {})
            rec.setdefault("slug", slug)
            seen.add(slug)
            out.append(rec)
    for slug in sorted(set(decls) - seen):        # 声明了、本手未物化
        rec = {"slug": slug, "board": slug, "remote": False}
        rec.update(decls[slug])
        out.append(rec)
    return sorted(out, key=lambda x: x.get("slug") or "")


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
