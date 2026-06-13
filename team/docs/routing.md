# Routing — 任务信号 → 角色 + 交接 + 护栏(创业团队版)

> **ADR 0016:实际路由 = 原生 `kanban_decompose`**,它按每个 profile 的 `description`(由 `roster` 的
> does/owns/does_not 经 `gen-profiles.py` 生成)匹配任务到 assignee —— **本表不是路由器**。
> 本文件是 cto 拆解时的**人读参考**:① 信号→角色表(与描述一致的速查索引)+ ② **交接链** + ③ **HITL 护栏** +
> ④ human-only。其中 ②③④ 是**编排/流程知识、原生描述里没有**,才是本表真正的增量价值。
>
> 跨项目默认;具体项目的 task DAG 见该项目 roadmap(如 monge-ai `docs/roadmap-phase1.md`)。
> 全景见 `.gen/TEAM.md`;能力真相源 `roster.yaml` + `roles/<role>.md`。借 squad `routing.md` 思路。

## 任务信号 → 角色
| 信号 | 角色 | division |
|---|---|---|
| 拆解/路由/升级/日报 | **cto**(只路由) | leadership |
| 全局状态/所有权/容量/简报 | chief-of-staff | leadership |
| 选型 / 接口契约 / 架构 / 技术路线 | **architect**(先 writing-plans) | engineering |
| 后端实现 / provider 适配 / 规范化 / 编排网关 | **dev** | engineering |
| 微信小程序 / H5 / 前端展示 | frontend | engineering |
| 测试 / 回归 / 闭环 smoke / 正确性 | **qa** | engineering |
| PR 安全 / secret / OWASP / 依赖 CVE | **security** | engineering |
| 独立代码评审(非自评) | code-reviewer | engineering |
| 部署 / 监控 / 回滚 | devops | engineering |
| 纠错语料 / 数据质量 / (后续)微调 | data | data |
| **传统蒙文 编码/整形/转写/竖排** | **mongolist**(编码回归 block) | domain |
| 需求澄清 / 优先级 / 写票 | **pm** | product |
| UX/UI / 老年友好 / 竖排排版 | designer | design |
| 市场/用户/竞品调研 | market-researcher | gtm-marketing |
| 深度研究(选型/技术/政策背景) | researcher | strategy |
| 双语内容/种草/科普草稿 | content-writer | gtm-marketing |
| SEO / ASO / 关键词 | seo | gtm-marketing |
| 小红书/抖音/视频号/公众号 运营 | social-media | gtm-marketing |
| 转化/裂变/留存/增长实验 | growth | gtm-marketing |
| 品牌定位/营销策略/渠道统筹 | marketing-lead | gtm-marketing |
| 合作线索/商务方案草稿 | sales | gtm-sales |
| 成本/定价/runway/融资测算(草稿) | finance | ops-finance |
| 客服/意图分类/回复草稿 | support | ops-support |

## 研发交接链(dev 出 PR 后)
```
dev ─▶ [mongolist:编码审,若动文本/编码] ─▶ security ─▶ [code-reviewer] ─▶ qa ─▶ cto(创始人审批) ─▶ merge ─▶ [devops]
```
任一评审 block → 回 dev。**merge/发布永远等创始人 YES。**

## GTM/内容交接链
```
market-researcher/researcher(依据) ─▶ marketing-lead(策略) ─▶ content-writer(草稿) ─▶ social-media/seo(渠道)
                                                                              └─▶ 创始人审 ─▶ 发布(人工门)
```

## 护栏(硬规则)
- cto 只派给真实 profile(`hermes profile list`);**未知 assignee 被 dispatcher 静默丢弃**。依赖用 `parents=[...]`;独立 lane 并行。
- **不可逆/对外/花钱/合规 = 人工门(HITL)**,绝不让 hitl-assistant 自动执行:
  - 对外发布(social/content)· 销售承诺/签约(sales)· 财务动作(finance)· 部署/回滚(devops 先确认)· 法务/合规策略(legal=人)· 财税(accounting=人)。
- autonomy=autonomous 的角色(eng/research/编码审)可自跑到"产出+评审";autonomy=hitl-assistant 只产草稿、创始人拍板。
- 不创建 `ready` 卡除非 assignee+workdir 真实(dispatcher 扫所有看板会自动派,见记忆 `hermes-dispatcher-scans-all-boards`)。
- 方向性/不可逆决策(选型、scope、品牌、定价)→ 升级 cto/创始人,别让 worker 拍。

## Human-only(不建 agent)
founder-ceo(方向/拍板/对外承诺/验收)· legal(民族语言内容监管/微信内容安全/个人语音数据/ICP 备案)· accounting(审计/税务)。见 `roles/_HUMAN.md`。
