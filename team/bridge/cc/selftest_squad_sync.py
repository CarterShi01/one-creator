#!/usr/bin/env python3
"""selftest_squad_sync — squad-sync 物化器(ADR 0038/0039),隔离 HOME、无脑。

测纯本地路径:jit(库→可见)+ sync/disable 的缓存降级(脑不可达 → 用本地缓存物化)。
脑相关 happy-path(真 squad_get/set)留给部署后的 e2e。
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SYNC = os.path.join(HERE, "hooks", "lib", "squad-sync.py")
_ok = _fail = 0


def check(name, cond):
    global _ok, _fail
    globals()["_ok" if cond else "_fail"] += 1
    print(f"{'✅' if cond else '❌'} {name}")


def run(home, *args, brain="http://127.0.0.1:1/mcp"):
    env = dict(os.environ, OC_CC_HOME=home, OC_PROJECT="testproj",
               OC_BRAIN_URL=brain, OC_SQUAD_TIMEOUT="1")
    return subprocess.run([sys.executable, SYNC, *args], env=env,
                          capture_output=True, text=True, timeout=20)


def active(home):
    d = os.path.join(home, "agents")
    return {f[:-3] for f in os.listdir(d) if f.endswith(".md")} if os.path.isdir(d) else set()


def main():
    home = tempfile.mkdtemp(prefix="oc-squadsync-")
    lib = os.path.join(home, "agents-library")
    os.makedirs(lib)
    for r in ("dev", "qa", "security"):
        open(os.path.join(lib, f"{r}.md"), "w").write(f"# {r}\n")

    # 1. jit:库→可见,只开点名的
    run(home, "jit", "dev", "qa")
    check("jit 开 dev+qa", active(home) == {"dev", "qa"})
    check("jit 不开 security", "security" not in active(home))

    # 2. sync 缓存降级(脑不可达):缓存 = {dev} → 物化恰好 dev
    cdir = os.path.join(home, ".oc-squad")
    os.makedirs(cdir, exist_ok=True)
    json.dump({"profiles": ["dev"], "skills": [], "mcp": [], "plugins": []},
              open(os.path.join(cdir, "testproj.json"), "w"))
    run(home, "sync")
    check("sync 降级按缓存物化(恰好 dev)", active(home) == {"dev"})

    # 3. disable 降级:脑不可达 → 改缓存 + 物化(dev 去掉)
    run(home, "disable", "dev")
    check("disable 降级去掉 dev", active(home) == set())
    cache = json.load(open(os.path.join(cdir, "testproj.json")))
    check("disable 改了缓存", "dev" not in cache["profiles"])

    # 4. enable 降级:缓存加 security + 物化
    run(home, "enable", "security")
    check("enable 降级开 security", active(home) == {"security"})

    # 5. 不碰用户自有 agent(库里没有的名字)
    open(os.path.join(home, "agents", "mycustom.md"), "w").write("# mine\n")
    run(home, "sync")   # 缓存现在 = {security}
    check("不删用户自有 agent(mycustom 仍在)", os.path.isfile(os.path.join(home, "agents", "mycustom.md")))

    print(f"\n== {_ok}/{_ok + _fail} checks passed ==")
    return 1 if _fail else 0


if __name__ == "__main__":
    sys.exit(main())
