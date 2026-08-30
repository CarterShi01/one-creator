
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
const teamPortalFixture = {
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


function fixtureInfra(groups) {
  return groups.map((group) => ({
    ...group,
    items: group.items.map((item) => ({
      // the two relation-derived fields default so ~50 literals need not each be
      // edited; the default is an empty array, and empty expectations happens
      // to mean "nobody is watching," which is true of sample data that never
      // ran a health check — a few entries below give explicit sample values
      expectations: [],
      impacted_capabilities: [],
      ...item,
      ref: `${group.category === "机器" ? "machine" : group.category === "手" ? "hand" : "infra"}://${item.name}`,
    })),
  }));
}

/**
 * The M1 fixture: real data samples, not lorem ipsum, drawn from the repo's
 * own truth sources.
 *
 * Normalization notes, left for the backend adapter, not frontend work: the
 * infra scanner emits English keys while the contract's InfraCategory is a
 * fixed enum — the mapping happens on the API side, and the frontend
 * consumes the contract shape; a presence field is a free-text note upstream
 * but a boolean in the contract, normalized the same way.
 *
 * A live cockpit API endpoint will replace this file; until then it is the
 * sole data source.
 */
const authorityData = {
  observed_at: "2026-07-26T02:10:00+08:00",

  sources: {
    kanban: { ok: true },
    health: { ok: true },
    team: { ok: true },
    memory: { ok: true },
    notebook: { ok: true },
    focus: { ok: true },
    usage: { ok: false, detail: "gateway_scrape 探头无产出(ADR 0059 死件);成本只剩 hermes 那一路" },
    records: { ok: true },
    workitems: { ok: true },
    tasks: { ok: true },
    task_legacy: { ok: true },
  },

  focus: {
    mainline: "OC Cockpit Phase 1 落地",
    weekly: ["oc-cockpit 前端 v2 M1–M4", "线 B 公网端点落 oc-cockpit", "infra recon 补齐硬件/账号"],
    notdoing: ["飞书推送", "秒级实时", "work 看板实时同步"],
  },

  // the area layer, the denominator of attention: seven entries, matching the
  // private-side areas declaration one for one.
  //
  // not trimmed down to "just enough to exercise a branch": the area count
  // is a fixed size in its own right, so seven areas means seven cards. A
  // fixture with only four would make the offline state look like this layer
  // is unfinished, when a fixed count is exactly the property it most needs
  // to make visible at a glance.
  //
  // each entry still carries its own render branch: one has an actual share
  // with high mismatch (colored mismatch); one has a null actual share
  // (uncomputable on the private side), rendered as a dash rather than zero;
  // three have zero budget with first-class objects but no backing project
  // (objects_backed: false) — a declaration landed before any project backs
  // it, exactly the gap the areas migration discipline needs to surface; one
  // is paused (the collapsed-section branch)
  areas: [
    {
      slug: "venture", title: "创业变现", budget: 50,
      why: "OC 要活下去必须有真实外部用户;没有外部用户,所有架构判断都只是自洽,不是正确。",
      standard: "每个季度至少有一条能收钱的线在往前走,且它不依赖烧钱买量。",
      actual_share: 18.2, mismatch: 31.8, level: "high", basis: "cards-only",
      status: "active",
      objects: ["Signal", "Idea", "Opportunity", "Bet", "Experiment", "Outcome"],
      objects_backed: true,
      goals: ["first-3-users"],
      projects: ["monge-ai", "idea-factory"],
      attention: { severity: "high", note: "欠投:配额 50 vs 实际 18.2(错配 31.8pt,基准 cards-only)" },
    },
    {
      slug: "amplifier", title: "放大器(OC)", budget: 0,
      why: "OC 是放大其余领域的手段,但放大器本身不能吞掉被放大的事情。",
      standard: "OC 每周至少省下比它消耗更多的时间。",
      actual_share: null, mismatch: null, level: null, basis: "cards-only",
      status: "active",
      objects: ["Project", "WorkItem", "Decision", "Outcome"],
      objects_backed: true,
      goals: ["explain-every-layer"],
      projects: ["one-creator"],
    },
    {
      slug: "growth", title: "认知成长", budget: 30,
      why: "长期复利来自在人与 Agent 协作边界上管理上下文的能力。",
      standard: "每月至少发生一次结构性认知变化。",
      actual_share: 4.1, mismatch: 25.9, level: "warn", basis: "cards-only",
      status: "active",
      objects: ["Goal", "Habit", "Reflection", "Skill"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "high", note: "占着 30% 配额却没有活目标 —— 要么给它一个目标,要么把配额让出来" },
    },
    {
      slug: "network", title: "人脉渠道", budget: 0,
      why: "渠道是这台放大器借不来也造不出的输入,只能被持续经营。",
      standard: "每月至少与关键渠道人脉有一次实质接触。",
      actual_share: 0, mismatch: 0, level: "ok", basis: "cards-only",
      status: "active",
      objects: ["Contact", "Touchpoint", "Ask"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "info", note: "声明了 Contact / Touchpoint / Ask 但没有项目在做 —— 只有名字,没有底座" },
    },
    {
      slug: "runway", title: "财务跑道", budget: 0,
      why: "跑道长度决定了还能做多少次真实实验。",
      standard: "跑道与各类敞口不越过自定阈值。",
      actual_share: 0, mismatch: 0, level: "ok", basis: "cards-only",
      status: "active",
      objects: ["Runway", "Position", "Threshold"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "info", note: "声明了 Runway / Position / Threshold 但没有项目在做 —— 只有名字,没有底座" },
    },
    {
      slug: "health", title: "健康精力", budget: 0,
      why: "一人系统里唯一不可替换的生产资料是身体与每天的精力。",
      standard: "运动、睡眠与精力维持在可持续水平。",
      actual_share: 0, mismatch: 0, level: "ok", basis: "cards-only",
      status: "active",
      objects: ["Metric", "Habit", "Checkup"],
      objects_backed: false,
      goals: [],
      projects: [],
      attention: { severity: "info", note: "声明了 Metric / Habit / Checkup 但没有项目在做 —— 只有名字,没有底座" },
    },
    {
      slug: "learning", title: "信息摄入", budget: 20,
      why: "输入决定判断质量,停止摄入就是用旧地图走新路。",
      standard: "每周至少一条新信息进入 notebook,并在后续决策中被真正引用。",
      actual_share: 12.0, mismatch: 8.0, level: "ok", basis: "cards-only",
      status: "paused",
      objects: ["Source", "Note", "Digest"],
      objects_backed: false,
      goals: ["weekly-intake"],
      projects: [],
    },
  ],

  // the goal layer no longer holds budget/share. Three entries, three
  // branches: one running normally with a project attached; one with no
  // project working on it, the "goal in name only" branch; one with an
  // expired horizon, the overdue-wording branch
  goals: [
    {
      slug: "first-3-users", title: "拿到 3 个外部真实用户", area: "venture",
      why: "外部用户是唯一能证伪产品命题的东西。",
      horizon: "2026-Q4", horizon_expired: false, status: "active",
      success: ["OC 有 3 个外部真实用户"],
      projects: ["monge-ai", "idea-factory"],
    },
    {
      slug: "explain-every-layer", title: "能不看文档解释每一层", area: "amplifier",
      why: "能脱离文档解释设计理由,才说明这些判断真正进入了自己的认知。",
      horizon: "2026-Q4", horizon_expired: false, status: "active",
      success: ["不看文档解释 OC 每一层为什么这样设计"],
      projects: [],
      attention: { severity: "info", note: "没有任何项目在做它 —— 只在嘴上的目标" },
    },
    {
      slug: "weekly-intake", title: "每周至少一条新信息被真正用上", area: "learning",
      why: "摄入的判据不是读了多少,而是有没有改变一次决策。",
      horizon: "2025-Q1", horizon_expired: true, status: "active",
      success: ["每周至少一条新信息进入 notebook 并被后续决策引用"],
      projects: [],
      attention: { severity: "high", note: "horizon 2025-Q1 已过 —— 续期 / 改判据 / 归档,三选一" },
    },
  ],

  // the backend pre-sorts by severity descending; the frontend does not re-sort
  messages: [
    {
      id: "gate-4818",
      severity: "critical",
      group: "decision",
      summary: "卡 305「公网端点准入机制选型」触发硬门(HITL gate),等你放行",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      action_ref: { label: "座舱工具 complete / block", href: "oc-app://tool/work-execution" },
      guide: "确认门条件后放行或驳回;不放行则该卡停在原地",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [
        { label: "放行", kind: "approve", primary: true, endpoint: "/api/gate/4818" },
        { label: "驳回", kind: "reject", endpoint: "/api/gate/4818" },
      ],
    },
    {
      id: "card-305",
      severity: "high",
      group: "decision",
      summary: "卡 305「公网端点准入机制选型」被阻塞,等你裁决",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      action_ref: { label: "座舱解阻", href: "cockpit://board/unblock?board=one-creator%2Fwi_fixture_projection-cockpit&card=305" },
      guide: "在看板上处理该卡;解阻后由 lease 调度或座舱继续推进",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [{ label: "解阻", kind: "unblock", primary: true, endpoint: "/api/card/305" }],
    },
    {
      id: "card-313",
      severity: "high",
      group: "decision",
      summary: "卡 313「待分诊的上游卡」需要裁决",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_incident-admission/313", href: "kanban://one-creator/wi_fixture_incident-admission/313" },
      action_ref: { label: "座舱解阻", href: "cockpit://board/unblock?board=one-creator%2Fwi_fixture_incident-admission&card=313" },
      guide: "在看板上处理该卡;解阻后由 lease 调度或座舱继续推进",
      origin: { kind: "project", slug: "one-creator", label: "one-creator" },
      actions: [{ label: "解阻", kind: "unblock", primary: true, endpoint: "/api/card/313" }],
    },
    {
      id: "infra-host-cron-doctor",
      severity: "high",
      group: "infra",
      summary: "host-cron-doctor 漂移:crontab 缺 'doctor.py',巡检没在跑",
      evidence_ref: { label: "ops/observe/doctor.py", href: "repo://one-creator/ops/observe/doctor.py" },
      action_ref: { label: "宿主 crontab 重装", href: "repo://one-creator/oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml" },
      guide: "按 Infra core 该对象的 recovery.how 重装 cron;doctor 恢复后本条自动消失",
      origin: { kind: "infra", slug: "host-cron-doctor", label: "调度·编排" },
    },
    {
      id: "cost-gateway-probe",
      severity: "info",
      group: "cost",
      summary: "gateway 成本探头无产出(ADR 0059 认定死件),成本视图只覆盖 hermes 一路",
      evidence_ref: { label: "ADR 0059", href: "repo://one-creator/docs/adr/0059" },
      guide: "要么接活探头,要么把 gateway 成本从口径里显式摘掉 —— 别让它长期半死不活",
      origin: { kind: "infra", slug: "agentgateway", label: "接入·IO" },
    },
    {
      id: "digest-20260726",
      severity: "info",
      group: "digest",
      summary: "昨日:infra 能力注册表与线 B 同步双双并入 master;oc-cockpit 前端停在 M0",
      evidence_ref: { label: "git log one-creator", href: "repo://one-creator/log" },
      guide: "前端 M1–M4 是当前关键路径",
    },
    {
      id: "workflow-4819",
      severity: "ok",
      group: "workflow",
      summary: "卡 312「dumper 接 usage 探头」有 discovery 回写,已并入证据链",
      evidence_ref: { label: "kanban://one-creator/wi_fixture_projection-cockpit/312", href: "kanban://one-creator/wi_fixture_projection-cockpit/312" },
    },
  ],

  workitems: [
    {
      id: "wi_fixture_projection",
      title: "Cockpit 切到 WorkItem 业务投影",
      objective: "按业务改变展示 Context、整体验收与 Backlog root graph 聚合。",
      labels: {
        kind: "migration", intent: "simplify", source: "founder", impact: "high",
        urgency: "soon", risk: "medium", horizon: "this-cycle", tags: ["workitem", "cockpit"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["WorkItem 是业务主对象", "Card DAG 只作执行细节"],
      constraints: ["不恢复第二套本地执行 authority"],
      business_status: "active",
      execution_state: "blocked",
      execution_summary: { total: 4, done: 1, running: 1, blocked: 1, ready: 1, complete: true },
      current_roles: [{ label: "dev", href: "agent://dev" }, { label: "qa", href: "agent://qa" }],
      current_hands: null,
      exceptions: [{ kind: "blocked-cards", count: 1, summary: "1 Card is blocked" }],
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_projection-cockpit" },
      artifact_index: { label: "Artifact Index", href: "work://one-creator/wi_fixture_projection-cockpit/artifact-index.yaml" },
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [{ label: "dev", href: "agent://dev" }, { label: "qa", href: "agent://qa" }],
      allowed_roles: [{ label: "cto", href: "agent://cto" }, { label: "dev", href: "agent://dev" }, { label: "qa", href: "agent://qa" }],
      preferred_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      allowed_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }, { label: "cc-core", href: "hand://cc-core" }],
      workflow: null,
      root_card: { label: "one-creator/wi_fixture_projection-cockpit/318", href: "kanban://one-creator/wi_fixture_projection-cockpit/318" },
      board: "one-creator/wi_fixture_projection-cockpit",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "founder", href: "principal://founder" },
      created_at: "2026-07-28T13:40:00+08:00",
      updated_at: "2026-07-31T10:06:00+08:00",
    },
    {
      id: "wi_fixture_running",
      title: "Context 编译链接入项目工作面",
      objective: "让 Project × WorkItem 成为共享 Context 的最小持久粒度。",
      labels: {
        kind: "feature", intent: "build", source: "workflow", impact: "medium",
        urgency: "normal", risk: "low", horizon: "this-cycle", tags: ["context"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["跨 Role 复用同一 Context"],
      constraints: ["执行事件留在 principal oc.db"],
      business_status: "active",
      execution_state: "running",
      execution_summary: { total: 3, done: 1, running: 1, blocked: 0, ready: 1, complete: false },
      current_roles: [{ label: "dev", href: "agent://dev" }],
      current_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      exceptions: [{ kind: "graph-truncated", count: 1, summary: "Execution counts are truncated" }],
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_running-context" },
      artifact_index: null,
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [{ label: "dev", href: "agent://dev" }],
      allowed_roles: [{ label: "cto", href: "agent://cto" }, { label: "dev", href: "agent://dev" }],
      preferred_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      allowed_hands: [{ label: "codex-windows-dev", href: "hand://codex-windows-dev" }],
      workflow: { label: "context-rollout", href: "workflow://context-rollout" },
      root_card: { label: "one-creator/wi_fixture_running-context/402", href: "kanban://one-creator/wi_fixture_running-context/402" },
      board: "one-creator/wi_fixture_running-context",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "founder", href: "principal://founder" },
      created_at: "2026-07-30T09:00:00+08:00",
      updated_at: "2026-07-31T09:30:00+08:00",
    },
    {
      id: "wi_fixture_incident",
      title: "网关准入清单缓存失效",
      objective: "网关拿不到准入清单时必须 fail-closed，并让人看得出问题在准入而不是 token。",
      labels: {
        kind: "incident", intent: "protect", source: "monitor", impact: "critical",
        urgency: "immediate", risk: "high", horizon: "today", tags: ["admission", "gateway"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["准入不可达时返回 503 而不是 401"],
      constraints: ["不缓存 admission 清单超过一次请求"],
      business_status: "active", execution_state: "running",
      execution_summary: { total: 2, done: 0, running: 1, blocked: 0, ready: 1, complete: true },
      current_roles: [{ label: "dev", href: "agent://dev" }], current_hands: null,
      exceptions: [],
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_incident-admission" },
      artifact_index: null,
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [{ label: "dev", href: "agent://dev" }],
      allowed_roles: [{ label: "cto", href: "agent://cto" }, { label: "dev", href: "agent://dev" }],
      preferred_hands: [], allowed_hands: [], workflow: null,
      root_card: { label: "one-creator/wi_fixture_incident-admission/315", href: "kanban://one-creator/wi_fixture_incident-admission/315" },
      board: "one-creator/wi_fixture_incident-admission",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "monitor", href: "principal://monitor" },
      created_at: "2026-07-29T09:00:00+08:00", updated_at: "2026-07-29T09:12:00+08:00",
    },
    {
      id: "wi_fixture_unclassified",
      title: "双 MCP Role 图谱巡检",
      objective: "核对 Panel 镜像里的 Role 图谱 digest 与构建产物一致。",
      project: { label: "one-creator", href: "project://one-creator" },
      goals: null, success: null, constraints: null,
      business_status: "active", execution_state: "running",
      execution_summary: { total: 1, done: 0, running: 1, blocked: 0, ready: 0, complete: true },
      current_roles: [{ label: "dev", href: "agent://dev" }], current_hands: null,
      exceptions: [], work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_unclassified-panel" }, artifact_index: null,
      coordinator_role: null, required_roles: [], allowed_roles: [], preferred_hands: [],
      allowed_hands: [], workflow: null,
      root_card: { label: "one-creator/wi_fixture_unclassified-panel/319", href: "kanban://one-creator/wi_fixture_unclassified-panel/319" },
      board: "one-creator/wi_fixture_unclassified-panel",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: null, created_at: null, updated_at: "2026-07-27T20:00:00+08:00",
    },
    {
      id: "wi_fixture_accepted",
      title: "收口 Workflow 第二运行时",
      objective: "Workflow 只保留 Backlog DAG 模板语义。",
      labels: {
        kind: "deprecation", intent: "simplify", source: "founder", impact: "medium",
        urgency: "normal", risk: "low", horizon: "this-cycle", tags: ["workflow"],
      },
      project: { label: "one-creator", href: "project://one-creator" },
      goals: [{ label: "context-os", href: "goal://context-os" }],
      success: ["无 Workflow 自有 checkpoint"],
      constraints: [],
      business_status: "accepted",
      execution_state: "completed",
      execution_summary: { total: 5, done: 5, running: 0, blocked: 0, ready: 0, complete: true },
      current_roles: [], current_hands: [], exceptions: [],
      work_unit: { label: "Work Unit", href: "work://one-creator/wi_fixture_accepted-workflow" },
      artifact_index: { label: "Artifact Index", href: "work://one-creator/wi_fixture_accepted-workflow/artifact-index.yaml" },
      coordinator_role: { label: "cto", href: "agent://cto" },
      required_roles: [], allowed_roles: [{ label: "cto", href: "agent://cto" }],
      preferred_hands: [], allowed_hands: [], workflow: null,
      root_card: { label: "one-creator/wi_fixture_accepted-workflow/410", href: "kanban://one-creator/wi_fixture_accepted-workflow/410" },
      board: "one-creator/wi_fixture_accepted-workflow",
      execution_surface: { label: "Cockpit Board", href: "cockpit://workitems/board" },
      created_by: { label: "founder", href: "principal://founder" },
      created_at: "2026-07-27T08:00:00+08:00",
      updated_at: "2026-07-30T18:00:00+08:00",
    },
  ],

  runs: [
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_projection-cockpit", card_id: 312, run_id: 9012 },
      title: "dumper 接 usage 探头",
      state: "waiting_external",
      holder: "external",
      native_status: "running",
      assignee: "dev",
      depends_on: [300],
      unlocks: [318],
      last_event: {
        id: "4819",
        kind: "discovery",
        at: "2026-07-25T01:52:00+08:00",
        summary: "发现跨界事项",
        evidence: { label: "卡 312 事件 4819", href: "kanban://one-creator/wi_fixture_projection-cockpit/312" },
      },
      evidence: [{ label: "kanban://one-creator/wi_fixture_projection-cockpit/312", href: "kanban://one-creator/wi_fixture_projection-cockpit/312" }],
    },
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_projection-cockpit", card_id: 318, run_id: null },
      title: "意图白名单补 team 分支",
      state: "running",
      holder: "system",
      native_status: "ready",
      assignee: "dev",
      depends_on: [312],
      unlocks: [],
      last_event: null,
      evidence: [{ label: "kanban://one-creator/wi_fixture_projection-cockpit/318", href: "kanban://one-creator/wi_fixture_projection-cockpit/318" }],
    },
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_running-context", card_id: 402, run_id: null },
      title: "卡多到被截断的图",
      state: "running",
      holder: "system",
      native_status: "ready",
      depends_on: [401],
      unlocks: [],
      last_event: null,
      evidence: [{ label: "kanban://one-creator/wi_fixture_running-context/402", href: "kanban://one-creator/wi_fixture_running-context/402" }],
    },
    {
      source: { authority: "backlog", board: "one-creator/wi_fixture_projection-cockpit", card_id: 305, run_id: null },
      title: "公网端点准入机制选型",
      state: "needs_human",
      holder: "human",
      native_status: "blocked",
      assignee: "architect",
      depends_on: [299],
      unlocks: [309],
      last_event: {
        id: "4817",
        kind: "blocked",
        at: "2026-07-25T01:30:00+08:00",
        summary: "被阻塞",
        evidence: { label: "卡 305 事件 4817", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" },
      },
      evidence: [{ label: "kanban://one-creator/wi_fixture_projection-cockpit/305", href: "kanban://one-creator/wi_fixture_projection-cockpit/305" }],
    },
  ],

  // the card execution subgraph: deliberately multi-level plus one truncated
  // graph, since a truncation banner that exists only in code and is never
  // rendered proves nothing — a happy-path-only fixture proves nothing.
  // the six-column board: deliberately gives triage and todo their own
  // cards, so that if they were ever merged into ready, those columns would
  // go empty and the visual baseline would show it immediately
  boards_detail: [
    {
      board: "one-creator/wi_fixture_projection-cockpit",
      cursor: 4821,
      columns: {
        triage: [
          { id: "331", title: "新需求待分诊", assignee: null, status: "triage", run_id: null, lease: null },
        ],
        todo: [
          { id: "329", title: "排期中的清理", assignee: "dev", status: "todo", run_id: null, lease: null },
        ],
        ready: [
          { id: "318", title: "意图白名单补 team 分支", assignee: "dev", status: "ready", run_id: null, lease: null },
        ],
        running: [
          { id: "312", title: "dumper 接 usage 探头", assignee: "dev", status: "running", run_id: 9012, lease: { holder: "dev/cc-core", expires_in_s: 120 } },
        ],
        blocked: [
          { id: "305", title: "公网端点准入机制选型", assignee: "architect", status: "blocked", run_id: null, lease: null },
        ],
        done: [
          { id: "299", title: "跨域主路选型", assignee: "architect", status: "done", run_id: null, lease: null },
        ],
      },
      // the done column is marked truncated, so the truncation banner is
      // actually rendered somewhere, not just present in code
      truncated: { triage: false, todo: false, ready: false, running: false, blocked: false, done: true },
      recent_events: [
        { id: 4819, card: "312", kind: "discovery", created_at: "2026-07-25T01:52:00+08:00" },
      ],
    },
    {
      // when the storage work unit and the backlog project are colocated, the
      // board's card is the exact card, so the six columns are the precise
      // answer with no subgraph approximation needed. Keeping one such case
      // in the fixture means both the precise and the approximated paths
      // actually get rendered — testing only one leaves the other never run.
      // attached to a terminal work item so it does not enter the
      // unresolved count, keeping the numbers already asserted elsewhere
      // unchanged
      board: "one-creator/wi_fixture_accepted-workflow",
      cursor: 4830,
      columns: {
        triage: [],
        todo: [],
        ready: [],
        running: [],
        blocked: [],
        done: [
          { id: "410", title: "收口 Workflow 第二运行时", assignee: "dev", status: "done", run_id: null, lease: null },
          { id: "409", title: "补 workflow 回归用例", assignee: "qa", status: "done", run_id: null, lease: null },
        ],
      },
      truncated: { triage: false, todo: false, ready: false, running: false, blocked: false, done: false },
      recent_events: [],
    },
  ],

  // scheduled jobs, snapshot-layer metadata. The second job is deliberately
  // disabled with a last_error, covering both "a disabled job must still be
  // visible" and "the error has had its path stripped."
  // bodies and run history are not here — they are fetched on demand, and
  // opening detail in offline mode is expected to fail.
  // the notebook index: paths only, no bodies, since the snapshot is always
  // metadata-only
  notebook: [
    { name: "daily/2026-08-04.md" },
    { name: "knowledge/role-capability-map.md" },
    { name: "inbox/20260804-fleeting-一个想法.md" },
  ],
  memory: {
    global: [{ name: "global-notes.md", ref: "memory://global/global-notes.md", bytes: 2840 }],
    projects: [{ name: "one-creator", ref: "memory://project/one-creator", bytes: 7130 }],
    current: { name: "one-creator", ref: "memory://project/one-creator", bytes: 7130 },
  },
  desk: {
    root_ref: "desk://",
    entries: [
      { ref: "desk://projects", name: "projects", kind: "directory", size: 0 },
      { ref: "desk://inbox", name: "inbox", kind: "directory", size: 0 },
    ],
    truncated: false,
  },
  storage: {
    available: true,
    stale: false,
    generated_at: "2026-07-26T02:08:00+08:00",
    age_seconds: 120,
    ok: false,
    items: {
      object_database: { available: true, ok: true, metrics: { configured: true } },
      runtime_databases: { available: true, ok: true, metrics: { healthy: 3, total: 3 } },
      activation: { available: true, ok: true, metrics: { active: true, schema_version: 2 } },
      git_backup: { available: true, ok: true, metrics: { age_hours: 4 } },
      desk_snapshot: { available: true, ok: true, metrics: { age_hours: 7 } },
      provider_snapshot: { available: false, ok: null, metrics: {} },
      recovery_restore_drill: { available: false, ok: null, metrics: {} },
      derived_index: { available: false, ok: null, metrics: {} },
      notebook_federation: { available: false, ok: null, metrics: {} },
    },
    summary: { total: 9, healthy: 5, unhealthy: 0, unavailable: 4 },
  },
  cron: [
    {
      id: "reflect-daily", name: "每日反刍", schedule: "0 3 * * *",
      schedule_display: "每天 03:00", enabled: true, state: "idle",
      next_run_at: "2026-08-02T03:00:00+08:00", last_run_at: "2026-08-01T03:00:00+08:00",
      last_status: "ok", last_error: null, profile: "dev", model: "tc-code",
      provider: "lkeap", skills: ["reflect"], deliver: "lark", repeat: true,
      no_agent: false, has_prompt: true, has_script: false,
    },
    {
      id: "notebook-backup", name: "笔记备份", schedule: "30 4 * * *",
      schedule_display: "每天 04:30", enabled: false, state: "disabled",
      next_run_at: null, last_run_at: "2026-07-28T04:30:00+08:00",
      last_status: "failed", last_error: "rsync exited 23", profile: null,
      model: null, provider: null, skills: [], deliver: null, repeat: true,
      no_agent: true, has_prompt: false, has_script: true,
    },
  ],
  board_graphs: [
    {
      board: "one-creator/wi_fixture_projection-cockpit",
      root_id: "318",
      cards: [
        { id: "318", title: "意图白名单补 team 分支", assignee: "dev", status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "312", title: "dumper 接 usage 探头", assignee: "dev", status: "running", run_id: 9012, lease: { holder: "dev/cc-core", expires_in_s: 120 }, depth: 1 },
        { id: "305", title: "公网端点准入机制选型", assignee: "architect", status: "blocked", run_id: null, lease: null, depth: 1 },
        { id: "299", title: "跨域主路选型", assignee: "architect", status: "done", run_id: null, lease: null, depth: 2 },
      ],
      links: [
        { parent: "312", child: "318" },
        { parent: "305", child: "318" },
        { parent: "299", child: "305" },
      ],
      truncated: false,
    },
    {
      // the third graph is deliberately independent from the other fixture
      // graph: once the board is split by WorkItem, the status-to-column
      // mapping is a frontend concern, and the triage/todo columns can only
      // be exercised if the graph itself carries those statuses. Not folded
      // into the shared graph, since that one is also rendered by run detail
      // and several visual baselines — adding nodes there would shift node
      // counts and break a pile of unrelated assertions
      board: "one-creator/wi_fixture_incident-admission",
      root_id: "315",
      cards: [
        { id: "315", title: "缓存失效根因定位", assignee: "dev", status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "313", title: "待分诊的上游卡", assignee: null, status: "triage", run_id: null, lease: null, depth: 1 },
        { id: "314", title: "排期中的上游卡", assignee: "dev", status: "todo", run_id: null, lease: null, depth: 1 },
      ],
      links: [
        { parent: "313", child: "315" },
        { parent: "314", child: "315" },
      ],
      truncated: false,
    },
    {
      board: "one-creator/wi_fixture_running-context",
      root_id: "402",
      cards: [
        { id: "402", title: "卡多到被截断的图", assignee: null, status: "ready", run_id: null, lease: null, depth: 0 },
        { id: "401", title: "上游一", assignee: "dev", status: "done", run_id: null, lease: null, depth: 1 },
      ],
      links: [{ parent: "401", child: "402" }],
      truncated: true,
    },
  ],

  records: [
    {
      receipt_id: "workitem:wi_fixture_accepted:accepted",
      type: "workitem",
      at: "2026-07-30T18:00:00+08:00",
      actor: "principal://founder",
      outcome: "accepted",
      targets: [
        { label: "workitem://one-creator/wi_fixture_accepted", href: "workitem://one-creator/wi_fixture_accepted" },
        { label: "project://one-creator", href: "project://one-creator" },
      ],
      evidence: [
        { label: "artifact://wi_fixture_accepted/release", href: "artifact://wi_fixture_accepted/release" },
        { label: "Artifact Index", href: "work://one-creator/wi_fixture_accepted-workflow/artifact-index.yaml" },
      ],
    },
    {
      receipt_id: "run:one-creator:9010",
      type: "run",
      at: "2026-07-28T09:50:00+08:00",
      actor: "dev",
      outcome: "completed",
      targets: [{ label: "project://one-creator", href: "project://one-creator" }],
      evidence: [{ label: "kanban://one-creator/322#run-9010", href: "kanban://one-creator/322#run-9010" }],
    },
    {
      receipt_id: "cmd-20260728-002",
      type: "change",
      at: "2026-07-28T09:45:00+08:00",
      actor: "cockpit",
      outcome: "applied",
      targets: [{ label: "goal://first-3-users", href: "goal://first-3-users" }],
      evidence: [{ label: "目标声明", href: "repo://one-creator/oc_app/modules/goal/adapters/declarations/goals.yaml" }],
    },
    {
      receipt_id: "ask-20260728-001",
      type: "answer",
      at: "2026-07-28T09:40:00+08:00",
      actor: "cockpit",
      outcome: "answered",
      targets: [{ label: "cockpit://inbox", href: "cockpit://inbox" }],
      evidence: [{ label: "snapshot://2026-07-28T09:39:58+08:00", href: "snapshot://2026-07-28T09:39:58+08:00" }],
    },
  ],

  // the grouping key is area, matching the backend builder. It used to be
  // category, which is a property, not an ownership — the frontend can still
  // switch to viewing by property as a lens
  projects: [
    {
      key: "amplifier",
      label: "放大器(OC)",
      projects: [
        {
          slug: "one-creator",
          title: "One-Creator",
          category: "os",
          area: "amplifier",
          goals: ["explain-every-layer"],
          division: "engineering",
          exposure: "public",
          board: "one-creator/wi_fixture_projection-cockpit",
          substrate: "t2",
          description:
            "超级个体的上下文操作系统本体 —— 协议三角(REST/MCP/A2A)上的一层薄 glue,把 OC App、Hermes/Claude Code/Codex 等手、Cockpit 与中心 Storage 缝起来。glue-only:能用开源就复用,只写让流程跑通的胶水。本项目自身是 OC 的声明源与编译器所在地(oc_app/ · distribution/ · infra/ · storage/),涉及\"OS 本身怎么运转\"的活派到这里。",
          attention: { severity: "critical", note: "卡 305 硬门待放行" },
          running: 2,
          blocked: 2,
          ready: 3,
          instances: [
            { kind: "cron", name: "host-cron-doctor", state: "dead", detail: "crontab 缺 doctor.py,巡检没在跑" },
            { kind: "cron", name: "host-cron-bus-sync", state: "running", detail: "sweep.py,10 分钟一轮" },
            { kind: "workflow", name: "oc-self-evolution-weekly", state: "ready" },
            { kind: "hand", name: "cc-core", state: "running", detail: "Claude Code 在 worktree 上干活" },
          ],
          memory_ref: { label: "one-creator Memory", href: "memory://project/one-creator" },
        },
      ],
    },
    {
      key: "venture",
      label: "创业变现",
      projects: [
        {
          slug: "monge-ai",
          title: "Monge AI",
          category: "venture",
          area: "venture",
          goals: ["first-3-users"],
          division: "product",
          exposure: "public",
          board: "monge-ai",
          substrate: "t2",
          description:
            "传统蒙古文方向的 AI 产品(创业线)—— 传统蒙文 ≠ 西里尔,服务端按传统蒙文竖排渲染;多供应商调用、不自训模型;不碰密钥,落地走 worktree。它是 OC 最早的多角色实战场景(1 orchestrator + N worker via 看板的原型)。合规是高压区:民族语言内容监管 · 微信内容安全 · 个人语音数据 · ICP/小程序备案 —— 一律 HITL + 专业 SaaS,不做 agent。",
          // null means this project's board is absent from the snapshot
          // (unknown), coexisting with a real nonzero count above and a real
          // zero below — the frontend must render all three as distinct.
          // without this case, the dash-card branch would never be exercised
          running: null,
          blocked: null,
          ready: null,
          memory_ref: { label: "monge-ai Memory", href: "memory://project/monge-ai" },
        },
        {
          slug: "idea-factory",
          title: "Idea Factory",
          category: "lab",
          area: "venture",
          goals: ["first-3-users"],
          division: "strategy",
          exposure: "public",
          board: "idea-factory",
          substrate: "t1",
          description:
            "机会雷达 —— 跑在北京暴露机上,每天产出 top-3 机会线索,经 DMZ 消毒代理进大脑,再由 workflow idea-top3-to-cto 落成 cto 卡。跨信任域入站,公网绝不直投真相源,消毒链路是它的固有形状。创始人人设/人际的源数据也在这里。机会发现、线索评估、战略取舍的活派到这里。",
          attention: { severity: "high", note: "北京侧生成 cron 已停,top-3 停在 2026-06-15 的陈数据" },
          running: 0,
          blocked: 0,
          ready: 0,
          instances: [
            { kind: "cron", name: "beijing-top3-gen", state: "dead", detail: "北京侧生成 cron 已停,产出是陈数据" },
            { kind: "workflow", name: "idea-top3-to-cto", state: "blocked", detail: "上游是陈数据,跑了只会反复建噪音卡" },
          ],
        },
      ],
    },
  ],

  team: {
    roles: 37,
    divisions: [
      { key: "engineering", label: "工程", count: 9 },
      { key: "meta", label: "治理·大脑独占", count: 7 },
      { key: "gtm-marketing", label: "市场", count: 5 },
      { key: "leadership", label: "决策层", count: 4 },
      { key: "knowledge", label: "知识", count: 3 },
      { key: "ops-support", label: "运营支持", count: 2 },
      { key: "data", label: "数据", count: 1 },
      { key: "design", label: "设计", count: 1 },
      { key: "domain", label: "业务领域", count: 1 },
      { key: "gtm-sales", label: "销售", count: 1 },
      { key: "ops-finance", label: "财务", count: 1 },
      { key: "product", label: "产品", count: 1 },
      { key: "strategy", label: "战略", count: 1 },
    ],
    // the resource portal uses real data, see fixture.team.ts
    portal: teamPortalFixture,
  },

  infra: fixtureInfra([
    {
      category: "机器",
      items: [
        {
          name: "core-host", title: "Core Ubuntu Host",
          description: "OC 私域大脑与主容器栈所在的核心 Ubuntu 节点。",
          platform: "linux", layer: "host", declared_in: "docker-compose.yml",
          presence: true, health: "ok", critical: true,
          expectations: [{ name: "core-host-check", severity: "critical",
                           state: "ok", detail: "`docker info` rc=0",
                           source: "derived" }],
        },
        {
          name: "windows-dev", title: "Local Windows Development Machine",
          description: "本地非暴露 Windows 开发机，承载 VS Code 与可写 git 开发工作流。",
          platform: "windows", layer: "remote-node", declared_in: "docs/codex-onboarding-runbook.md",
          presence: true, health: "skip", critical: false,
        },
        {
          name: "windows-vps", title: "Windows Server VPS",
          description: "暴露执行机；只读拉取仓库并承载 Windows 专属执行与登录态。",
          platform: "windows", layer: "remote-node", declared_in: "docs/windows-vps-build-runbook.md",
          presence: true, health: "skip", critical: false,
        },
        {
          name: "l3-host", title: "L3 DMZ Host",
          description: "承载 Dify 与代理等隔离服务的 L3 跨机节点。",
          platform: "linux", layer: "remote-node", declared_in: "docs/l3-host-tailnet-onboarding-runbook.md",
          presence: true, health: "skip", critical: false,
        },
        {
          name: "beijing-public-host", title: "Beijing Public Gateway Host",
          description: "OC Cockpit 与公网 Gateway 所在的北京公网节点。",
          platform: "linux", layer: "remote-node", declared_in: "docs/tunnel-gateway-deployment-runbook.md",
          presence: true, health: "skip", critical: false,
        },
      ],
    },
    {
      category: "硬件",
      items: [
        {
          name: "ticnote-recorder",
          layer: "host",
          declared_in: "retired:ticnote-api",
          presence: false,
          health: "skip",
          critical: false,
        },
      ],
    },
    {
      category: "手",
      items: [
        {
          name: "hermes-core", title: "Hermes Core Hand",
          description: "核心机 hermes-agent 内的常驻脑侧执行席位。",
          engine: "hermes", machine_ref: "machine://core-host", status: "active", modes: ["service", "headless"],
          layer: "host", declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "cc-core", title: "Claude Code on Core Host",
          description: "核心 Ubuntu 节点 hermes-agent 容器中的 Claude Code 执行席位。",
          engine: "claude-code", machine_ref: "machine://core-host", status: "active", modes: ["interactive", "headless"],
          layer: "host", declared_in: "hermes/build/agent/Dockerfile",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "codex-windows-dev", title: "Codex on Local Windows Development Machine",
          description: "本地非暴露 Windows 开发机上的 Codex 执行席位，拥有开发仓库写权限。",
          engine: "codex", machine_ref: "machine://windows-dev", status: "active", modes: ["interactive"],
          layer: "remote-node", declared_in: "docs/codex-onboarding-runbook.md",
          presence: true,
          health: "skip",
          critical: false,
        },
        {
          name: "codex-windows-vps", title: "Codex on Windows Server VPS",
          description: "暴露 Windows Server VPS 上的只读执行席位，不持有仓库 push 权限。",
          engine: "codex", machine_ref: "machine://windows-vps", status: "active", modes: ["interactive"],
          layer: "remote-node", declared_in: "docs/windows-vps-build-runbook.md",
          presence: true,
          health: "skip",
          critical: false,
        },
      ],
    },
    {
      category: "机制",
      items: [
        {
          name: "playwright-mcp",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "hermes-native-cron",
          domain: "调度·编排",
          layer: "in-container",
          declared_in: "storage://provider.hermes.home/cron/jobs.json",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "host-cron-learning-heartbeat",
          domain: "调度·编排",
          layer: "host",
          declared_in: "storage/storage-ops/learning_heartbeat.sh",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "host-cron-doctor",
          domain: "调度·编排",
          layer: "host",
          declared_in: "ops/observe/doctor.py",
          presence: true,
          health: "red",
          critical: false,
        },
        {
          name: "host-cron-notebook-backup",
          domain: "调度·编排",
          layer: "host",
          declared_in: "storage/storage-ops/notebook-backup.sh",
          presence: true,
          health: "ok",
          critical: false,
          freshness: "3.2h 前",
        },
        {
          name: "usage-sweep",
          domain: "调度·编排",
          layer: "host",
          declared_in: "team/governance/usage/sweep.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "n8n",
          domain: "调度·编排",
          layer: "compose",
          declared_in: "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml",
          presence: false,
          health: "skip",
          critical: false,
        },
        {
          name: "storage-catalog",
          domain: "知识·存储",
          layer: "in-container",
          declared_in: "storage/core/layout.yaml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "storage-root",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "storage/core/layout.yaml",
          presence: false,
          health: "skip",
          critical: false,
        },
        {
          name: "storage-custody",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "storage/core/layout.yaml",
          presence: true,
          health: "red",
          critical: true,
        },
        {
          name: "notebook",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "notebook",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "silverbullet",
          domain: "知识·存储",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "memory-space",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "memory/domain.yaml",
          presence: true,
          health: "skip",
          critical: true,
        },
        {
          name: "memory-index-engine",
          domain: "知识·存储",
          layer: "host",
          declared_in: "oc_app/modules/memory/adapters/markdown_repository.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "hermes-webui",
          domain: "知识·存储",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "records-sweep",
          domain: "知识·存储",
          layer: "host",
          declared_in: "oc_app/modules/audit/adapters/objectdb_repository.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "records-substrate-drift",
          domain: "知识·存储",
          layer: "host",
          declared_in: "oc_app/modules/audit/adapters/objectdb_repository.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "project-binding-health",
          domain: "知识·存储",
          layer: "host",
          declared_in: "oc_app/modules/project/application/binding.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cross-domain-audit",
          domain: "知识·存储",
          layer: "data-store",
          declared_in: "oc_app/modules/audit/application/service.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "lark-mcp",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "agentgateway",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "substrate/tool_access/gateway/docker-compose.agentgateway.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "otel-ingest",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cockpit-data-endpoint",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "cockpit/backend/http_api.py",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "derper",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "substrate/connectivity/derp/docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "happy-relay",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "hands/remote_access/happy/docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "bridge-socat-browser",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "red",
          critical: false,
          impacted_capabilities: ["a-browser"],
        },
        {
          name: "bridge-socat-win",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["a-win"],
        },
        {
          name: "bridge-socat-cu",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["a-cu"],
        },
        {
          name: "l3-bridge",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["dify-canary"],
        },
        {
          name: "l3-bridge-top3",
          domain: "接入·IO",
          layer: "compose",
          declared_in: "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml",
          presence: true,
          health: "ok",
          critical: false,
          impacted_capabilities: ["idea-factory-top3"],
        },
        {
          name: "nginx",
          domain: "接入·IO",
          layer: "host",
          declared_in: "ops/host/nginx",
          presence: true,
          health: "ok",
          critical: false,
        },
        {
          name: "cli-proxy-api",
          domain: "路由·调用",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "docker-daemon",
          domain: "运行时基底",
          layer: "host",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "hermes-agent",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "oc-app",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "hermes-studio",
          domain: "运行时基底",
          layer: "compose",
          declared_in: "oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml",
          presence: false,
          health: "skip",
          critical: false,
        },
        {
          name: "gateway-default",
          domain: "运行时基底",
          layer: "in-container",
          presence: true,
          health: "ok",
          critical: true,
        },
      ],
    },
    {
      category: "账号",
      items: [
        {
          name: "router-config",
          layer: "data-store",
          declared_in: "substrate/inference/router/config.yaml",
          presence: true,
          health: "ok",
          critical: true,
        },
        {
          name: "lark-credentials",
          layer: "data-store",
          declared_in: "docker-compose.yml",
          presence: true,
          health: "skip",
          critical: false,
        },
        {
          name: "model-provider-quota",
          layer: "data-store",
          presence: false,
          health: "skip",
          critical: false,
        },
      ],
    },
  ]),

  // declaration-layer structural findings, kept separate from infra health
  // (runtime alerts). Taken from the graph-findings API's real output.
  // 实测面样例:一个自动席位在跑卡、一个人正开着的会话、一个装完就没动静的席位。
  // 第三行是这块 fixture 最要紧的一行 —— 它证明「声明了却没上报」照样占位。
  activity: {
    at: "2026-08-18T09:00:00Z",
    seats: [
      {
        node_id: "core-host:codex", kind: "runner", engine: "codex",
        title: "Codex on Core Host", hand_ref: "hand://codex-core",
        machine_ref: "machine://core-host", project: null,
        projects: ["one-creator"], capacity: 1, active: 1, health: "ok",
        freshness: "fresh", known: true, last_seen: "2026-08-18T08:59:40Z",
        age_seconds: 20, last_error: "", undeclared: false,
        doing: [{ card_ref: "card://one-creator/wi_activity/c-12", project: "one-creator",
                  state: "running", role: "dev" }],
      },
      {
        node_id: "windows-dev:claude-code:a1b2", kind: "interactive", engine: "claude-code",
        title: "Claude Code on Local Windows", hand_ref: "hand://cc-windows-dev",
        machine_ref: "machine://windows-dev", project: "monge-ai",
        projects: [], capacity: 0, active: 0, health: "ok",
        freshness: "fresh", known: true, last_seen: "2026-08-18T08:58:10Z",
        age_seconds: 110, last_error: "", undeclared: false, doing: [],
      },
      {
        node_id: null, kind: null, engine: "hermes", title: "Hermes Core Hand",
        hand_ref: "hand://hermes-core", machine_ref: "machine://core-host",
        project: null, projects: [], capacity: 0, active: 0, health: "unknown",
        freshness: "unknown", known: false, last_seen: null, age_seconds: null,
        last_error: "", undeclared: false, doing: [],
      },
    ],
    projects: [
      { project: "one-creator", sessions: 12, turns: 480,
        machines: ["core-host", "windows-dev"], last_at: "2026-08-18T08:40:00Z" },
    ],
    candidates: [
      { machine: "windows-dev", machine_ref: "machine://windows-dev",
        repo_root: "/home/founder/work/crawler-rewrite", sessions: 3, turns: 41,
        engines: ["claude-code"], first_at: "2026-08-02T10:00:00Z",
        last_at: "2026-08-17T21:30:00Z" },
    ],
    unknown_seats: 1,
  },
  infraFindings: [
    "declared_by 指向仓内不存在、且未被 gitignore 的路径:deployed-unit://core/notebook → notebook",
    "能力 dify-canary 是 transport:http 但落不到任何 infra 对象",
    "deployed-unit://core/hermes-cron-run-records 的 declared_in 装了 2 条路径,应是 2 条 declared_by 边",
  ],

  intents: [
    { id: "it-20260725-0001", target: "team", label: "给 frontend 角色加 skill: software-development", state: "applied" },
    { id: "it-20260726-0002", target: "memory", label: "one-creator memory 追加一条:bundle 按 version 判变", state: "submitted" },
  ],
};

export default authorityData;
