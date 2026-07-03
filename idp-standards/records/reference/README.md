# `idp-standards/records/reference/` —— 开源参考(借心智,不照搬)

> 同 `team/reference/` 的角色:records 标准的上游参考,**跟着消费者住**(不进 team/reference)。
> 收录分两档:**镜像源**(下表①,submodule + 注册表 + miner,定期挖)与**指针参考**(下表②,只留链接与结论)。

## ① 镜像源(miner 机制,ADR 0061 ⑥;形制照抄 team/reference)

真相在 [`sources.yaml`](sources.yaml)(过 `sources.schema.json`):每源 = `id/repository/ref/license/mined_for/status/miner_skill`。
两面分流(判据同 team 四面:产出是数据还是机器代码):**genre-template** = 文种模板/schema 蓝本 → `../templates/`(数据面·有门 promote)· **lifecycle-method** = 生命周期/治理机制想法 → 只提案出 ADR(机制面)。

| id | 命中面 | status | 一句话 |
|---|---|---|---|
| `spec-kit` | genre-template(spec/plan/tasks/checklist) | adopted | GitHub 官方 SDD 三件套=工作面模板底(不挖 CLI/slash/constitution) |
| `bmad` | genre-template(story/report)+ lifecycle-method | concepts-borrowed | story 上下文内嵌契约→tasks 模板;checklist→report;不挖 persona/编排(双面源,team 面另登记) |

- 刷镜像:`./sync-source.sh <id>`(或 `--all`)→ 拉上游 + 回写 ref;**上游 diff 经 `learn-from-<id>` miner 有门 re-promote,不自动跟随**。
- 加一源三步:① sources.yaml 注册 ② `git submodule add` 镜像 ③ 照 `team/reference/reference-miner-template.md` 写 miner skill。
- vendored 产物(`../templates/work/*.md`)头部带 provenance 注释(`source: <id>@<sha>:<path>`)。

## ② 指针参考(需要时再 vendored)

我们的 `schema/` + `scripts/` 已综合下列结论,守 glue-only 不引重型工具。

| 项目 | 借什么 | license |
|---|---|---|
| **[adr.github.io](https://adr.github.io/)** + **[MADR](https://adr.github.io/madr/)** | ADR 总入口 + Markdown 模板事实标准(我们 frontmatter 的结构来源) | CC/MIT |
| **[zircote/structured-madr](https://github.com/zircote/structured-madr)**(smadr.dev) | **YAML frontmatter + JSON Schema + GH Action validator** —— 我们 L3 标准化的直接参照 | MIT |
| **[egallmann/adr-architecture-kit](https://github.com/egallmann/adr-architecture-kit)** | project-scoped `validate` / `generate-architecture-index`(机器可查索引/registry)—— 想要更强 index 时接它 | OSS |
| **[me2resh / Agent Decision Records](https://www.me2resh.com/blog/agent-decision-records)** | **AgDR**:`agent/model/session/trigger` provenance + `depends_on/related_to` 图边 —— 我们 frontmatter 的 agent 维度来源 | spec |
| **[thomvaill/log4brains](https://github.com/thomvaill/log4brains)** | docs-as-code 知识库 + 可搜索时间线静态站(要站点再上,非必需) | Apache |
| **[joelparkerhenderson/architecture-decision-record](https://github.com/architecture-decision-record/architecture-decision-record)** | 模板/治理范式合集 | 多 |
| **[AgenticAKM](https://arxiv.org/html/2602.04445v1)**(arxiv) | 多 agent(extract/retrieve/generate/validate)协作产 ADR 质量更高 —— 脑侧 skill 取向 | 论文 |

**综合取向**:schema 采 Structured-MADR 思路 + 叠 AgDR provenance(已落 `schema/adr.schema.json`);index 先用自带 `gen-adr-index.py`,需要机器可查 registry 再接 adr-architecture-kit;要可读站点再上 Log4brains。
