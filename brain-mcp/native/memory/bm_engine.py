"""brain-mcp · native/memory/bm_engine —— Memory 索引引擎的**唯一** import 站点。

设计见 [`docs/design/memory-plane.md`](../../../docs/design/memory-plane.md) §5。

## 为什么是一个 port 而不是直接调 Basic Memory

`memory-plane.md` 立的判据是「**markdown 是真相源,索引是派生的**」。推论:
**换引擎 = 重建索引,不是数据迁移**。要让这条在代码里成立,引擎就必须是一个可换的后端,
而不是散落在业务层的 import。

于是本模块是全 OC 唯一认识引擎的地方 —— 与 `hermes_native` 收口 `kanban_db`、
`oc_store` 收口 `oc.db` 同一条纪律(ADR 0033)。

## 两个后端,一个接口

| 后端 | 何时用 | 检索能力 |
|---|---|---|
| `BasicMemoryEngine` | 装了 `basic-memory` 且 `OC_MEMORY_ENGINE != "fs"` | FTS5 + 向量混排 + wikilink 遍历 |
| `FilesystemEngine` | 兜底(裸 host / 引擎未装 / 显式关掉) | 朴素全文扫描 |

**兜底不是降级凑合,是设计的一部分**:`storage-plane.md` 的「可用性不做乘法」——
索引挂了不该让"读一篇已知地址的文档"这件事也挂掉。而按地址取整篇(③a,约 90% 的用量)
根本不需要索引。

## 三条边界(memory-plane.md §5,逐条对应)

1. **引擎只被 brain-mcp 消费** —— 它没有租户模型,直连它的客户端能读全部。
   归属闸在 `memory_center`,不在这里。本模块**不认识 principal**,这是刻意的:
   一个不认识身份的层不可能"忘了判身份"。
2. **所有写经本模块** —— 绕过去直接写文件会让索引在竞态下静默漂。
3. **只取存储/索引/链接能力**,不取它的 observation 类型系统(OC 文种闭集唯一)。
"""
import io
import os
import re
import subprocess
import sys

import memory_space as SPACE

_ENGINE = None


class EngineUnavailable(RuntimeError):
    """引擎装了但起不来 —— 部署故障,**响亮报**,不静默退回兜底。

    ⚠️ 「没装」与「装了但坏了」必须分开:前者是配置,后者是故障。
    静默把后者当前者,就会出现"索引悄悄没了但一切看起来正常"。
    """


# ── 兜底:文件系统 ───────────────────────────────────────────────────────────

