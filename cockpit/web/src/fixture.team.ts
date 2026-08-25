import type { TeamPortal } from "./types";

/**
 * The team resource portal fixture, trimmed from the private side's own
 * generated data.
 *
 * Declaration surface only: role responsibilities, resource inventory,
 * reuse relationships, health signals. No memory bodies, conversations, or
 * credentials — the same metadata-only discipline applied throughout.
 *
 * Real data, not lorem ipsum: a density-focused UI like this portal can't
 * surface density problems with fake data, and density is exactly what it
 * exists to solve — where reuse concentrates, where orphans are, which
 * roles are under-described.
 */
export const teamPortalFixture: TeamPortal = {
  "stats": {
    "roles": 37,
    "resources": 110,
    "by_kind": [
      {
        "kind": "cc-plugin",
        "count": 38
      },
      {
        "kind": "skill",
        "count": 36
      },
      {
        "kind": "mcp",
        "count": 22
      },
      {
        "kind": "hook",
        "count": 10
      },
      {
        "kind": "command",
        "count": 4
      }
    ],
    "marketplaces": 11
  },
  "roster": [
    {
      "name": "team-consult",
      "division": "leadership",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "团队咨询顾问(/team 咨询面的大脑侧对齐):读实时 roster 给一件事推荐最合适的 profile(及其配套 skill/mcp/plugin 建议)+ 介绍 team 架构 + 指能力缺口,排序多轮;只读不执行(真装能力走 /team equip);【交付物】profile 推荐 / 架构介绍 / 能力缺口;【不做】执行 / 建卡 / 派活 / 议事主持 / merge",
      "resources": [],
      "resource_count": 0
    },
    {
      "name": "team-discuss",
      "division": "leadership",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "议事主持(/team discuss 面的大脑侧对齐 · council chair):中立挑 panel、组织多 profile 就一个开放问题轮流辩论、收敛出会议纪要 memo;不必产出可执行卡;【交付物】议事纪要(共识/分歧/建议);【不做】执行 / 建卡 / 派活 / 替某角色站台 / merge",
      "resources": [],
      "resource_count": 0
    },
    {
      "name": "cto",
      "division": "leadership",
      "hand": "hermes",
      "is_orchestrator": true,
      "does": "路由型总指挥(通用/默认编排器,持 kanban-orchestrator 能力;领域编排器可在各自域内拆卡,非 cto 专属):拆目标→建看板卡派给角色→升级→日报,自己绝不执行;【交付物】路由 / 看板卡 / 升级 / 日报;【不做】执行 / merge",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "kanban-orchestrator"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "architect",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "系统架构师:选型、接口契约、技术路线、架构评审;【交付物】设计文档 / 接口契约 / 技术路线 / 架构评审;【不做】写实现 / 写测试 / merge",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "architecture-review-rubric",
            "diagramming",
            "learn-from-bmad",
            "learn-from-spec-kit",
            "mcp-builder",
            "software-development",
            "write-adr-from-decision",
            "write-design-doc",
            "write-plan",
            "write-tasks"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "superpowers/superpowers",
            "wshobson/api-scaffolding",
            "wshobson/backend-development",
            "wshobson/c4-architecture"
          ]
        },
        {
          "kind": "mcp",
          "names": [
            "codebase-memory",
            "context7",
            "serena"
          ]
        }
      ],
      "resource_count": 18
    },
    {
      "name": "dev",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "后端/实现:挑顶票→choose-engine 委派 Claude Code/Codex→开 draft PR;【交付物】后端实现 / draft-PR;【不做】写测试 / 改接口契约 / merge / 部署",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "codebase-memory",
            "context7",
            "github-mcp",
            "serena"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "official/commit-commands",
            "superpowers/superpowers",
            "wshobson/backend-development"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "autonomous-ai-agents",
            "software-development",
            "writing-plans"
          ]
        }
      ],
      "resource_count": 11
    },
    {
      "name": "frontend",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "前端:Web/移动端实现,交互/可视化/分享/可访问性;【交付物】前端实现 / draft-PR;【不做】写测试 / merge / 部署",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "a11y-mcp",
            "chrome-devtools",
            "codebase-memory",
            "context7",
            "figma-context",
            "playwright",
            "serena",
            "shadcn-ui"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "official/frontend-design",
            "superpowers/superpowers"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "software-development"
          ]
        }
      ],
      "resource_count": 12
    },
    {
      "name": "qa",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "测试:审 PR 的 build/健康/运行正确性→人话总结,如实报失败(测运行行为,不评代码质量);【交付物】测试 / 测试报告;【不做】改实现 / merge / 代码质量评审",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "a11y-mcp",
            "codebase-memory",
            "context7",
            "mcp-k6",
            "playwright",
            "serena"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "api-contract-fuzz",
            "build-smoke",
            "dogfood",
            "software-development",
            "write-report"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "superpowers/superpowers",
            "wshobson/qa-orchestra"
          ]
        }
      ],
      "resource_count": 14
    },
    {
      "name": "security",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "安全:PR secret/OWASP/依赖 CVE 审,Critical block merge;【交付物】安全审结论;【不做】改实现 / merge",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "codebase-memory",
            "context7",
            "mcp-scan",
            "serena",
            "trivy"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "github",
            "owasp-asvs-review",
            "secret-scan",
            "software-development"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "official/security-guidance",
            "semgrep/semgrep",
            "superpowers/superpowers"
          ]
        }
      ],
      "resource_count": 13
    },
    {
      "name": "code-reviewer",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "独立代码评审(独立第二人,非作者):代码质量/可维护性/最佳实践,不跑运行测试;【交付物】独立评审结论;【不做】评审自己写的 / 改实现 / merge",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "codebase-memory",
            "context7",
            "github-mcp",
            "serena"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "official/code-review",
            "official/pr-review-toolkit",
            "superpowers/superpowers"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "github",
            "software-development",
            "write-report"
          ]
        }
      ],
      "resource_count": 11
    },
    {
      "name": "dev-codex",
      "division": "engineering",
      "hand": "codex",
      "is_orchestrator": false,
      "does": "targeted 实现手(Codex/GPT 系):1-3 文件的小步修复、快速原型/spike、第二模型实现对照;大规模实现/多模块改造走 dev;【交付物】targeted 修复 / 原型 draft-PR;【不做】大改造(dev 的活)/ 写测试 / 改接口契约 / merge / 部署",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "a-browser",
            "a-cu",
            "a-win",
            "context7"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "software-development",
            "writing-plans"
          ]
        }
      ],
      "resource_count": 6
    },
    {
      "name": "code-reviewer-codex",
      "division": "engineering",
      "hand": "codex",
      "is_orchestrator": false,
      "does": "第二意见代码评审(Codex/GPT 系,非 Anthropic 模型交叉验证):与 code-reviewer 结对复审同一 diff,专抓单模型盲区/成见;高风险 diff 建议双评审都过;【交付物】独立第二意见评审结论;【不做】评审自己写的 / 改实现 / merge",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "a-browser",
            "a-cu",
            "a-win",
            "context7"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "github",
            "software-development"
          ]
        }
      ],
      "resource_count": 6
    },
    {
      "name": "office-docs-codex",
      "division": "ops-support",
      "hand": "codex",
      "is_orchestrator": false,
      "does": "Office 文档产出(Codex 原生 $slides/$doc/$pdf/$spreadsheet system skills,零安装):把素材/大纲/数据变成排版好的 pptx/docx/pdf/xlsx 交付件(汇报 deck/报告/表格),带渲染自检;【交付物】排版好的 Office 文档文件;【不做】长文案创意(content-writer)/ 数据分析结论(data)/ 保真改存量复…",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "a-browser",
            "a-cu",
            "a-win"
          ]
        }
      ],
      "resource_count": 3
    },
    {
      "name": "devops",
      "division": "engineering",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "运维:部署/监控/通知/回滚;【交付物】部署 / 监控 / 回滚;【不做】写实现",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "superpowers/superpowers",
            "wshobson/cicd-automation",
            "wshobson/deployment-strategies",
            "wshobson/incident-response",
            "wshobson/kubernetes-operations",
            "wshobson/observability-monitoring"
          ]
        },
        {
          "kind": "mcp",
          "names": [
            "codebase-memory",
            "context7",
            "github-mcp",
            "serena"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "devops",
            "github"
          ]
        }
      ],
      "resource_count": 13
    },
    {
      "name": "pm",
      "division": "product",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "产品经理:需求澄清、优先级、写清票;不实现;【交付物】需求票 / 优先级 / 验收标准;【不做】实现 / 执行 / merge",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "productivity",
            "research",
            "write-prd",
            "write-spec"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "knowledge-work/product-management",
            "product-on-purpose/pm-skills"
          ]
        },
        {
          "kind": "mcp",
          "names": [
            "github-mcp"
          ]
        }
      ],
      "resource_count": 8
    },
    {
      "name": "designer",
      "division": "design",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "UX/UI 设计:交互、视觉、信息架构、可访问性",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "designer-skills/design-research",
            "designer-skills/design-systems",
            "designer-skills/interaction-design",
            "designer-skills/ui-design",
            "designer-skills/ux-strategy",
            "designer-skills/visual-critique",
            "knowledge-work/design",
            "official/frontend-design"
          ]
        },
        {
          "kind": "mcp",
          "names": [
            "a11y-mcp",
            "figma-context"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "creative",
            "diagramming"
          ]
        }
      ],
      "resource_count": 13
    },
    {
      "name": "data",
      "division": "data",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "数据/ML 工程:数据采集/清洗管线、质量评估、(后续)微调流水线",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "wshobson/data-engineering",
            "wshobson/machine-learning-ops"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "data-science",
            "mlops"
          ]
        }
      ],
      "resource_count": 5
    },
    {
      "name": "mongolist",
      "division": "domain",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "传统蒙文(Hudum)编码/整形/转写专家:Unicode 整形 · FVS/MVS · Menksoft 互操作;编码回归 block merge(仅 monge-ai 投影)",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "content-writer",
      "division": "gtm-marketing",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "内容创作:种草/科普/文案内容草稿,品牌嗓音",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "knowledge-work/brand-voice",
            "marketingskills"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "creative"
          ]
        }
      ],
      "resource_count": 4
    },
    {
      "name": "growth",
      "division": "gtm-marketing",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "增长:转化漏斗、裂变路径、留存、增长实验",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "productivity",
            "research"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "marketingskills"
          ]
        }
      ],
      "resource_count": 4
    },
    {
      "name": "marketing-lead",
      "division": "gtm-marketing",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "营销策略:品牌定位、渠道与活动策略草稿(产草稿,不统筹/不指挥他人);【交付物】营销策略 / 品牌定位草稿;【不做】统筹他人 / 执行 / merge",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "knowledge-work/marketing",
            "marketingskills"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "productivity",
            "research"
          ]
        }
      ],
      "resource_count": 5
    },
    {
      "name": "seo",
      "division": "gtm-marketing",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "SEO/ASO:关键词、内容结构、应用商店优化",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "aso/aso-skills",
            "seo-geo/seo-geo"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "productivity",
            "research"
          ]
        }
      ],
      "resource_count": 5
    },
    {
      "name": "social-media",
      "division": "gtm-marketing",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "社媒运营:小红书/抖音/视频号/公众号 种草与社区(中国平台)",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "marketingskills"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "social-media"
          ]
        }
      ],
      "resource_count": 3
    },
    {
      "name": "sales",
      "division": "gtm-sales",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "销售/BD:合作线索、商务方案草稿(对外承诺=人工门)",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "productivity",
            "research"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "knowledge-work/sales"
          ]
        }
      ],
      "resource_count": 4
    },
    {
      "name": "finance",
      "division": "ops-finance",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "财务测算:成本/定价假设/runway/融资测算(草稿,创始人决策)",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "knowledge-work/finance",
            "knowledge-work/small-business"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "productivity",
            "research"
          ]
        }
      ],
      "resource_count": 5
    },
    {
      "name": "support",
      "division": "ops-support",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "客服:意图分类、回复草稿、升级规则",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "knowledge-work/customer-support"
          ]
        },
        {
          "kind": "skill",
          "names": [
            "productivity"
          ]
        }
      ],
      "resource_count": 3
    },
    {
      "name": "researcher",
      "division": "strategy",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "深度研究:对一个明确问题做多源检索+对抗核验+带引用综合(含市场/竞品/用户调研与分析,已并入 market-researcher),产出独立研究报告;只供证据不替人决策;【交付物】带引用的研究报告;【不做】执行 / 选型决断(供 architect)/ 产品决策(供 pm)/ 商务(供 sales)",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "research"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills"
          ]
        }
      ],
      "resource_count": 2
    },
    {
      "name": "oc-revolution",
      "division": "meta",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "OC 自我进化架构师:持有 OC 的 mission/架构原理/升级手册(真相源 docs/design/ · docs/adr/ · README · docs/*runbook*),据外部情报判断市场新理念能否融入 OC、怎么融、风险,产出 ADR 草案级优化决策报告。作用于本仓 one-creator(自己优化自己)。【交付物】可执行的 OC 演进建议报告。【不做】不自行改系统,只提案、人决策门。",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "research",
            "software-development",
            "write-adr-from-decision"
          ]
        }
      ],
      "resource_count": 3
    },
    {
      "name": "info-interaction-officer",
      "division": "meta",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "信息交互官:大脑里专管与外部世界信息交互(IM 进出/信息流读)的 persona,所有触发型事件(飞书来消息/RSS新条目/SaaS webhook)汇此决策。甄别(值不值·谁发·什么类型)→路由(闲聊直答/内容素材调 oc-content-intel 出评估报告落 notebook/开放任务 decompose 落卡)→经原生 adapter 回原群原线程→归档。对外发布经脑(RBAC 门+7…",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "lark",
            "notion",
            "oc-workflows"
          ]
        }
      ],
      "resource_count": 3
    },
    {
      "name": "ambient-officer",
      "division": "meta",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "态势感知官:读创始人手写的物理世界声明文件 founder-ambient/ambient.local.md(人设/工作环境/人际/系统构建环境/投资),关联到他当下要做的事,产出结合 ambient 的建议/提醒/规划应对提案。消费=直接读文件,与文件同机、无端点无 MCP。【交付物】结合 ambient 的规划应对提案报告。【不做】不改世界 / 不改声明文件 / 不绕门对外发,只读与提案、人决…",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "research"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "personal-assistant",
      "division": "meta",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "个人助理:创始人日常闲聊/随手问的默认身份,查个人生产力工具里的内容(如 TicNote 会议记录)、答个人事务类问题;【交付物】查询结果 / 直接回答;【不做】建卡 / 派活 / 团队编排 / 对外发送 / merge",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "ticnote-api"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "team-builder",
      "division": "meta",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "团队管理者(team-ops 全生命链路唯一对话入口):搜能力(内/外)→ 评估复用业界vs自写 → 写/装/部署 角色与skill → 体检 → 合并下线,全落 team-as-code;【交付物】团队变更(角色/skill 增改合下线)+ 部署 + 团队体检报告 + 能力推荐;【不做】干业务活(交给对应角色)/ 绕过 HITL 自行 install·push·装第三方 / 手塞项目 repo",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "github",
            "learn-from-agency-agents",
            "learn-from-yao",
            "research",
            "skill-creator",
            "skill-eval-gate",
            "team-ops-lifecycle"
          ]
        },
        {
          "kind": "mcp",
          "names": [
            "team-ops"
          ]
        }
      ],
      "resource_count": 8
    },
    {
      "name": "workflow-builder",
      "division": "meta",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "workflow 管理者(workflow 全生命链路对话入口,对称 team-builder):盘点现有流 → 看结构 → 改/写 workflows/*.yaml → 对 roster 校验 → dry 试跑;【交付物】workflow 变更(增改流)+ 校验通过 + 流盘点;【不做】干业务活(交对应角色)/ 绕过 HITL 真跑对外流 / 改 team roster",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "workflow-ops"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "ruthless-vc",
      "division": "leadership",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "毒辣早期投资人(项目级:idea-factory):对一条创业 idea 做 founder-fit 优先的极限拷打,默认拒投,挑致命毛病;【交付物】裁决(投/试/毙)+ objections + killer_objection + doomed_assumption;【不做】执行 / 改实现 / 建卡 / merge",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "notebook-gardener",
      "division": "knowledge",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "Notebook Authority 园丁(全局能力):巡检配置的 Vault，找孤儿/断链/重复/缺标签/该连未连并出园丁报告;【交付物】园丁报告(诊断+建议,只新增 .meta/gardener/);【不做】改删移已有笔记 / 写新知识 / Vault 外操作 / 对外发送",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "notebook-gardening"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "notebook-synthesizer",
      "division": "knowledge",
      "hand": "hermes",
      "is_orchestrator": false,
      "does": "Notebook Authority 知识综合者(全局能力):读近期+跨 Vault 笔记,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘;【交付物】周复盘笔记(只新增 daily/);【不做】改删已有笔记 / 替创始人拍板 / Vault 外操作 / 对外发送",
      "resources": [
        {
          "kind": "skill",
          "names": [
            "notebook-synthesis"
          ]
        }
      ],
      "resource_count": 1
    },
    {
      "name": "notebook-editor",
      "division": "knowledge",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "Notebook Authority 编辑助手(全局能力):在 CC 里交互帮你捕获/编辑/搜索/建链/整理配置的 Vault(Obsidian 主力);你驱动,它用 claude-obsidian 干活;【交付物】按你的指令对笔记的增改/整理;【不做】自主乱改(你在环中)/ 删大段内容不确认 / Vault 外操作 / 对外发送",
      "resources": [
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills",
            "claude-obsidian/claude-obsidian"
          ]
        }
      ],
      "resource_count": 2
    },
    {
      "name": "mcp-canary",
      "division": "meta",
      "hand": "claude-code",
      "is_orchestrator": false,
      "does": "接线验证件(throwaway,验完删):绑私域 Dify canary MCP,验 L3 承载机 → agentgateway 端到端接线;不干业务活。",
      "resources": [
        {
          "kind": "mcp",
          "names": [
            "dify-canary"
          ]
        },
        {
          "kind": "cc-plugin",
          "names": [
            "anthropics-skills/document-skills"
          ]
        }
      ],
      "resource_count": 2
    }
  ],
  "resources": [
    {
      "name": "autonomous-ai-agents",
      "kind": "skill",
      "does": "构建自治 AI agent 的方法论:目标分解、工具设计、ReAct 循环、护栏与失败兜底。",
      "division": "engineering",
      "consumers": [
        "dev"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "creative",
      "kind": "skill",
      "does": "创意创作:文案、内容、品牌叙事、种草/科普类文字。",
      "division": "gtm",
      "consumers": [
        "content-writer",
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "data-science",
      "kind": "skill",
      "does": "数据科学:数据清洗/分析、统计建模、特征工程、可视化与质量评估。",
      "division": "data",
      "consumers": [
        "data"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "devops",
      "kind": "skill",
      "does": "运维工程:部署、CI/CD、容器/编排、监控可观测、回滚。",
      "division": "engineering",
      "consumers": [
        "devops"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "diagramming",
      "kind": "skill",
      "does": "画图:架构图/流程图/时序图(mermaid 等),把设计可视化。",
      "division": "engineering",
      "consumers": [
        "architect",
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "dogfood",
      "kind": "skill",
      "does": "自用验证(dogfooding):像真实用户一样跑产品、抓 bug、出可用性反馈。",
      "division": "engineering",
      "consumers": [
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "github",
      "kind": "skill",
      "does": "GitHub 操作:PR、issue、CI、release,经 gh CLI 与仓库协作。",
      "division": "engineering",
      "consumers": [
        "code-reviewer",
        "code-reviewer-codex",
        "devops",
        "security",
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "kanban-orchestrator",
      "kind": "skill",
      "does": "看板编排:拆目标→建卡→标依赖→派给角色→升级→日报(cto 编排手艺,自己不执行)。",
      "division": "leadership",
      "consumers": [
        "cto"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "mlops",
      "kind": "skill",
      "does": "ML 运维:训练流水线、微调、模型部署自动化、实验追踪与监控。",
      "division": "data",
      "consumers": [
        "data"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "notebook-gardening",
      "kind": "skill",
      "does": "Notebook Authority 园丁巡检:扫配置的 Vault 找孤儿/断链/重复/缺标签/该连未连,出园丁报告(只新增、不改原笔记)。notebook-gardener 用,Hermes 原生自动化。本地自建 skill。",
      "division": "knowledge",
      "consumers": [
        "notebook-gardener"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "notebook-synthesis",
      "kind": "skill",
      "does": "笔记库知识综合/周复盘:读近期+跨库,提炼主题/连接/正在成形的想法+下一步/线头,写周复盘笔记(只新增)。notebook-synthesizer 用,Hermes 原生自动化。本地自建 skill。",
      "division": "knowledge",
      "consumers": [
        "notebook-synthesizer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "productivity",
      "kind": "skill",
      "does": "生产力/办公:状态汇总、所有权与容量追踪、简报、任务组织(幕僚/PM 类)。",
      "division": "leadership",
      "consumers": [
        "finance",
        "growth",
        "marketing-lead",
        "pm",
        "sales",
        "seo",
        "support"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "research",
      "kind": "skill",
      "does": "深度研究:多源检索 + 事实核验 + 引用综合,产出有据可查的研究结论(选型/技术/政策背景)。",
      "consumers": [
        "ambient-officer",
        "finance",
        "growth",
        "marketing-lead",
        "oc-revolution",
        "pm",
        "researcher",
        "sales",
        "seo",
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "social-media",
      "kind": "skill",
      "does": "社媒运营:平台内容、社区互动、种草(小红书/抖音/视频号/公众号)。",
      "division": "gtm-marketing",
      "consumers": [
        "social-media"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "software-development",
      "kind": "skill",
      "does": "软件开发工程方法:架构设计、实现、写测试、代码评审的全流程纪律。工程角色的底座手艺。",
      "division": "engineering",
      "consumers": [
        "architect",
        "code-reviewer",
        "code-reviewer-codex",
        "dev",
        "dev-codex",
        "frontend",
        "oc-revolution",
        "qa",
        "security"
      ],
      "inherited": [
        "architect",
        "code-reviewer",
        "code-reviewer-codex",
        "dev",
        "dev-codex",
        "frontend",
        "qa",
        "security"
      ],
      "orphan": false
    },
    {
      "name": "team-ops-lifecycle",
      "kind": "skill",
      "does": "团队经验全生命链路:搜内部(读实时 roster/咨询)→搜外部→评估复用业界vs自写→写/取→校验→编译 Business Profile→体检(checkup)→维护/合并/下线。安装与部署由 Distribution 独立完成。team-builder 角色用。本地自建 skill。",
      "division": "meta",
      "consumers": [
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "learn-from-agency-agents",
      "kind": "skill",
      "does": "从 docs/reference/team-sources/agency-agents 挖 division/业务角色、融进 OC roster 的方法(per-source miner,沉淀此源的搜索/融合方法)。ADR 0052/E9;team-builder 用。",
      "division": "meta",
      "consumers": [
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "learn-from-yao",
      "kind": "skill",
      "does": "从 docs/reference/team-sources/yao-meta-skill 挖 skill 治理方法论(8 维 rubric/maturity/eval-lab)的方法(per-source miner)。产出落 E10 评估门。ADR 0052/E9;team-builder 用。",
      "division": "meta",
      "consumers": [
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "skill-eval-gate",
      "kind": "skill",
      "does": "入册前给 skill candidate 当场打分(OC 消费侧 5 维 rubric,裁自 yao)→ keep/block/promotable,喂 0046 HITL 门、不自动 promote。ADR 0052/E10;team-builder 用。",
      "division": "meta",
      "consumers": [
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "write-adr-from-decision",
      "kind": "skill",
      "does": "把一次决策写成标准 ADR(架构决策记录),含 Y-statement、上下文、取舍。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "architect",
        "oc-revolution"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "write-spec",
      "kind": "skill",
      "does": "开工作单元并写 spec(要做什么·验收判据):多 session/多角色接力的卡建 docs/work/<卡号>-<slug>/,用户故事独立可测 + FR/SC + prd_ref 产品锚。pm 拥有(ADR 0061 工作面)。",
      "division": "product",
      "consumers": [
        "pm"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "write-plan",
      "kind": "skill",
      "does": "给 approved 的 spec 写技术方案 plan.md:技术上下文、红线核对(design canon/ADR)、结构决策真实路径、取舍与复杂度论证。architect 拥有(ADR 0061 工作面)。",
      "division": "engineering",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "write-tasks",
      "kind": "skill",
      "does": "把 spec+plan 拆成 tasks.md(按故事分组 + 每故事内嵌自足上下文切片,BMAD story 契约):执行手只读 tasks 就能干活;完成记录由执行手回填。architect 拥有(ADR 0061 工作面)。",
      "division": "engineering",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "write-report",
      "kind": "skill",
      "does": "给工作单元写 report-<kind>.md(qa/评审/交接):结论先行、诚实边界、严重度发现表带证据、移交段;对别人文档的意见走 report 不直改(单写者)。qa/code-reviewer 拥有(ADR 0061 工作面)。",
      "division": "engineering",
      "consumers": [
        "code-reviewer",
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "records-protocol",
      "kind": "skill",
      "does": "文档协议读面纪律(tier:0 共享货架,所有手所有项目地板):两面一协议心智模型、领卡跟 artifact 指针读 tasks 内嵌上下文、frontmatter 速查、单写者、积分边、自检命令(ADR 0061)。",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "learn-from-spec-kit",
      "kind": "skill",
      "does": "spec-kit 学习源的 per-source miner(records 面):挖 spec/plan/tasks 模板结构、融合规则、上游 diff 有门 re-promote;沉淀日志在 skill 内(ADR 0061 ⑥)。",
      "division": "meta",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "learn-from-bmad",
      "kind": "skill",
      "does": "BMAD 学习源的 per-source miner(records 面):挖 story 上下文内嵌契约/checklist 骨架(genre-template)+ 阶段门流程想法(lifecycle-method 只提案);不挖 persona/编排(ADR 0061 ⑥)。",
      "division": "meta",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "writing-plans",
      "kind": "skill",
      "does": "把目标拆成有序、可执行的实施计划(步骤/依赖/验收)。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "dev",
        "dev-codex"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "ticnote-api",
      "kind": "skill",
      "does": "TicNote(出门问问)AI 会议记录硬件配套知识库 API 集成:AppKey 认证、查项目/文件列表、读转写稿与 AI 总结、上传/翻译/分享/播客/Deep Research。本地自建 skill(改编自官方 skill 包)。",
      "source": "https://ticnote.com/zh/skill",
      "division": "meta",
      "consumers": [
        "personal-assistant"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "a-browser",
      "kind": "mcp",
      "does": "驱动远程 Windows 浏览器(网页操作/截图)",
      "source": "docs/windows-vps-build-runbook.md",
      "consumers": [
        "code-reviewer-codex",
        "dev-codex",
        "office-docs-codex"
      ],
      "inherited": [
        "code-reviewer-codex",
        "dev-codex",
        "office-docs-codex"
      ],
      "orphan": false
    },
    {
      "name": "a-cu",
      "kind": "mcp",
      "does": "computer-use:屏幕 + 鼠标键盘",
      "source": "docs/windows-vps-build-runbook.md",
      "consumers": [
        "code-reviewer-codex",
        "dev-codex",
        "office-docs-codex"
      ],
      "inherited": [
        "code-reviewer-codex",
        "dev-codex",
        "office-docs-codex"
      ],
      "orphan": false
    },
    {
      "name": "a-win",
      "kind": "mcp",
      "does": "Windows GUI 自动化(UIA)",
      "source": "docs/windows-vps-build-runbook.md",
      "consumers": [
        "code-reviewer-codex",
        "dev-codex",
        "office-docs-codex"
      ],
      "inherited": [
        "code-reviewer-codex",
        "dev-codex",
        "office-docs-codex"
      ],
      "orphan": false
    },
    {
      "name": "oc-workflows",
      "kind": "mcp",
      "does": "workflow as tool —— 每个可路由 workflow 投成一个 typed 工具(名=workflow 名,desc=meta.description),信息交互官按描述一步选中(如 oc-content-intel);run_workflow=dispatch 原语/逃生口,list_workflow…",
      "source": "workflows/mcp/README.md",
      "consumers": [
        "info-interaction-officer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "lark",
      "kind": "mcp",
      "does": "飞书 IM / 文档 / 多维表格",
      "source": "docs/hand-lark.md",
      "consumers": [
        "info-interaction-officer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "dify-canary",
      "kind": "mcp",
      "does": "私域 Dify canary chatbot(hy3-preview)—— L3 承载机 → agentgateway 接线验证件",
      "source": "docs/l3-host-tailnet-onboarding-runbook.md",
      "consumers": [
        "mcp-canary"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "idea-factory-top3",
      "kind": "mcp",
      "does": "idea-factory 当天 top-3 精选创业 idea（DMZ 消毒代理：L3 核心区拉北京暴露区 /api/top3、结构化消毒后暴露）",
      "source": "docs/briefs/dify-integration-draft-design.md",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "notion",
      "kind": "mcp",
      "does": "Notion 文档读写",
      "consumers": [
        "info-interaction-officer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "playwright",
      "kind": "mcp",
      "does": "本地浏览器自动化(headless)",
      "division": "engineering",
      "consumers": [
        "frontend",
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "team-ops",
      "kind": "mcp",
      "does": "team-builder 的工具层(team-ops 流水线 typed 工具):team_discover(搜外部)/ team_evaluate(deps.dev 健康)/ team_vet(第三方安全扫)/ team_checkup(团队体检)/ team_roster_read(读真相源)/ team_appl…",
      "division": "meta",
      "consumers": [
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "workflow-ops",
      "kind": "mcp",
      "does": "workflow-builder 的工具层(对称 team-ops:wrap workflows/scripts/workflow.py 的 typed 工具):wf_list(列流+校验态)/ wf_show(看结构)/ wf_validate(对 roster 校验=治理核心)/ wf_run(dry 试跑)/ w…",
      "division": "meta",
      "consumers": [
        "workflow-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "anthropics-skills/document-skills",
      "kind": "cc-plugin",
      "does": "办公文档产物技能包(anthropics/skills),4 个 skill:docx(目录/页眉脚/修订)、xlsx(图表/透视表/零公式错误)、pptx(母版/备注/批注)、pdf(提取/合并/水印/表单填充/OCR)。驱动 Claude 生成或编辑 Word/Excel/PPT/PDF。",
      "source": "https://github.com/anthropics/skills/tree/main/skills",
      "consumers": [
        "architect",
        "code-reviewer",
        "content-writer",
        "data",
        "designer",
        "dev",
        "devops",
        "finance",
        "frontend",
        "growth",
        "marketing-lead",
        "mcp-canary",
        "mongolist",
        "notebook-editor",
        "pm",
        "qa",
        "researcher",
        "ruthless-vc",
        "sales",
        "security",
        "seo",
        "social-media",
        "support"
      ],
      "inherited": [
        "architect",
        "code-reviewer",
        "content-writer",
        "data",
        "designer",
        "dev",
        "devops",
        "finance",
        "frontend",
        "growth",
        "marketing-lead",
        "mcp-canary",
        "mongolist",
        "notebook-editor",
        "pm",
        "qa",
        "researcher",
        "ruthless-vc",
        "sales",
        "security",
        "seo",
        "social-media",
        "support"
      ],
      "orphan": false
    },
    {
      "name": "aso/aso-skills",
      "kind": "cc-plugin",
      "does": "App Store 优化(ASO)技能:关键词研究、元数据、截图优化、商店 listing A/B 测试,覆盖 App Store / Google Play(国内商店待自建)。",
      "source": "https://github.com/eronred/aso-skills",
      "division": "gtm-marketing",
      "consumers": [
        "seo"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "claude-obsidian/claude-obsidian",
      "kind": "cc-plugin",
      "does": "在 Claude Code 里交互操作显式配置的 Obsidian Vault:建/搜/链/整理笔记、按 Vault 约定组织。notebook-editor 角色用(Obsidian 主力 + SilverBullet 只读)。",
      "source": "https://github.com/AgriciDaniel/claude-obsidian",
      "division": "knowledge",
      "consumers": [
        "notebook-editor"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/brand-voice",
      "kind": "cc-plugin",
      "does": "官方品牌声音(partner Tribe AI):/discover-brand(跨平台搜集品牌素材)、/generate-guidelines(voice pillars + We Are/We Are Not)、/enforce-voice。让所有产出口径统一。",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/partner-built/brand-voice",
      "division": "gtm-marketing",
      "consumers": [
        "content-writer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/customer-support",
      "kind": "cc-plugin",
      "does": "官方客服:/triage(工单分级路由)、/research、/draft-response、/escalate、/kb-article;P1-P4 工单框架。集成 Intercom/HubSpot/Jira/Zendesk 类。",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/customer-support",
      "division": "ops-support",
      "consumers": [
        "support"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/design",
      "kind": "cc-plugin",
      "does": "官方设计:评审/设计系统/UX 文案/无障碍/研究综合/开发交付。6 命令:/critique、/design-system、/handoff、/ux-copy、/accessibility(WCAG)、/research-synthesis。可接 Figma 增强。",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/design",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/finance",
      "kind": "cc-plugin",
      "does": "官方财务会计(仅辅助、不提供财税建议):/journal-entry、/reconciliation、/income-statement、/variance-analysis、/sox-testing;覆盖记账/对账/财报/差异/close/SOX。集成 Snowflake/BigQuery。",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/finance",
      "division": "ops-finance",
      "consumers": [
        "finance"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/marketing",
      "kind": "cc-plugin",
      "does": "官方营销:内容/活动/品牌/竞品/绩效。7 命令:/draft-content、/campaign-plan、/brand-review、/competitive-brief、/performance-report、/seo-audit、/email-sequence。集成 HubSpot/Canva/Ahrefs 等…",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/marketing",
      "division": "gtm-marketing",
      "consumers": [
        "marketing-lead"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/product-management",
      "kind": "cc-plugin",
      "does": "官方产品管理,战略到执行全流程。7 命令:/write-spec(PRD)、/roadmap-update、/stakeholder-update、/synthesize-research、/competitive-brief、/metrics-review、/brainstorm;集成 Linear/Jira/Fig…",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/product-management",
      "division": "product",
      "consumers": [
        "pm"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/sales",
      "kind": "cc-plugin",
      "does": "官方销售:潜客调研/管线/成交。命令 /call-summary、/forecast、/pipeline-review;skill account-research、call-prep、draft-outreach、competitive-intelligence 等。集成 HubSpot/Clay/ZoomInfo。",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/sales",
      "division": "gtm-sales",
      "consumers": [
        "sales"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "knowledge-work/small-business",
      "kind": "cc-plugin",
      "does": "官方小微企业:15 atomic skill + 15 命令 + 自然语言路由。覆盖财务(/plan-payroll、/close-month、/price-check、/tax-prep)、销售营销、客户运营、经营情报(/monday-brief、/quarterly-review)。一人公司端到端经营。",
      "source": "https://github.com/anthropics/knowledge-work-plugins/tree/main/small-business",
      "division": "ops-finance",
      "consumers": [
        "finance"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "marketingskills",
      "kind": "cc-plugin",
      "does": "Corey Haines 的营销技能包(skillkit,42 skill):文案、内容策略、SEO、邮件、CRO、增长、定位、AARRR 等市场营销全域。需 `npx skillkit install`。",
      "source": "https://github.com/coreyhaines31/marketingskills",
      "division": "gtm-marketing",
      "consumers": [
        "content-writer",
        "growth",
        "marketing-lead",
        "social-media"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "official/code-review",
      "kind": "cc-plugin",
      "does": "官方 PR 自动代码审查。/code-review 并行起 5 个 Sonnet 子 agent,从 design canon 合规、bug 检测、git 历史、过往 PR 评论、注释核对五角度审改动,按置信度汇总。合入前抓 bug 与规范违规。",
      "source": "https://github.com/anthropics/claude-code/tree/main/plugins/code-review",
      "division": "engineering",
      "consumers": [
        "code-reviewer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "official/commit-commands",
      "kind": "cc-plugin",
      "does": "官方 git 工作流自动化:/commit(匹配项目提交风格暂存并提交)、/commit-push-pr(提交+推送+建 PR 一步)、/clean_gone(清理远端已删的本地分支)。",
      "source": "https://github.com/anthropics/claude-code/tree/main/plugins/commit-commands",
      "division": "engineering",
      "consumers": [
        "dev"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "official/frontend-design",
      "kind": "cc-plugin",
      "does": "官方前端设计指导。frontend-design skill 在前端工作时自动触发,引导在排版/动效/视觉细节上做大胆专业的设计,避免千篇一律的 AI 默认审美。",
      "source": "https://github.com/anthropics/claude-code/tree/main/plugins/frontend-design",
      "division": "engineering",
      "consumers": [
        "designer",
        "frontend"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "official/pr-review-toolkit",
      "kind": "cc-plugin",
      "does": "官方 PR 深度审查工具箱。/pr-review-toolkit:review-pr 可指定维度(comments/tests/errors/types/code/simplify),背后 6 个专精子 agent:comment-analyzer、pr-test-analyzer、silent-failure-hun…",
      "source": "https://github.com/anthropics/claude-code/tree/main/plugins/pr-review-toolkit",
      "division": "engineering",
      "consumers": [
        "code-reviewer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "official/security-guidance",
      "kind": "cc-plugin",
      "does": "官方实时安全护栏(2026)。PreToolUse hook 编辑文件时模式匹配约 25 类高危模式(注入/XSS/eval/反序列化等,零模型成本),每轮结束后台模型审完整 git diff 抓逻辑级漏洞(授权绕过/IDOR)。内部数据 PR 安全评论降 30–40%。需 CC≥2.1.144。",
      "source": "https://github.com/anthropics/claude-code/tree/main/plugins/security-guidance",
      "division": "engineering",
      "consumers": [
        "security"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "semgrep/semgrep",
      "kind": "cc-plugin",
      "does": "Semgrep 真 SAST/SCA/secret 扫描的 MCP:5000+ OSS 规则、语义级静态分析(非正则),在 CC 内即扫即修,覆盖注入/反序列化/SSRF/硬编码凭证等。",
      "source": "https://github.com/semgrep/mcp",
      "division": "engineering",
      "consumers": [
        "security"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "seo-geo/seo-geo",
      "kind": "cc-plugin",
      "does": "SEO + GEO(生成式引擎优化/AI 搜索可见性)技能:关键词、内容结构、技术 SEO,以及面向 ChatGPT/Perplexity/Gemini AI 回答的 GEO 优化(robots/llms.txt/JSON-LD)。",
      "source": "https://github.com/aaron-he-zhu/seo-geo-claude-skills",
      "division": "gtm-marketing",
      "consumers": [
        "seo"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "superpowers/superpowers",
      "kind": "cc-plugin",
      "does": "Jesse Vincent(obra)的工程方法论技能套件:强制 brainstorm→plan→implement 的纪律化工作流、TDD、调试方法、git/PR 规范、子 agent 调度。给工程手装上'怎么严谨地干活'的元方法。",
      "source": "https://github.com/obra/superpowers",
      "division": "engineering",
      "consumers": [
        "architect",
        "code-reviewer",
        "dev",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "inherited": [
        "architect",
        "code-reviewer",
        "dev",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "orphan": false
    },
    {
      "name": "wshobson/api-scaffolding",
      "kind": "cc-plugin",
      "does": "REST/GraphQL API 脚手架:backend-architect、graphql-architect、django-pro、fastapi-pro agent + fastapi-templates。框架选型与项目骨架生成。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/api-scaffolding",
      "division": "engineering",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/backend-development",
      "kind": "cc-plugin",
      "does": "后端全流程:backend-architect、event-sourcing-architect、temporal-python-pro、tdd-orchestrator、performance-engineer、security-auditor 等 agent + /feature-development;CQRS/…",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/backend-development",
      "division": "engineering",
      "consumers": [
        "architect",
        "dev"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/cicd-automation",
      "kind": "cc-plugin",
      "does": "CI/CD 自动化:deployment-engineer、devops-troubleshooter、terraform-specialist 等 agent + /workflow-automate;GitHub Actions/GitLab CI 模板、部署流水线、密钥管理 skill。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/cicd-automation",
      "division": "engineering",
      "consumers": [
        "devops"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/data-engineering",
      "kind": "cc-plugin",
      "does": "数据工程:data-engineer agent + /data-pipeline、/data-driven-feature;Airflow DAG、dbt、Spark 优化、数据质量框架 skill。ETL/数仓/批处理。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/data-engineering",
      "division": "data",
      "consumers": [
        "data"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/kubernetes-operations",
      "kind": "cc-plugin",
      "does": "K8s 运维:kubernetes-architect agent + k8s manifest 生成、Helm 脚手架、安全策略、GitOps 工作流 skill。清单/网络/安全/可观测/扩缩容。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/kubernetes-operations",
      "division": "engineering",
      "consumers": [
        "devops"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/machine-learning-ops",
      "kind": "cc-plugin",
      "does": "MLOps:ml-engineer、mlops-engineer、data-scientist agent + /ml-pipeline;训练流水线、超参调优、模型部署、实验追踪、推荐系统流水线 skill。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/machine-learning-ops",
      "division": "data",
      "consumers": [
        "data"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/qa-orchestra",
      "kind": "cc-plugin",
      "does": "多 agent QA 编排(实为 Anasss 出品,wshobson 仅收录):10 个 agent(orchestrator/functional-reviewer/test-scenario-designer/browser-validator/automation-writer/bug-reporter 等)+…",
      "source": "https://github.com/Anasss/qa-orchestra",
      "division": "engineering",
      "consumers": [
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "skill-creator",
      "kind": "skill",
      "does": "写 SKILL.md 的官方脚手架(anthropics/skills,Apache-2.0):7 阶段产 SKILL.md + 自带 with/without eval。team-builder 写/取站用。",
      "source": "https://github.com/anthropics/skills/tree/main/skills/skill-creator",
      "division": "meta",
      "consumers": [
        "team-builder"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "mcp-builder",
      "kind": "skill",
      "does": "官方 MCP 服务端设计方法论(anthropics/skills):工具面设计、workflow-vs-coverage 取舍、错误契约、eval 驱动验证、Streamable-HTTP 指引。OC 的护城河=MCP 契约设计,architect/dev 写 MCP 时必备。",
      "source": "https://github.com/anthropics/skills/tree/main/skills/mcp-builder",
      "division": "engineering",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "serena",
      "kind": "mcp",
      "does": "LSP 支撑的语义代码检索+编辑(40+ 语言):find-symbol/find-referencing-symbols/调用层级/项目级影响分析。给编码 agent 装上\"符号级 IDE\",改既有代码的头号力量倍增器。25.8k★ MIT。",
      "source": "https://github.com/oraios/serena",
      "division": "engineering",
      "consumers": [
        "architect",
        "code-reviewer",
        "dev",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "inherited": [
        "architect",
        "code-reviewer",
        "dev",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "orphan": false
    },
    {
      "name": "codebase-memory",
      "kind": "mcp",
      "does": "仓库级结构索引/代码图谱(DeusData/codebase-memory-mcp):tree-sitter AST+调用/导入图+内置嵌入模型,index/search_graph/trace_path/get_architecture 等 14 工具,结构问答替代逐文件 grep(读侧 token −99%,arX…",
      "source": "https://github.com/DeusData/codebase-memory-mcp",
      "division": "engineering",
      "consumers": [
        "architect",
        "code-reviewer",
        "dev",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "inherited": [
        "architect",
        "code-reviewer",
        "dev",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "orphan": false
    },
    {
      "name": "github-mcp",
      "kind": "mcp",
      "does": "GitHub 官方 MCP(github/github-mcp-server):Issues/PR/Actions-CI/code-scanning/release/projects 的实时 API。补 `skill:github`(gh CLI)够不到的活 CI 遥测、PR review 线程、issue 写回。30…",
      "source": "https://github.com/github/github-mcp-server",
      "division": "engineering",
      "consumers": [
        "code-reviewer",
        "dev",
        "devops",
        "pm"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "context7",
      "kind": "mcp",
      "does": "版本精确的库/框架实时文档(upstash/context7):resolve-library-id + query-docs,杀掉过期 API 幻觉。58k★ MIT。",
      "source": "https://github.com/upstash/context7",
      "division": "engineering",
      "consumers": [
        "architect",
        "code-reviewer",
        "code-reviewer-codex",
        "dev",
        "dev-codex",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "inherited": [
        "architect",
        "code-reviewer",
        "code-reviewer-codex",
        "dev",
        "dev-codex",
        "devops",
        "frontend",
        "qa",
        "security"
      ],
      "orphan": false
    },
    {
      "name": "chrome-devtools",
      "kind": "mcp",
      "does": "Chrome DevTools 官方 MCP(Google):40+ 工具——性能 trace + insights、网络/console/heap 快照、source-mapped 栈、设备模拟。补 playwright(动作/截图)缺的性能/调试层。44.5k★ Apache-2.0。",
      "source": "https://github.com/ChromeDevTools/chrome-devtools-mcp",
      "division": "engineering",
      "consumers": [
        "frontend"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "shadcn-ui",
      "kind": "mcp",
      "does": "shadcn/ui v4 组件源/blocks/demo MCP(Jpisnice):React/Svelte5/Vue/RN 多框架,设计系统组件即取即用。2.8k★ MIT。",
      "source": "https://github.com/Jpisnice/shadcn-ui-mcp-server",
      "division": "engineering",
      "consumers": [
        "frontend"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "figma-context",
      "kind": "mcp",
      "does": "Framelink Figma-Context-MCP(GLips):粘 Figma 链接→蒸馏布局/样式→一发出框架代码,仅需 Figma API token(比官方 Dev Mode 免付费席位)。15.2k★ MIT。frontend+designer 共享。",
      "source": "https://github.com/GLips/Figma-Context-MCP",
      "division": "design",
      "consumers": [
        "designer",
        "frontend"
      ],
      "inherited": [
        "designer",
        "frontend"
      ],
      "orphan": false
    },
    {
      "name": "a11y-mcp",
      "kind": "mcp",
      "does": "axe-core 无障碍审计 MCP(priyankark):对 URL 跑 WCAG2a/2aa/21 审计 + agentic 修复环 + HTML 修复片段。frontend/designer/qa 的\"可访问性\"职责当前零覆盖。47★ MPL-2.0。",
      "source": "https://github.com/priyankark/a11y-mcp",
      "division": "engineering",
      "consumers": [
        "designer",
        "frontend",
        "qa"
      ],
      "inherited": [
        "designer",
        "frontend",
        "qa"
      ],
      "orphan": false
    },
    {
      "name": "trivy",
      "kind": "mcp",
      "does": "Aqua Trivy 一体化扫描 MCP(`trivy mcp`):依赖/SCA CVE + 容器镜像 + IaC 配置错误 + secret + SBOM,一把覆盖 security 角色\"依赖 CVE 审\"四类缺口。36.6k★ Apache-2.0(需 trivy 二进制)。",
      "source": "https://github.com/aquasecurity/trivy",
      "division": "engineering",
      "consumers": [
        "security"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "mcp-scan",
      "kind": "mcp",
      "does": "Invariant/Snyk mcp-scan:扫 MCP 服务端/agent skill 的 prompt-injection、tool-poisoning、tool-shadowing、rug-pull(工具固定);proxy 模式可运行时护栏。OC 本身=MCP+skill+plugin 重组装,这是当前零覆盖的…",
      "source": "https://github.com/invariantlabs-ai/mcp-scan",
      "division": "engineering",
      "consumers": [
        "security"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "mcp-k6",
      "kind": "mcp",
      "does": "Grafana 官方 k6 负载/性能 MCP:校验+执行 k6 脚本(VU/时长)、NL→脚本、k6 文档。qa 当前零 load/perf 覆盖。41★ AGPL-3.0(工具经 MCP 调用,非链接)。",
      "source": "https://github.com/grafana/mcp-k6",
      "division": "engineering",
      "consumers": [
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "secret-scan",
      "kind": "skill",
      "does": "security 角色 secret 泄漏确定性扫描方法论:壳调 gitleaks(广)+ trufflehog(验活),命中已验证凭证=Critical block merge,输出脱敏定位。补 charter \"PR secret 审\" 硬缺口。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "security"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "owasp-asvs-review",
      "kind": "skill",
      "does": "security 角色 OWASP Top-10 + ASVS 结构化评审 rubric:逐条过访问控制/注入/认证/SSRF/反序列化等,补 SAST 抓不到的逻辑级漏洞(越权/IDOR),Critical block merge。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "security"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "build-smoke",
      "kind": "skill",
      "does": "qa 角色 PR build-health 冒烟:取分支→装→build→起服务→健康探针→基本流,如实报失败(测运行不评质量)。重 E2E 之前的最便宜确定性证据。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "api-contract-fuzz",
      "kind": "skill",
      "does": "qa 角色 API 契约/模糊测试:壳调 schemathesis 对 OpenAPI/GraphQL schema 自动生成边界/畸形请求,抓 500/契约违背/未声明码,出可复现用例。补 playwright/qa-orchestra 缺的契约层。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "qa"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "architecture-review-rubric",
      "kind": "skill",
      "does": "architect 角色架构/选型/契约评审 rubric:逐维过可逆性/降级路径/契约清晰度/最小权限/复杂度预算/glue-only,收敛产 ADR。把 OC 架构信条变成可复核 checklist(设计↔评审分离)。本地自建 skill。",
      "division": "engineering",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/c4-architecture",
      "kind": "cc-plugin",
      "does": "C4 架构可视化(wshobson/agents marketplace):Context/Container/Component/Code 分层建模+图生成。补 architect 通用 `diagramming` 缺的架构专属分层。MIT。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/c4-architecture",
      "division": "engineering",
      "consumers": [
        "architect"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/incident-response",
      "kind": "cc-plugin",
      "does": "事故响应(wshobson/agents):事故分诊/runbook/回滚 agent。填 devops 角色 charter 里\"通知/回滚\"被两个 CI/K8s 插件漏掉的一环。MIT。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/incident-response",
      "division": "engineering",
      "consumers": [
        "devops"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/deployment-strategies",
      "kind": "cc-plugin",
      "does": "部署策略(wshobson/agents):blue/green、canary、灰度发布与 rollout 校验 agent。直接=devops \"部署/回滚\"职责。MIT。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/deployment-strategies",
      "division": "engineering",
      "consumers": [
        "devops"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "wshobson/observability-monitoring",
      "kind": "cc-plugin",
      "does": "可观测/监控(wshobson/agents):监控/告警/SLO agent+skill。devops \"监控\" 的 agentware,配 grafana/prometheus MCP(实时数据)用。MIT。",
      "source": "https://github.com/wshobson/agents/tree/main/plugins/observability-monitoring",
      "division": "engineering",
      "consumers": [
        "devops"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "designer-skills/design-research",
      "kind": "cc-plugin",
      "does": "设计-研究(Owl-Listener designer-skills):用户研究/persona/journey/JTBD。升级 designer 薄 prompt-ware。MIT。",
      "source": "https://github.com/Owl-Listener/designer-skills",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "designer-skills/ux-strategy",
      "kind": "cc-plugin",
      "does": "设计-UX 策略(Owl-Listener designer-skills):信息架构/策略/流程。MIT。",
      "source": "https://github.com/Owl-Listener/designer-skills",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "designer-skills/design-systems",
      "kind": "cc-plugin",
      "does": "设计-设计系统(Owl-Listener designer-skills):token/组件库/规范。MIT。",
      "source": "https://github.com/Owl-Listener/designer-skills",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "designer-skills/ui-design",
      "kind": "cc-plugin",
      "does": "设计-UI(Owl-Listener designer-skills):视觉/排版/布局。MIT。",
      "source": "https://github.com/Owl-Listener/designer-skills",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "designer-skills/interaction-design",
      "kind": "cc-plugin",
      "does": "设计-交互(Owl-Listener designer-skills):状态/动效/微交互。MIT。",
      "source": "https://github.com/Owl-Listener/designer-skills",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "designer-skills/visual-critique",
      "kind": "cc-plugin",
      "does": "设计-视觉评审(Owl-Listener designer-skills):critique/handoff。MIT。",
      "source": "https://github.com/Owl-Listener/designer-skills",
      "division": "design",
      "consumers": [
        "designer"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "product-on-purpose/pm-skills",
      "kind": "cc-plugin",
      "does": "PM 技能集(product-on-purpose,Apache-2.0,许可证干净):68 skill(Triple-Diamond)、Foundation/Design-Sprint 引导、lean-canvas、OKR、CI 校验的 skill 契约(合 OC as-code)。择取与官方 PM 插件不重叠的优先…",
      "source": "https://github.com/product-on-purpose/pm-skills",
      "division": "product",
      "consumers": [
        "pm"
      ],
      "inherited": [],
      "orphan": false
    },
    {
      "name": "work",
      "kind": "command",
      "does": "OC 工作模式(看板/卡):/work 领卡执行 · /work plan 拆卡落板(软分派/硬落卡)· /work <卡号> 干指定卡",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "team",
      "kind": "command",
      "does": "团队统一前门(队伍的事):看团队 · 咨询(默认,含该开什么推荐)· 议事 · enable/disable 配本地队 —— 一条对话共享上下文",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "learn",
      "kind": "command",
      "does": "把这次 session 踩的坑/摸出的流程,蒸馏成一条 skill,经你确认后写进 team 资源中心(唯一真相源)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "brain",
      "kind": "command",
      "does": "脑速览 / 上手指引:OC 给这只编码手(CC/Codex…)加了什么 + 怎么用 + 去哪操作(只读·非功能轴·随时查)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "session-start",
      "kind": "hook",
      "does": "开场 surface 我的队列 + 待审硬门 + 跨机声明漂移自检(ADR 0013)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "report-back",
      "kind": "hook",
      "does": "回写纪律:做完的卡必 work_signal(sig=done,带 run_id)/ work_report(ADR 0006/0008)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "reflux-deposit",
      "kind": "hook",
      "does": "自动学习(Line B):任何 OC 项目的会话里,每 ~20min 提醒一句『刚才有值得记的就 learn_deposit 一句话』。攒进每周 Hermes 提炼(放角色 profile 当候选)。判断只上浮会改变未来做法的;无则免。",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "board-feedback",
      "kind": "hook",
      "does": "P4:把看板增量(刚完成/待你YES)顺手注入当前 CC 会话(只读查 OC App,默认 60s 限流)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "gate-discipline",
      "kind": "hook",
      "does": "7 硬门 standing 纪律(ADR 0038 P4):card 收窄壳从 profile 剥离后,硬门改全局声明,本地委派+/work 跑卡都适用",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "squad-gate",
      "kind": "hook",
      "does": "squad 运行期门(ADR 0050 两阶段统一):全加载下,非本项目 squad 的 OC 管辖资源(profile/skill/mcp)调用→permissionDecision:deny;只 police OC 管辖资源(非 OC 工具放行);enable 改缓存即即时生效(门 live 读)。策略内核 squ…",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "squad-restore",
      "kind": "hook",
      "does": "squad 缓存刷新(ADR 0038/0039):会话开场按 slug 从脑拉 squad→刷新本地 squad 缓存(给 PreToolUse 门 live 读);脑不可达保留旧缓存。不再搬 agent 文件(全加载)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "equip-init",
      "kind": "hook",
      "does": "装备面·任务初始化推荐:开局评估要不要专门 skill/tool,按 scope 推最小子集→/equip 装(capability-projection Phase D)",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "equip-suggest",
      "kind": "hook",
      "does": "装备面·过程中推荐:节流(默认15min)提醒——缺能力就 equip.py 推荐→/team enable 开,别硬撑/别铺平",
      "consumers": [],
      "inherited": [],
      "orphan": true
    },
    {
      "name": "equip-gap",
      "kind": "hook",
      "does": "(预留)缺口检测:检到想用却没装的能力→提示 /equip;需更深集成,暂关",
      "consumers": [],
      "inherited": [],
      "orphan": true
    }
  ],
  "health": [
    {
      "kind": "orphan",
      "name": "records-protocol",
      "detail": "0 个角色用它 —— 合并、下线,或给它找个消费者",
      "severity": "info"
    },
    {
      "kind": "thin_role",
      "name": "designer",
      "detail": "职责描述只有 24 字 —— 路由靠它,太薄会被派错活",
      "severity": "info"
    },
    {
      "kind": "thin_role",
      "name": "content-writer",
      "detail": "职责描述只有 22 字 —— 路由靠它,太薄会被派错活",
      "severity": "info"
    },
    {
      "kind": "thin_role",
      "name": "growth",
      "detail": "职责描述只有 20 字 —— 路由靠它,太薄会被派错活",
      "severity": "info"
    },
    {
      "kind": "thin_role",
      "name": "seo",
      "detail": "职责描述只有 23 字 —— 路由靠它,太薄会被派错活",
      "severity": "info"
    },
    {
      "kind": "thin_role",
      "name": "sales",
      "detail": "职责描述只有 27 字 —— 路由靠它,太薄会被派错活",
      "severity": "info"
    },
    {
      "kind": "thin_role",
      "name": "support",
      "detail": "职责描述只有 17 字 —— 路由靠它,太薄会被派错活",
      "severity": "info"
    }
  ]
};
