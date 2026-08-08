#!/usr/bin/env python3
"""从 brain 的真相源生成 cockpit 侧的闭集(S2 生成闸)。

## 为什么

S0 修的两类漂移(语义副本陈旧、看板闭集三处停在旧值)有同一个成因:**同一份真相被人手
抄了第二遍**。合仓(S1)把两份放进了同一个 commit,但"放在一起"不等于"必须一致" ——
仍然要有东西在构建期把它们钉住。本脚本产出的 `.gen.ts` 就是那根钉子。

## 边界:生成什么、不生成什么

**生成**:闭集的**成员**(哪些工具存在、哪些是写)。它随 brain 变。

**不生成** `ToolDescriptor` 全量。三条理由:
  · `inputSchema` 里的 `maxLength`/`enum` 是 panel 侧**比 brain 更严**的纵深收窄,生成会抹平;
  · `ui.*` 四个工具压根不在 brain —— brain 不该知道页面叫什么名字;
  · `authorization`/`surfaces`/`semantic` 是**呈现与授权语义**,属于 cockpit 的判断。

## 用法

    python3 tools/gen-cockpit-artifacts.py            # 写
    python3 tools/gen-cockpit-artifacts.py --check    # 漂了就 exit 1(CI 用)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "brain-mcp"))

import _paths  # noqa: F401,E402
import disclosure_catalog as DISCLOSURE  # noqa: E402
import persona as P  # noqa: E402

CONTRACT = REPO / "cockpit" / "contract"
BANNER = "// ⚠️ 生成物,**勿手改** —— 由 `tools/gen-cockpit-artifacts.py` 从 brain 真相源产出。\n// 改这里不会改变 brain 的行为,只会让下一次 `--check` 报漂。\n"


def _ts_list(name: str, items) -> str:
    body = "".join(f'  "{item}",\n' for item in sorted(items))
    return f"export const {name} = [\n{body}] as const;\n"


def brain_surface_ts() -> str:
    digest = hashlib.sha256(
        json.dumps(sorted(P.PANEL_SURFACE), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return (
        BANNER
        + "//\n"
        + "// `BRAIN_PANEL_SURFACE` = 一个**被攻陷的公网 panel 进程**最多能调到的 brain 工具集\n"
        + "// (`persona.py::PANEL_SURFACE`)= panel 的**爆炸半径**。\n"
        + "//\n"
        + "// ⚠️ 原注释还有一句「它不等于『LLM 本轮能拿到什么』—— 后者由 BOT_TOOLS +\n"
        + "// 每轮 compileToolManifest 决定,永远更窄」。**ADR 0088 后那句作废**:\n"
        + "// panel 侧的 Function Calling 编排器整体退役,**不再有第二层更窄的模型工具面**。\n"
        + "// 这个集合现在就是唯一的那一层,也就是说它必须真的收窄到 panel 用得着的那些。\n\n"
        + _ts_list("BRAIN_PANEL_SURFACE", P.PANEL_SURFACE)
        + "\n"
        + f'export const BRAIN_SURFACE_REVISION = "sha256:{digest}";\n'
    )


def board_actions_ts() -> str:
    actions = sorted(set("board." + t[len("kanban_"):] for t in P.BOARD_WRITES)
                     | set(getattr(P, "BOARD_WRITE_ALIASES", {})))
    return (
        BANNER
        + "//\n"
        + "// 公网放行的看板**写**动作闭集,由 `persona.py::BOARD_WRITES` 映射而来\n"
        + "// (`kanban_X` → `board.X`,与 `panel/src/board.ts::boardActionToolCall` 的拼法同构)。\n"
        + "//\n"
        + "// 不放行的三件(ADR 0083 §3 **逐条判过**的安全裁决,不是缺口):\n"
        + "//   · `claim`  —— 认领是执行手的动作,人去 claim 会与 dispatcher 抢同一个 run;\n"
        + "//   · `sweep`  —— 家务原语,不是工作面;\n"
        + "//   · 改依赖边 —— 改图 = 改执行计划,风险等级完全不同。\n\n"
        + _ts_list("BOARD_ACTIONS", actions)
    )


def mutation_approvals_ts() -> str:
    catalog = DISCLOSURE.load()
    mutations = (catalog.get("indexes") or {}).get("mutations_by_name") or {}
    tools = sorted(
        (item.get("tool") or name)
        for name, item in mutations.items()
        if item.get("approval") == "explicit-human-confirmation"
    )
    digest = hashlib.sha256(
        json.dumps(tools, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return (
        BANNER
        + "//\n"
        + "// 需要 durable approval triplet 的 mutation tool 闭集,由\n"
        + "// `.gen/domain-capabilities.v1.json::indexes.mutations_by_name[*].approval` 派生。\n"
        + "// Panel 只负责把 `approval_prepare` 返回的三元组透传给这些工具;是否允许调用仍由\n"
        + "// Brain MCP 的 persona/surface 与 mutation_contract 决定。\n\n"
        + _ts_list("EXPLICIT_CONFIRMATION_TOOLS", tools)
        + "\n"
        + "export type ExplicitConfirmationTool = (typeof EXPLICIT_CONFIRMATION_TOOLS)[number];\n"
        + f'export const MUTATION_APPROVALS_REVISION = "sha256:{digest}";\n'
    )


OUTPUTS = {
    CONTRACT / "brain-surface.gen.ts": brain_surface_ts,
    CONTRACT / "board-actions.gen.ts": board_actions_ts,
    CONTRACT / "mutation-approvals.gen.ts": mutation_approvals_ts,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="漂了就 exit 1,不写盘")
    args = parser.parse_args()

    drift = []
    for path, build in OUTPUTS.items():
        want = build()
        have = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.is_file() else None
        if have != want:
            drift.append(path)
            if not args.check:
                path.parent.mkdir(parents=True, exist_ok=True)
                # cockpit 树强制 LF(`cockpit/.gitattributes`)—— 覆盖式发布要求同内容同字节。
                with path.open("w", encoding="utf-8", newline="") as stream:
                    stream.write(want)

    if args.check and drift:
        for path in drift:
            print(f"DRIFT {path}", file=sys.stderr)
        print(
            "\n生成物与 `brain-mcp/kernel/boundary/persona.py` 不一致 —— 跑 "
            "`python3 tools/gen-cockpit-artifacts.py` 重生成并提交。",
            file=sys.stderr,
        )
        return 1
    print(f"PASS cockpit artifacts {'checked' if args.check else 'built'} ({len(OUTPUTS)} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
