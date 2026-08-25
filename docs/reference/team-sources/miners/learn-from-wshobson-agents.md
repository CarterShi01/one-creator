---
name: learn-from-wshobson-agents
description: 从 docs/reference/team-sources/wshobson-agents 挖「一源多手物化」转译器 + 3 层校验 + model-tier + 深工程角色的方法(每次学习沉淀于此)。当要设计 OC 一源多手编译(materialize)、skill 校验门、或补深工程角色时用。
license: MIT
metadata:
  provenance: {derived_from: wshobson-agents, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-wshobson-agents — 从 wshobson/agents 挖物化 + 校验 + 工程角色

## 源速览
- **mined_for**:四面(命中最广)—— materialize-method(**佐证,非新建**)+ **eval-method⭐**(真差异化)+ team-ops-method + resource(role,skill)(窄)。**status**:concepts-borrowed。**license**:MIT(生产级、可信,非清单堆)。
- 上游:`github.com/wshobson/agents`(镜像 `docs/reference/team-sources/wshobson-agents/`,ref cf6059d)。
- 一句话:一份 Markdown 源(`plugins/`)→ 5 个 harness(Codex/Cursor/OpenCode/Gemini/Copilot)各自原生产物的**转译器框架**。**⚠️OC 已经是 IR+adapter(ADR 0036/0007),所以它对 OC 是「佐证架构对了」而非「照它建」;真正的增量在 eval-method(conformance),不在 materialize。**

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面 materialize-method(→ 编译器,⭐皇冠)
- `ARCHITECTURE.md`(总架构 + `#model-tiers`)· `tools/adapters/*.py`(转译器本体:`base.py` / `codex.py` / `capabilities.py`)· `Makefile`(质量门段)· `tools/validate_generated.py`。
- 看**转译动作**:frontmatter YAML→TOML(Codex)、tool 名重映射(CamelCase→lowercase per harness)、model 别名映射(`opus`→`gpt-5`/`gemini-2.5-pro`)、skill body 8KB 上限→溢出到 `references/details.md`、权限块生成(Codex `tools:`→OpenCode `permission:` deny)。
### 面 eval-method(→ 验证)
- `docs/plugin-eval.md` + `plugins/plugin-eval/`(框架本体)· `tools/doc_gardener.py` · `make validate STRICT=1` / `make garden` / `make smoke-test`。
### 面 team-ops-method(→ 治理)
- `docs/agents.md`(model 配置)+ `ARCHITECTURE.md#model-tiers`(4 档路由)。
### 面 resource(role,skill)(→ core,窄取)
- 只挖深工程域:`plugins/backend-development/agents/` · `plugins/security-scanning/` · `plugins/llm-application-development/` · `plugins/unit-testing/` · `plugins/kubernetes-operations/` · `plugins/cloud-infrastructure/`。
- **深度门**:只取 ≥120 行 + 有「Capabilities」段(具体工具/子主题,如 security-auditor 列 OWASP Top10/OAuth2/STRIDE)的,**跳过纯 checklist**。

## 🔗 融合方法(怎么映进 OC team 协议)
### 面 materialize-method → 佐证(❌不开 ADR)
- **⚠️纠错(2026-07-01 读码)**:OC **已经**是 IR+adapter 实现——`assemble/manifest.py`(Manifest IR,平台无关/确定性/可对拍,ADR 0036)+ `render/projector.py`(codegen 后端,`project(manifest, engine)` 只认 IR)+ `render/dispatch.sh`→`render/<adapter>/apply.sh`(**加一手=一个 adapter 文件,不碰派发器**,ADR 0007)+ `hands.yaml` `projection.content`(转换目录)+ guard 降级。wshobson 转译器框架 = **佐证 OC 架构与业界对齐**,**不是要 OC 照它建**。曾误起 ADR 0054(提议建 IR+adapter),前提整个错误、已撤。
- **可考虑的微增量(直接改 `hands.yaml`,非 ADR)**:把 wshobson 显式编目、OC 现在没当一等 transform 字段的两类补进 `projection`——`model 别名`(tier→per-hand model id)+ `body 上限/溢出 references`。属细化。
### 面 eval-method → skill-eval-gate   [**proposal-only**]⭐
- **★这才是 wshobson 对 OC 真正的增量**:OC 有**结构**校验(`validate_roster`)但缺「产物在目标 harness 真能跑」的运行时 conformance。借 3 层(static 结构<2s / LLM-judge 4 维 / Monte-Carlo 50-100 次统计可靠性)+「每条 lint 附具体 fix」纪律,深化 `oc_app/capabilities/team/skills/skill-eval-gate.md`。**若要开 ADR,从这里开(conformance),不是 materialize。**
### 面 team-ops-method → roster model-tier ADR   [**proposal-only**]
- 4 档 model-tier(Opus=架构/安全 · inherit=复杂 · Sonnet=文档/测试 · Haiku=快操作)+ progressive disclosure(metadata→prompt→skill on-demand)记进 roster-config ADR(轻量,非全治理系统)。
### 面 resource(role,skill) → core   [**self-serve**]
- 深工程角色:`description` 重写成 OC 路由串(带【交付物】/【不做】),提 roster 建议(人工评审)→ team-builder,带 provenance。过 `validate_roster` + 混淆矩阵查重。
- **SKIP**:所有业务/PM 角色(与 `agency-agents` 冗余)+ Copilot 产物 + 外部集成(Pensyve/qa-orchestra)。摄取前必审与 agency 重叠。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-01 首次建档(五手勘察):定 mined_for 四面;当时误判 ⭐materialize=最高价值、要开 ADR。
- 2026-07-01 **纠错(创始人质疑→读码确认)**:OC **早已是 IR+adapter**——Manifest IR(`manifest.py`,ADR 0036)+ projector codegen + `dispatch.sh`→per-hand `apply.sh`(加一手=一个文件,ADR 0007)+ `hands.yaml` 转换目录 + guard 降级。**materialize 不是新建、是佐证**;误起的 ADR 0054 已撤。真正差异化的增量在 **eval-method(运行时 conformance,OC 只有结构校验)**——⭐移到 eval。教训:挖外部框架前**先读自己的码**,别拿人家的框架往自己系统上套。

## 流程
1. `docs/reference/team-sources/sync-source.sh wshobson-agents` 刷镜像(或确认已最新)。
2. 按【搜索方法】逐命中面定位(materialize 先看 tools/adapters + ARCHITECTURE)。
3. 按【融合方法】:materialize/eval/team-ops 三面→提 ADR(不自改 pipeline);resource 面→提 roster 建议(人工评审,窄取深工程角色)。均带 provenance。
4. 把新映射/坑追加进【沉淀日志】。
