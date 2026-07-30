"""Context 承载注册表的形检 + 红绿例自检(ADR 0080 ②)。

用法:
    python context/context-ops/validate_carriers.py            # 校验真实注册表
    python context/context-ops/validate_carriers.py --selftest # 每条规则的红绿例

退出码:0 = 绿 · 1 = 有错。**CI 只守形**(ADR 0049 D4):本脚本只查字段、唯一性与指针存在性,
不判断承载设计得对不对 —— 那交 review。
"""

import json
import os
import runpy
import shutil
import sys
import tempfile


HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(CONTEXT_DIR)
GEN_CONTRACTS = os.path.join(CONTEXT_DIR, "materialize", "compile", "gen-contracts.py")
CONTRACT_PATH = os.path.join(CONTEXT_DIR, ".gen", "context-protocol.v1.json")
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from context import api  # noqa: E402


def _run(core_dir=None, repo_root=None):
    return api.validation_errors(core_dir=core_dir, repo_root=repo_root)


def _report(errors):
    if errors:
        print("✗ carriers 注册表 %d 处错误:" % len(errors))
        for line in errors:
            print("  - %s" % line)
        return 1
    print("✓ carriers 注册表通过校验(%d 条承载;%d 条已声明未实现)"
          % (len(api.carriers()), len(api.planned_carriers())))
    return 0


# ── selftest ────────────────────────────────────────────────────────────────

_HEADER = "schema_version: 1\ncarriers:\n"

_OK = """\
- carrier: alpha
  title: A
  direction: sideways
  substrate: [git]
  scope: [project]
  authority: somewhere
  read_scheme: "alpha://"
  lifecycle: two-plane
  owner_model: single-writer
  status: implemented
"""


def _fixture(tmp, body, genres=None):
    """在临时目录造一份注册表(不碰真文件);genres 为 repo 相对路径时顺带建出来。"""
    core = os.path.join(tmp, "core")
    os.makedirs(core, exist_ok=True)
    shutil.copy(os.path.join(CONTEXT_DIR, "core", "carriers.schema.json"), core)
    with open(os.path.join(core, "carriers.yaml"), "w", encoding="utf-8") as stream:
        stream.write(_HEADER + body)
    if genres:
        target = os.path.join(tmp, genres)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        open(target, "w", encoding="utf-8").close()
    return core


def selftest():
    failures = []

    def chk(name, ok):
        print("%s %s" % ("✓" if ok else "✗", name))
        if not ok:
            failures.append(name)

    # 绿:真实注册表 + 读门契约
    chk("绿:真实 carriers.yaml 通过", _run() == [])
    chk("绿:read_schemes 返回裸名(供 urlparse 比对)",
        api.read_schemes() and all("://" not in s for s in api.read_schemes()))
    chk("绿:carrier_for_scheme 认已注册 scheme",
        (api.carrier_for_scheme("memory") or {}).get("carrier") == "memory")
    chk("绿:carrier_for_scheme 对未注册 scheme 返回 None(调用方据此 fail-closed)",
        api.carrier_for_scheme("nope") is None)
    chk("绿:read_scheme=null 的承载不进 read_schemes",
        "semantic" not in api.read_schemes())

    with tempfile.TemporaryDirectory() as tmp:
        core = _fixture(tmp, _OK)
        chk("绿:最小合法注册表", _run(core, tmp) == [])

    with tempfile.TemporaryDirectory() as tmp:
        dup = _OK + _OK.replace('read_scheme: "alpha://"', 'read_scheme: "beta://"')
        core = _fixture(tmp, dup)
        out = "\n".join(_run(core, tmp))
        chk("红:carrier id 重复 → 报重复注册", "重复注册" in out)

    with tempfile.TemporaryDirectory() as tmp:
        dup = _OK + _OK.replace("carrier: alpha", "carrier: beta")
        core = _fixture(tmp, dup)
        out = "\n".join(_run(core, tmp))
        chk("红:两个承载抢同一 read_scheme → 报唯一性", "必须唯一" in out)

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK + "  genres_ref: nowhere/genres.yaml\n"
        core = _fixture(tmp, body)
        out = "\n".join(_run(core, tmp))
        chk("红:genres_ref 死指针", "死指针" in out)

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK + "  genres_ref: sub/genres.yaml\n"
        core = _fixture(tmp, body, genres="sub/genres.yaml")
        chk("绿:genres_ref 指向存在的文件", _run(core, tmp) == [])

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK.replace("status: implemented", "status: planned")
        core = _fixture(tmp, body)
        out = "\n".join(_run(core, tmp))
        chk("红:planned 无 note → 报『名字挂着没人管』", "planned 但没有 note" in out)

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK.replace("status: implemented", "status: planned") + "  note: 机制待建\n"
        core = _fixture(tmp, body)
        chk("绿:planned + note", _run(core, tmp) == [])

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK.replace("direction: sideways", "direction: diagonal")
        core = _fixture(tmp, body)
        out = "\n".join(_run(core, tmp))
        chk("红:direction 非闭集取值 → schema 拦", "schema" in out)

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK.replace('read_scheme: "alpha://"', 'read_scheme: "alpha"')
        core = _fixture(tmp, body)
        out = "\n".join(_run(core, tmp))
        chk("红:read_scheme 缺 '://' → schema 拦", "schema" in out)

    with tempfile.TemporaryDirectory() as tmp:
        body = _OK + "  surprise: 1\n"
        core = _fixture(tmp, body)
        out = "\n".join(_run(core, tmp))
        chk("红:未知字段 → schema 拦(出生控制:新字段先改 schema)", "schema" in out)

    # ── 生成契约(ADR 0080 C6)—— oc-cockpit 消费的那份 ──────────────────
    gen = runpy.run_path(GEN_CONTRACTS)
    build_contract = gen["build_contract"]
    contract = build_contract()
    chk("绿:契约确定性(两次构造逐字节相同)", build_contract() == contract)
    chk("绿:契约覆盖全部承载", contract["counts"]["carriers"] == len(api.carriers()))
    chk("绿:readSchemes 与读门一致", sorted(api.read_schemes()) == contract["readSchemes"])
    committed = (json.load(open(CONTRACT_PATH, encoding="utf-8"))
                 if os.path.isfile(CONTRACT_PATH) else {})
    chk("绿:已提交的 .gen 契约不漂(同 gen-contracts.py --check)",
        committed.get("contractSha256") == contract["contractSha256"])

    # ★ 构造式白名单必须真的成立:内部落点与内部文档指针绝不得随契约出核心
    text = json.dumps(contract, ensure_ascii=False)
    leaked = [field for field in ("authority", "genres_ref", "note") if '"%s"' % field in text]
    chk("红防线:authority/genres_ref/note 不得进契约", not leaked)
    chk("红防线:契约里没有仓内路径残留", "hermes-home" not in text and "docs/" not in text)

    print()
    if failures:
        print("== validate_carriers selftest FAIL(%d)==" % len(failures))
        return 1
    print("== validate_carriers selftest PASS ==")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    return _report(_run())


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
