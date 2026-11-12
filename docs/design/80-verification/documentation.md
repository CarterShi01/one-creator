---
doc: design
title: "四层当前文档与维护合同"
status: current
summary: "README、Product、Handbook、Design 共享代码事实，分别拥有全景、产品承诺、用户旅程和实现解释；能力映射与本地链接门约束跨层引用。"
canon_ref: verification
last_reconciled: "2026-11-12"
owns: [documentation-governance]
---

# 四层当前文档与维护合同

术语索引：[Capability](../glossary.md#capability)、[Role](../glossary.md#role)、
[authority](../glossary.md#authority)、[canon](../glossary.md#canon)。

## 1. 同一个系统，四种阅读分辨率

| 层 | 读者问题 | 本层详细维护什么 | 不在本层重复什么 |
|---|---|---|---|
| [README](../../../README.md) | 这是什么，怎样获得，从哪里开始读？ | 最简全景、产品边界、安装入口、阅读导航 | 模块清单、完整用户教程、开发验证脚本 |
| [Product](../../product/README.md) | 为谁解决什么，当前提供到哪里？ | 定位、用户价值、当前能力、限制、成功标准 | 点击步骤、接口字段、部署实现 |
| [Handbook](../../handbook/README.md) | 我现在怎样完成一件事？ | 前置条件、可见入口、操作、完成标准、失败恢复 | 产品愿景、模块内部结构、尚无入口的未来旅程 |
| [Design](../README.md) | 上述行为在系统内部怎样实现？ | owner、结构、调用、数据、生命周期、失败合同、代码证据 | 产品承诺全文、用户操作全文、决策时间线 |

产品能力详细清单只在 Product 维护。它的每一行链接一个实际用户旅程和一个实现合同；其它三层通过链接
复用，不各自抄一份能力矩阵。词汇定义集中在[术语表](../glossary.md)，前端可见文案与技术标识在各自
合同中明确对应。

## 2. 当前状态的证据等级

四种陈述不能相互替代：

1. **已实现**：当前装配的代码、schema、路由或测试说明存在该行为；仅有文件不等于已装配。
2. **进入交付物**：bundle source manifest、前端构建集合、安装器与 workflow 证明它被打包；不能由源码存在推出。
3. **用户可用**：还满足当前发布通道、平台、身份、权限、配置与外部依赖条件。用户手册必须写出这些前提。
4. **不支持或受门禁限制**：明确失败关闭或入口不提供。声明、观测、contract 测试、候选包均不冒充线上验收。

发布配置说明“怎样发布”，不能证明发布主机当前有什么包；本机通过的测试也不能证明真实账户、服务器或
Agent 已经完成用户闭环。无法核实的部署现场不写成产品事实。

ADR 保存决策历史，Work 保存待完成工作；Brief、Research、Handoff 与测试报告不作为当前系统事实的根。
当前限制直接写支持条件和失败语义，不附带迁移经过或未来承诺。

## 3. 改动时同步哪一层

| 系统变化 | 必须核实的文档层 |
|---|---|
| 定位、系统边界、安装形态 | README + Product + 对应 Handbook + Design |
| 用户可见能力、权限、平台或可用性门改变 | Product 能力行 + Handbook 旅程/恢复 + Design owner 合同；影响全景时再改 README |
| 页面入口、按钮、步骤、帮助定位变化 | Handbook + Design 界面合同 + Handbook 构建集合/帮助映射；承诺改变时再改 Product |
| API、schema、数据权威、Worker 或模块内部机制改变 | Design + 就近 schema/manifest/测试；用户行为不变时不复制到上层 |
| 章节改名、合并、删除 | 所有入链、生成索引、能力映射、Handbook 集合和帮助链接 |
| 单纯决策原因或计划 | ADR 或 Work，不进入四层当前正文 |

## 4. 机器合同与人工核实

`docs/adr/design-branches.yaml` 声明九个分区及责任闭集。每区恰有一篇 canon；`owns` 每项只由一篇
负责。`docs/adr/design-doc.schema.json` 与 lifecycle validator 检查 frontmatter、分区、至少三个真实路径
锚点、术语链接及当前状态语言；生成器从章节 frontmatter 重建 Design 索引。

`docs/adr/scripts/check_current_system_docs.py` 检查四层入口、本地 Markdown 链接及标题锚点，并检查
Product 唯一的 `CAPABILITY-MAP` 表中每项都有 Handbook 旅程与 Design 合同。它不判断文字含义，也不探测外网。
`docs/adr/scripts/selftest_current_system_docs.py` 用隔离样例验证缺层、缺旅程、死链与错误标题能使检查失败。

Handbook 还必须通过自己的构建与内容集合测试。生成后重复生成应无内容变化；不能为了通过检查而删除证据、
放宽 schema 或把未完成行为写成成功。人工审阅负责核对能力、旅程与实现语义是否真的一致。

代码锚点：`docs/adr/scripts/check_current_system_docs.py:1`、
`docs/adr/scripts/selftest_current_system_docs.py:1`、`docs/adr/scripts/validate-adr.py:1`、
`docs/adr/scripts/gen-design-index.py:1`、`docs/adr/design-branches.yaml:1`、
`frontend/web/scripts/build-handbook.mjs:1`。
