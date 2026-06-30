#!/usr/bin/env python3
"""squad_runtime.py — squad 门的【hand-neutral 运行期 I/O】(ADR 0050,与 squad_policy 配对)。

分工:`squad_policy` 纯策略(该不该放行)/ 本模块纯读取(从 .oc/ 读出 squad 与管辖清单)。
两者都 **hand-neutral**:只依赖 ADR 0041 的 per-project `.oc/` 缓存(squad.json / team.json),与具体手无关
—— CC / Codex / 未来 L2 的 gate adapter 都读同一份 `.oc/`,故这层 I/O 共享、不该各抄一遍。

注入式:接收已解析的 `ocdir`(由各手的锚判据 oc_project 算出),本模块不绑某手的目录约定。

→ 一个 gate adapter 写完整门,只需补**三样 hand-specific 件**(其余复用本模块 + squad_policy):
   ① classify(本平台工具/事件 → ResourceRef)  ② emit(Verdict → 本平台裁决格式)
   ③ profile 管辖集来源(各手 agent 库位置不同;mcp/skill 管辖集本模块已给)
"""
import json
import os


def read_enabled(ocdir, cache_dir=None, slug=None):
    """本项目 squad 已开集 dict。优先 <ocdir>/squad.json(ADR 0041),兜底旧 <cache_dir>/<slug>.json。
    都读不到 → {}(策略内核据 DENY_WHEN_KIND_EMPTY 决定空集怎么判)。"""
    for path in (p for p in (
            (os.path.join(ocdir, "squad.json") if ocdir else None),
            (os.path.join(cache_dir, f"{slug}.json") if (cache_dir and slug) else None)) if p):
        try:
            return json.load(open(path, encoding="utf-8"))
        except Exception:
            continue
    return {}


def read_managed_resources(ocdir, kinds=("mcp", "skill")):
    """OC 管辖资源候选 {kind: set(names)},读 <ocdir>/team.json 的 resources.<kind>(脑物化的候选)。
    缺 team.json / ocdir → 各 kind 空集(= 该 kind 不门控、放行,fail-open,绝不误伤非 OC 工具)。
    profile 管辖集不在此(各手 agent 库位置不同,由 adapter 自给)。"""
    out = {k: set() for k in kinds}
    if not ocdir:
        return out
    try:
        res = (json.load(open(os.path.join(ocdir, "team.json"), encoding="utf-8")) or {}).get("resources", {}) or {}
    except Exception:
        return out
    for k in kinds:
        for item in res.get(k, []) or []:
            nm = item.get("name") if isinstance(item, dict) else item
            if nm:
                out[k].add(nm)
    return out
