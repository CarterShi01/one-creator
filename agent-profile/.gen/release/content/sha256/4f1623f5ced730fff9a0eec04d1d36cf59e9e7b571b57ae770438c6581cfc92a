---
name: learn-from-spec-kit
description: 从 project/documents/reference/spec-kit 挖工作面文种模板(spec/plan/tasks/checklist 结构)、融进 OC Project/WorkItem 文档标准的方法(每次学习沉淀于此)。上游 sync 后模板有 diff、或要为新文种找结构蓝本时用。
license: MIT
metadata:
  provenance: {derived_from: spec-kit, via: repo-learn}
  hermes:
    tags: [system, records, reference-miner]
---

# learn-from-spec-kit

## 源速览
- mined_for:`genre-template`(kinds: spec/plan/tasks/checklist)· status: adopted · MIT · github.com/github/spec-kit
- 一句话:GitHub 官方 SDD 框架,spec→plan→tasks 文档链的事实标准形状;多手原生(CC/Codex/Cursor/Gemini)。
- 注册表:`project/documents/reference/sources.yaml`(Project documents 两面,非 team 四面)。

> **records 两面(判据与 team 四面同源:产出是数据还是机器代码)**:
> **genre-template** = 文种模板/schema 蓝本 → `workitem/materialize/templates/single/`(**数据面 · 有门 promote**,不改 validator/生命周期机器)。
> **lifecycle-method** = 生命周期/治理机制想法 → **只提案出 ADR**(本源未命中此面)。

## 🔍 搜索方法(怎么在这个 repo 里找)
### 面 genre-template(→ templates/work/)
- 模板正主全在 `templates/{spec,plan,tasks,checklist}-template.md`——这是唯一要看的目录。
- 噪音/陷阱(**0061 硬边界,别挖**):
  - `src/` + `templates/commands/` = specify CLI 与 slash 命令层(撞 OC `/work` 面);
  - `constitution-template.md` = 项目宪法(职能 OC 已有 = CLAUDE.md + product/ + design/,再引 = 第二真相源撞 canon 铁律);
  - 模板里的 `__SPECKIT_COMMAND_*__` 占位符、`.specify/` 路径约定 = 它 CLI 的私有协议,adapt 时全部剥掉;
  - `vscode-settings.json`、docs/ = 工具链外围,无关。

## 🔗 融合方法(怎么映进 OC records 协议)
### 面 genre-template → templates/work/   [**有门 promote**]
- 映射规则(2026-07-04 首挖定,变更须记沉淀日志):
  - 结构保留:用户故事分优先级 + 每故事**独立可测** + Given/When/Then 验收;`FR-NNN` 功能需求;`SC-NNN` 可度量成功判据;plan 的技术上下文清单 + 复杂度追踪表(违背才填);tasks 的 `[ID][P?][US?]` 格式 + phase 分组 + checkpoint。
  - 强制替换:英文说明→中文;`Status: Draft` 行→OC frontmatter(`doc/title/status/owner/workitem_ref/summary`,status 枚举 draft|approved|in-progress|done|integrated);`specs/[###-feature]/` 路径→`work://<project>/<unit>/context/`;Constitution Check→红线核对(CLAUDE.md 总纲 + 相关 design canon + ADR 红线);spec 增设 §0 产品锚(`prd_ref` 强制)。
  - `[NEEDS CLARIFICATION: …]` 惯例保留(译作`[待澄清: …]`)——它是防"agent 编造需求"的关键机制。
- 落点:`workitem/materialize/templates/single/*.md`,每份头部带 provenance 注释(`source: spec-kit@<sha>:<path>`);过 validate-adr + selftest;**promote 永远 人工评审**。

## 📓 沉淀日志(历次学习的决策/坑/映射规则)
- 2026-07-04(G1 首挖,ADR 0061):vendor spec/plan/tasks 三件套 @ bba473c → templates/work/{spec,plan,tasks}.md;tasks 融入当时评估的 story 自足契约;checklist-template 未单独 vendor,其"按维度逐条勾"骨架并进 report 模板。坑:tasks-template 里大段 SAMPLE TASKS 注释块是给它 CLI 的生成指令,adapt 时改写成给手的填写说明,不能原样留(手会照抄样例任务)。

## 流程
1. `project/documents/reference/sync-source.sh spec-kit` 刷镜像(或确认已最新)
2. `git -C project/documents/reference/spec-kit diff <旧ref>..HEAD -- templates/` 看上游模板动了什么
3. 按【融合方法】判断:结构性改进 → 改写进 templates/work/ 对应文件(保留 OC frontmatter/中文/prd_ref 门),更新 provenance 注释里的 sha;CLI 私有协议变动 → 忽略
4. 跑 `validate-adr.py` + doc-lifecycle selftest 绿;提交(镜像 gitlink + sources.yaml ref + 模板一起)
5. 把这次的新方法/坑追加进【沉淀日志】← 不可省

## 纪律(承 records/reference/sources.yaml 头注)
- **引用不吞并**:产出落 `workitem/materialize/templates/single/`,不回写镜像内部。
- **只挖不跑**:不装不跑 specify CLI;要跑才进 vendor/(ADR 0049 D6)。
- **不自动跟随上游**:模板是承重 prompt,上游 diff 经本 skill 判断 + 创始人点头才 re-promote。
