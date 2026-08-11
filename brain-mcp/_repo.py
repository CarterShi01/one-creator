"""brain-mcp · _repo — 伸到 **brain-mcp 之外**的仓库目录取东西。

与 `_paths.py` 的分工(别混):
  `_paths.py`  管**包内**扁平导入(app / domains / kernel / usecases / …)——无条件、启动即挂。
  `_repo.py`   管**包外**依赖(infra/ · team/ · project/ · goal/)——**惰性、允许失败**。

为什么必须惰性且允许失败:裸 host(无 hermes / docker / infra)上这些目录可能压根不在,
而 `app/snapshot` 的设计不变式是「可用性不做乘法」——某个源接不上只该把它自己标 `ok:false`,
不能在 import 期就把整个进程炸掉。故 `ensure_*()` 抛 RuntimeError,由 `snapshot.probe()` 兜住。

来历:2026-07-28 由 `dumper/_bootstrap.py` 迁入(ADR 0072 收尾:dumper 并入 brain-mcp)。
原文件同时干两件事——①挂 dumper 自己的扁平路径、②伸到包外——搬进来后①由 `_paths.py` 接管,
只剩②。

⚠️ 已知的重复:brain-mcp 里另有约 8 个文件各自算各自的 `_REPO`/`REPO`/`_repo_root()`。
把它们统一到本模块是**另一个 ticket**——搬家不夹带重构,否则 rename detection 失效、
diff 变成不可读的一大坨。本模块目前只服务从 dumper 迁入的那批代码。
"""
import os
import sys
import importlib
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)          # brain-mcp/ → 仓库根
_PUBLIC_APIS = {}


def _add(*parts):
    p = os.path.join(*parts)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
    return os.path.isdir(p)


def ensure_brain_mcp():
    """挂 brain-mcp 包内扁平路径,供 app adapters 惰性 import domains/kernel/usecases。"""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import _paths  # noqa: F401
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"brain-mcp 导入引导不可达:{type(e).__name__}: {e}")


def ensure_usage():
    if not _add(REPO, "team", "team-ops", "usage"):
        raise RuntimeError("team/team-ops/usage 不存在")


def ensure_materialize_state():
    """挂 team/materialize/state 到 sys.path,供 appliers 读 `oc_paths`(纯函数,只读路径解析,
    不碰 materialize 引擎的 model/compile 内部)。"""
    if not _add(REPO, "team", "materialize", "state"):
        raise RuntimeError("team/materialize/state 不存在")


def ensure_infra_ops():
    if not _add(REPO, "infra", "infra-ops"):
        raise RuntimeError("infra/infra-ops 不存在")


def _public_api(alias, *parts):
    """Load a domain public API under a collision-free module name.

    Brain intentionally uses flat imports and already has modules named
    ``project`` and ``team``. Loading by unique aliases keeps those legacy
    modules and domain APIs in the same process without package-name races.
    """
    if alias in _PUBLIC_APIS:
        return _PUBLIC_APIS[alias]
    path = os.path.join(REPO, *parts)
    if not os.path.isfile(path):
        raise RuntimeError("public domain API is missing: %s" % path)
    spec = importlib.util.spec_from_file_location(alias, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("public domain API cannot be loaded: %s" % path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _PUBLIC_APIS[alias] = module
    return module


def project_api():
    """Project 域的读门 —— **就是类本身**(ADR 0103 A2:`materialize/api.py` 已删)。

    不走 `_public_api` 的按路径加载:`project/model.py` 要 `from domain import …`,
    按路径加载不会把仓根挂进 sys.path。同 `goal_api()`。
    """
    if REPO not in sys.path:
        sys.path.append(REPO)          # append —— 理由见 kernel/atomic_file.py
    import project.model
    return project.model


def goal_api():
    """Goal 域的读门 —— **就是类本身**(ADR 0103:`goal/api.py` 已删)。

    不走 `_public_api` 的按路径加载:那套别名是为了躲开 brain-mcp 里
    `project`/`team` 的同名扁平模块,`goal` 没有这个问题;而 `goal/model.py`
    要 `from domain import …`,按路径加载不会把仓根挂进 sys.path。
    """
    if REPO not in sys.path:
        sys.path.append(REPO)          # append —— 理由见 kernel/atomic_file.py
    import goal.model
    return goal.model


def context_api():
    """Load the Context plane declaration API (carrier registry read gate, ADR 0080).

    Aliased like the other domain APIs because Brain already has a flat
    ``native/context`` package on sys.path — importing ``context`` by its real
    name would race with it.
    """
    return _public_api("oc_context_api", "context", "api.py")


def workitem_api():
    """Load the WorkItem business contract under a collision-free alias."""
    return _public_api("oc_workitem_api", "workitem", "api.py")


def team_api():
    return _public_api("oc_team_materialize_api", "team", "materialize", "api.py")


def infra_api():
    return _public_api("oc_infra_api", "infra", "api.py")


def infra_manager():
    """Load ``InfraManager`` without racing the flat ``adapters/infra.py`` module.

    ``_paths`` intentionally puts every brain-mcp subdirectory ahead of the repo
    root, so a normal ``import infra.manager`` resolves ``app/adapters/infra.py``
    first and cannot have submodules. Load the declaration package under a stable
    private package name; relative imports inside its manager keep the package
    self-contained.
    """
    package_name = "oc_infra_domain"
    package = sys.modules.get(package_name)
    if package is None:
        directory = os.path.join(REPO, "infra")
        init_path = os.path.join(directory, "__init__.py")
        spec = importlib.util.spec_from_file_location(
            package_name, init_path, submodule_search_locations=[directory])
        if spec is None or spec.loader is None:
            raise RuntimeError("Infra domain package cannot be loaded: %s" % init_path)
        package = importlib.util.module_from_spec(spec)
        sys.modules[package_name] = package
        spec.loader.exec_module(package)
    return importlib.import_module(package_name + ".manager").InfraManager


def architecture_api():
    """系统全景模型的读门(只读;ADR:architecture 作为一级公民)。"""
    return _public_api("oc_architecture_api", "architecture", "api.py")


def storage_api():
    """Load the top-level custody boundary as a normal package.

    Storage uses package-relative imports, so it deliberately follows the same
    repo-root path discipline as the citizen model APIs rather than the
    collision-avoidance loader used for flat legacy modules.
    """
    if REPO not in sys.path:
        sys.path.append(REPO)
    import storage
    return storage


def capability_api():
    """Team 的能力目录读写门(ADR 0101:从 capability/ 并回 team/)。

    函数名保持 `capability_api` 不变 —— 它描述的是**读什么**(能力目录),
    不是**住哪**;改名会波及十几处调用点却零语义收益。
    """
    return _public_api("oc_capability_api", "team/materialize/model", "catalog_api.py")
