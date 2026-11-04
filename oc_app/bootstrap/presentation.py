"""Localized human and routing copy for the OC Runtime MCP surface."""

from contexture import (
    GatewayPresentation,
    NodePresentation,
    Presentation,
    PresentationCatalog,
)

RUNTIME_PRESENTATION = PresentationCatalog(
    default_locale="zh-CN",
    locales={
        "zh-CN": Presentation(
            title="One Creator",
            description="管理 One Creator 的项目、工作、团队与个人生产力数据。",
            gateway=GatewayPresentation(
                discover="浏览 One Creator 能力",
                inspect="比较 One Creator 能力",
                open="打开 One Creator 能力",
                invoke_read_only="读取 One Creator 数据",
                invoke="执行 One Creator 变更",
            ),
            nodes={
                "project": NodePresentation(
                    title="项目",
                    description="管理项目树、生命周期、资源和工作区绑定；不管理任务。",
                ),
                "project-intent": NodePresentation(
                    title="项目意图",
                    description="管理项目内的规范性决策、约束、关系和评审状态。",
                ),
                "reconciliation": NodePresentation(
                    title="知识同步",
                    description="把授权的 Session、Agent、上传会话与持续来源更新到 OC。",
                ),
                "work": NodePresentation(
                    title="工作",
                    description="管理任务、状态、依赖、计划和执行尝试；不管理项目方向或身份。",
                ),
                "hands": NodePresentation(
                    title="执行端",
                    description="控制既有 Agent 执行会话及其任务关联；不转交当前对话的工作。",
                ),
                "infrastructure": NodePresentation(
                    title="基础设施",
                    description="读取机器身份、平台、信任和恢复声明；实时主机属于执行端。",
                ),
                "team": NodePresentation(
                    title="团队",
                    description="了解谁来做、业务身份具备哪些能力，以及它们可以访问什么。",
                ),
                "information": NodePresentation(
                    title="信息",
                    description="接收、丰富、分流和投递连接器事件；不存储文档。",
                ),
                "message": NodePresentation(
                    title="消息",
                    description="读取并处理当前主体的持久收件箱。",
                ),
                "notebook": NodePresentation(
                    title="笔记",
                    description="管理与项目资源相互独立的 Obsidian Vault 笔记。",
                ),
                "account": NodePresentation(
                    title="账户",
                    description="管理账户、准入、权限和会话撤销。",
                ),
                "resident": NodePresentation(
                    title="常驻能力",
                    description="管理持久 Agent 提供的无人值守工作和外部服务连接。",
                ),
                "schedule": NodePresentation(
                    title="计划任务",
                    description="管理定时工作和 Provider 作业。",
                ),
                "audit": NodePresentation(
                    title="审计",
                    description="维护不含业务内容的变更回执元数据。",
                ),
                "oc": NodePresentation(
                    title="OC 命令",
                    description="进入新建或绑定项目、规划任务、接入本机等完整流程。",
                ),
            },
        ),
        "en": Presentation(
            title="One Creator",
            description="Manage One Creator projects, work, teams, and personal productivity data.",
            gateway=GatewayPresentation(
                discover="Browse One Creator capabilities",
                inspect="Compare One Creator capabilities",
                open="Open a One Creator capability",
                invoke_read_only="Read One Creator data",
                invoke="Make a One Creator change",
            ),
            nodes={
                "project": NodePresentation(
                    title="Projects",
                    description="Manage the Project tree, lifecycle, resources, and workspace bindings; not Tasks.",
                ),
                "project-intent": NodePresentation(
                    title="Project intent",
                    description="Manage a Project's normative decisions, constraints, links, and review states.",
                ),
                "reconciliation": NodePresentation(
                    title="Knowledge sync",
                    description="Update authorized Sessions, Agents, uploads, and continuous sources into OC.",
                ),
                "work": NodePresentation(
                    title="Work",
                    description="Manage Tasks, status, dependencies, plans, and attempts; not Project direction or identity.",
                ),
                "hands": NodePresentation(
                    title="Hands",
                    description="Control existing Agent execution sessions and Task links; never offload this chat's work.",
                ),
                "infrastructure": NodePresentation(
                    title="Infrastructure",
                    description="Read Machine identity, platform, trust, and recovery; live Hosts belong to Hands.",
                ),
                "team": NodePresentation(
                    title="Team",
                    description="Understand who does the work, what each business identity can do, and what it can reach.",
                ),
                "information": NodePresentation(
                    title="Information",
                    description="Ingest, enrich, triage, and deliver connector events; not document storage.",
                ),
                "message": NodePresentation(
                    title="Messages",
                    description="Read and disposition this principal's durable Inbox.",
                ),
                "notebook": NodePresentation(
                    title="Notebook",
                    description="Manage Obsidian Vault notes independently from Project Resources.",
                ),
                "account": NodePresentation(
                    title="Accounts",
                    description="Manage accounts, admission, permissions, and session revocation.",
                ),
                "resident": NodePresentation(
                    title="Resident capabilities",
                    description="Manage unattended work and external service connections supplied by persistent Agents.",
                ),
                "schedule": NodePresentation(
                    title="Schedules",
                    description="Manage scheduled work and provider jobs.",
                ),
                "audit": NodePresentation(
                    title="Audit",
                    description="Maintain metadata-only change receipts.",
                ),
                "oc": NodePresentation(
                    title="OC commands",
                    description="Enter complete project creation, task planning, and machine onboarding workflows.",
                ),
            },
        ),
    },
)


__all__ = ["RUNTIME_PRESENTATION"]
