---
name: learn-from-wshobson-agents
description: 从 team/reference/wshobson-agents 挖「一源多手物化」转译器 + 3 层校验 + model-tier + 深工程角色的方法(每次学习沉淀于此)。当要设计 OC 一源多手编译(materialize)、skill 校验门、或补深工程角色时用。
license: MIT
metadata:
  provenance: {derived_from: wshobson-agents, via: repo-learn}
  hermes:
    tags: [system, team-ops, reference-miner]
---

# learn-from-wshobson-agents — 从 wshobson/agents 挖物化 + 校验 + 工程角色

## 源速览
- **mined_for**:四面(命中最广)—— **materialize-method⭐** + **eval-method** + **team-ops-method** + **resource(role,skill)**(窄)。**status**:concepts-borrowed。**license**:MIT(生产级、可信,非清单堆)。
- 上游:`github.com/wshobson/agents`(镜像 `team/reference/wshobson-agents/`,ref cf6059d)。
- 一句话:一份 Markdown 源(`plugins/`)→ 5 个 harness(Codex/Cursor/OpenCode/Gemini/Copilot)各自原生产物的**转译器框架**——正对 OC「一源多手物化」的编译故事。⭐皇冠是 materialize,不是它的角色数量。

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
### 面 materialize-method → ADR   [**proposal-only**]
- 产出 ADR「一源多手 Agent 编译(graceful degradation)」:OC 把 roster-as-code 渲染到 CC + Hermes(+ 未来 Codex/Cursor)。借转译器**模式**(单源→per-harness backend),不照搬其 5-harness 具体。
- ⚠️**别过度工程**:OC 手故事未定前**先只对 Hermes 原型**,别一上来支持 Codex/Cursor/Gemini 全家桶。
### 面 eval-method → skill-eval-gate ADR   [**proposal-only**]
- 借 3 层(static 结构<2s / LLM-judge 4 维 / Monte-Carlo 50-100 次统计可靠性)+「每条 lint 附具体 fix」纪律,深化 `team/core/skills/skill-eval-gate.md`。
### 面 team-ops-method → roster model-tier ADR   [**proposal-only**]
- 4 档 model-tier(Opus=架构/安全 · inherit=复杂 · Sonnet=文档/测试 · Haiku=快操作)+ progressive disclosure(metadata→prompt→skill on-demand)记进 roster-config ADR(轻量,非全治理系统)。
### 面 resource(role,skill) → core   [**self-serve**]
- 深工程角色:`description` 重写成 OC 路由串(带【交付物】/【不做】),提 roster 建议(HITL)→ team-builder,带 provenance。过 `validate_roster` + 混淆矩阵查重。
- **SKIP**:所有业务/PM 角色(与 `agency-agents` 冗余)+ Copilot 产物 + 外部集成(Pensyve/qa-orchestra)。摄取前必审与 agency 重叠。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-01 首次建档(五手勘察):定 mined_for 四面;⭐materialize=最高价值(一源多手转译器=OC 编译蓝本,开 ADR、先原型 Hermes);eval 3 层 + team-ops model-tier 均 proposal-only;resource 仅窄取深工程角色(≥120 行+Capabilities),业务角色 SKIP(agency 冗余)。批判点:154/192 数量非价值,深度+OC-fit 才是。

## 流程
1. `team/reference/sync-source.sh wshobson-agents` 刷镜像(或确认已最新)。
2. 按【搜索方法】逐命中面定位(materialize 先看 tools/adapters + ARCHITECTURE)。
3. 按【融合方法】:materialize/eval/team-ops 三面→提 ADR(不自改 pipeline);resource 面→提 roster 建议(HITL,窄取深工程角色)。均带 provenance。
4. 把新映射/坑追加进【沉淀日志】。
