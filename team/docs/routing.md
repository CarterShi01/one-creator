# Routing — 任务信号 → 角色 + 交接 + 护栏(创业团队版)

> **当前路由面 = Brain `team_surface` 返回的 Role 描述 + selector。**
> 规划 Role 可以用它做 dry-run，人确认后经 `team_commit` 写 WorkItem/Card。
> Hermes 原生 `kanban_decompose` 已退役，本表是人读速查、交接链与 HITL 护栏，
> 不是第二个路由 authority。
>
> 跨项目默认;具体项目的 task DAG 见该项目自己的 roadmap。
> 全景见 `.gen/TEAM.md`;能力真相源 `roster.yaml` + `roles/<role>.md`。借 squad `routing.md` 思路。

## 任务信号 → 角色
| 信号 | 角色 | division |
|---|---|---|
| 拆解/路由/升级/日报 | **cto**(只路由) | leadership |
| 选型 / 接口契约 / 架构 / 技术路线 | **architect**(先 writing-plans) | engineering |
| 后端实现 / provider 适配 / 规范化 / 编排网关 | **dev** | engineering |
| 前端 / Web / 移动端 | frontend | engineering |
| 测试 / 回归 / 闭环 smoke / 正确性 | **qa** | engineering |
| PR 安全 / secret / OWASP / 依赖 CVE | **security** | engineering |
| 独立代码评审(非自评) | code-reviewer | engineering |
| 部署 / 监控 / 回滚 | devops | engineering |
| 数据管线 / 数据质量 / (后续)微调 | data | data |
| 需求澄清 / 优先级 / 写票 | **pm** | product |
| UX/UI / 交互 / 视觉 | designer | design |
| 市场/用户/竞品/政策调研 | researcher | strategy |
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
dev ─▶ security ─▶ [code-reviewer] ─▶ qa ─▶ cto(创始人审批) ─▶ merge ─▶ [devops]
```
任一评审 block → 回 dev。**merge/发布永远等创始人 YES。**

## GTM/内容交接链
```
researcher(依据) ─▶ marketing-lead(策略) ─▶ content-writer(草稿) ─▶ social-media/seo(渠道)
                                                                              └─▶ 创始人审 ─▶ 发布(人工门)
```

## 护栏(硬规则)
- cto 只选 roster 中的真实 Role；Brain 对未知 assignee fail closed，绝不静默丢弃。依赖在 DAG 中显式表达，独立 lane 可并行。
- **不可逆/对外/花钱/合规 = 人工门(HITL)**,绝不让 hitl-assistant 自动执行:
  - 对外发布(social/content)· 销售承诺/签约(sales)· 财务动作(finance)· 部署/回滚(devops 先确认)· 法务/合规策略(legal=人)· 财税(accounting=人)。
- autonomy 是 Role 行为边界，不是启动器。CC/Codex 由手拉卡；Hermes Role 由 Gateway/cron/外部事件明确启动。
- 卡的存在不会自动启动 Hermes。执行者须经 Brain 取 context/lease，完成后经 `work_signal` 回写。
- 方向性/不可逆决策(选型、scope、品牌、定价)→ 升级 cto/创始人,别让 worker 拍。

## Human-only(不建 agent)
founder-ceo(方向/拍板/对外承诺/验收)· legal(民族语言内容监管/微信内容安全/个人语音数据/ICP 备案)· accounting(审计/税务)。见 `roles/_HUMAN.md`。