class FilesystemEngine:
    """无索引后端:写 = 原子落盘;搜 = 朴素扫描。**永远可用。**"""

    name = "fs"

    def write(self, path, text):
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        tmp = path + ".tmp"
        with io.open(tmp, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        return {"path": path, "engine": self.name}

    def search(self, query, projects, limit=20):
        needle = str(query or "").strip().lower()
        if not needle:
            return []
        hits = []
        for project in projects:
            for full, rel in SPACE.iter_documents(project):
                try:
                    text = io.open(full, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                position = text.lower().find(needle)
                if position < 0:
                    continue
                start = max(0, position - 80)
                hits.append({
                    "project": project, "path": rel,
                    "ref": "work://%s/%s" % (project, rel),
                    "excerpt": text[start:position + 160].replace("\n", " "),
                    "owner": SPACE.read_frontmatter(full).get("owner", ""),
                })
                if len(hits) >= limit * 4:      # 多取一些,交给上层按可见性再筛
                    break
        return hits[:limit]

    def reindex(self, projects=None):
        return {"engine": self.name, "reindexed": 0, "note": "文件系统后端无索引"}

    def health(self):
        root = SPACE.root()
        return {"engine": self.name, "ok": True, "root": root,
                "exists": os.path.isdir(root)}


# ── Basic Memory ─────────────────────────────────────────────────────────────

class BasicMemoryEngine(FilesystemEngine):
    """Basic Memory 后端。

    **写仍走文件 + 显式 reindex**,而不是走它的 MCP `write_note` —— 理由见
    `memory-plane.md` §5 边界二的 ⚠️:边界二押在"只经 API 写"上,而 M0 spike
    必须先证实它。在 M0 结论落地之前,这里取**保守形态**:
    OC 自己原子落盘(与兜底同一实现)+ 写后显式 `bm sync`,于是:

      · 索引漂了 = OC 少调了一次 sync,是**确定性的**、可重跑的;
      · 而不是"两个写者竞态",那种是不确定的、复现不了的。

    M0 若证实"只经 API 写"可靠,再把 `write()` 换成调它的 API —— 那是一处改动,
    因为写路径只有这一处。
    """

    name = "basic-memory"

    def __init__(self, binary=None):
        self.binary = binary or os.environ.get("OC_BM_BINARY") or "bm"

    def _run(self, *args, timeout=120):
        try:
            done = subprocess.run([self.binary, *args], capture_output=True,
                                  text=True, timeout=timeout)
        except FileNotFoundError as exc:
            raise EngineUnavailable("找不到 %r —— 引擎声明为已装但不可执行" % self.binary) from exc
        except subprocess.TimeoutExpired as exc:
            raise EngineUnavailable("%s %s 超时" % (self.binary, args[0])) from exc
        return done

    def write(self, path, text):
        result = super().write(path, text)          # 原子落盘,与兜底同一实现
        self.reindex()                              # 写后立刻同步索引
        return dict(result, engine=self.name)

    def reindex(self, projects=None):
        done = self._run("sync")
        return {"engine": self.name, "ok": done.returncode == 0,
                "stderr": (done.stderr or "")[-500:]}

    def search(self, query, projects, limit=20):
        done = self._run("tools", "search", "--query", str(query or ""))
        if done.returncode != 0:
            # 索引查不了 ≠ 没有结果。退回朴素扫描,并把降级标出来。
            hits = super().search(query, projects, limit=limit)
            for hit in hits:
                hit["degraded"] = True
            return hits
        return _parse_hits(done.stdout, projects, limit)

    def health(self):
        base = super().health()
        done = self._run("--version", timeout=20)
        return dict(base, engine=self.name, ok=done.returncode == 0,
                    version=(done.stdout or "").strip()[:80])


_REF = re.compile(r"work://([a-z0-9][a-z0-9._-]*)/(\S+)")


def _parse_hits(stdout, projects, limit):
    """引擎输出 → 统一 hit 形状。**认不出的行跳过,不塞占位** —— 半个结果比没有更误导。"""
    allowed, hits = set(projects), []
    for line in (stdout or "").splitlines():
        match = _REF.search(line)
        if not match or match.group(1) not in allowed:
            continue
        hits.append({"project": match.group(1), "path": match.group(2),
                     "ref": "work://%s/%s" % (match.group(1), match.group(2)),
                     "excerpt": line.strip()[:240], "owner": ""})
        if len(hits) >= limit:
            break
    return hits


# ── 选后端 ───────────────────────────────────────────────────────────────────

def available():
    """引擎装没装。**不抛** —— 探测失败按"没装"处理,起不来才抛(见 EngineUnavailable)。"""
    if os.environ.get("OC_MEMORY_ENGINE") == "fs":
        return False
    binary = os.environ.get("OC_BM_BINARY") or "bm"
    try:
        done = subprocess.run([binary, "--version"], capture_output=True,
                              text=True, timeout=20)
        return done.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def engine(force=None):
    """当前后端(进程内缓存)。`force` ∈ {"fs", "basic-memory"} 只给测试用。"""
    global _ENGINE
    if force is not None:
        return FilesystemEngine() if force == "fs" else BasicMemoryEngine()
    if _ENGINE is None:
        _ENGINE = BasicMemoryEngine() if available() else FilesystemEngine()
    return _ENGINE


def reset():
    """清后端缓存 —— 只给测试用。"""
    global _ENGINE
    _ENGINE = None


if __name__ == "__main__":
    picked = engine()
    print("engine:", picked.name)
    print("health:", picked.health())
    sys.exit(0)
