# `reference/skills/` —— 业界 ADR/PRD 写作 skill(借心智,不照搬)

> ⚠️ **冻结快照,非活参考。** 挖矿结论已落 [`docs/design/idp-standards-layer.md`](../../../../docs/design/idp-standards-layer.md) §9,
> 这里只留原文当对账证据;**不随上游更新、不在任何 CI 路径上**(`validate-adr.py` 的 SKIP 列表含 `/reference/`)。
> ADR 0086 复核后决定**保留不动**:§9 的结论(「OC ADR skill 已是业界超集」)直接支撑 0085
> 「凡 A2A 或 MCP 已有的一律不自造」的立场,删了对账链就断。

> records 标准"写作劳动"(skill)层的上游参考。**vendored 原文** + 一句"借什么"。
> 我们的 `team/core/skills/write-*.md` 综合这些结论,守 glue-only;**对账见** [`docs/design/idp-standards-layer.md`](../../../../docs/design/idp-standards-layer.md) §9。

| 文件 / 库 | 来源 | 借什么 | 与 OC 现状关系 |
|---|---|---|---|
| `ext-adr-everything-claude-code.md` | [affaan-m/everything-claude-code](https://github.com/affaan-m/everything-claude-code) `skills/architecture-decision-records` | 决策自动侦测信号 + MADR 模板(Context/Decision/Alternatives/Consequences)+ "approval 后才写" | **OC `write-adr-from-decision` 是它的超集**(多 Y-statement/AgDR provenance/design_refs/kanban 回链/CI);确认 OC ADR 目标 = 业界普适目标 |
| `ext-prd-generator-jamesrochabrun.md` | [jamesrochabrun/skills](https://github.com/jamesrochabrun/skills) `skills/prd-generator` | 7 个发现问题 + 13 段 PRD 结构 + 5 步工作流 | 备选 PRD 结构(较通用) |
| `ext-prd-writer-iannuttall.md` | [iannuttall/claude-agents](https://github.com/iannuttall/claude-agents) `agents/prd-writer` | 10 段 PRD + user story 带 US-NNN id + 可测验收 | 备选(agent 形态) |
| `../../../../team/reference/Product-Manager-Skills/` | [deanpeters/Product-Manager-Skills](https://github.com/deanpeters/Product-Manager-Skills)(52 技能框架,克隆在 team/reference/)| **金标准 `prd-development`**:8 阶段 PRD 工作流 + `template.md` + 示例;JTBD/OKR/epic-hypothesis/user-story+Gherkin/out-of-scope/metrics | **方法论与 OC `pm.md` 同源**(RICE/Given-When-Then/问题三件套/范围守门);`write-prd` skill 的主蓝本 |

**综合取向**(见 idp-standards-layer.md §9 对账):
- **ADR**:OC 现有 skill 已是业界超集 → **不替换**,只把 CI 的语义双向硬门降为 warning(业界无人做硬门)。
- **PRD**:OC 缺耐久 `docs/product/` 记录 → **采 deanpeters `prd-development` 的 8 阶段结构**为 `write-prd` skill 蓝本,叠 OC 的 schema+CI 形检 + frontmatter,落进 `docs/product/`。
