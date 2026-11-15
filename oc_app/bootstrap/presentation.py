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
            description=(
                "管理 One Creator 的项目、工作、团队、自动化与 Agent。用户说「用 OC 的 <模块>/<动作>」"
                "（例如 project/organize）时，打开这个引用并按其中的流程办理。"
            ),
            gateway=GatewayPresentation(
                discover="浏览 One Creator 能力",
                inspect="比较 One Creator 能力",
                open="打开 One Creator 能力",
                invoke_read_only="读取 One Creator 数据",
                invoke="执行 One Creator 变更",
            ),
            nodes={
                "agent": NodePresentation(
                    title="Agent",
                    description="查看有哪些 Agent 连着 OC、各自会什么、在运行什么；不管理任务。",
                ),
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
                    description="管理任务、状态、依赖、计划和执行租约；不管理项目方向或身份。",
                ),
                "infrastructure": NodePresentation(
                    title="基础设施",
                    description="读取机器身份、平台、信任和恢复声明。",
                ),
                "team": NodePresentation(
                    title="团队",
                    description="了解谁来做、业务身份具备哪些能力，以及它们可以访问什么。",
                ),
                "information": NodePresentation(
                    title="信息",
                    description="接收、丰富、分流和投递连接器事件；不存储文档。",
                ),
                "automation": NodePresentation(
                    title="自动化",
                    description="读取并处理等这个人处理的事；被指定为中控的 Agent 在这里替他值守。",
                ),
                "account": NodePresentation(
                    title="账户",
                    description="管理账户、准入、权限和会话撤销。",
                ),
                "resident": NodePresentation(
                    title="常驻能力",
                    description="记录 Agent 自己运行的自动化和外部服务连接；OC 不运行、不触发。",
                ),
                "audit": NodePresentation(
                    title="审计",
                    description="维护不含业务内容的变更回执元数据。",
                ),
            },
        ),
        "en": Presentation(
            title="One Creator",
            description=(
                "Manage One Creator projects, work, teams, automation, and Agents. When the person "
                "names an OC action as <module>/<action> (for example project/organize), open that "
                "ref and follow its procedure."
            ),
            gateway=GatewayPresentation(
                discover="Browse One Creator capabilities",
                inspect="Compare One Creator capabilities",
                open="Open a One Creator capability",
                invoke_read_only="Read One Creator data",
                invoke="Make a One Creator change",
            ),
            nodes={
                "agent": NodePresentation(
                    title="Agents",
                    description="See which Agents are connected to OC, what each can do and what each runs; not Tasks.",
                ),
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
                    description="Manage Tasks, status, dependencies, plans, and execution leases; not Project direction or identity.",
                ),
                "infrastructure": NodePresentation(
                    title="Infrastructure",
                    description="Read Machine identity, platform, trust, and recovery declarations.",
                ),
                "team": NodePresentation(
                    title="Team",
                    description="Understand who does the work, what each business identity can do, and what it can reach.",
                ),
                "information": NodePresentation(
                    title="Information",
                    description="Ingest, enrich, triage, and deliver connector events; not document storage.",
                ),
                "automation": NodePresentation(
                    title="Automation",
                    description="Read and settle what waits for this person; the Agent they named their router keeps watch here.",
                ),
                "account": NodePresentation(
                    title="Accounts",
                    description="Manage accounts, admission, permissions, and session revocation.",
                ),
                "resident": NodePresentation(
                    title="Resident capabilities",
                    description="Records of automations and service connections that Agents run themselves; OC never runs or triggers them.",
                ),
                "audit": NodePresentation(
                    title="Audit",
                    description="Maintain metadata-only change receipts.",
                ),
            },
        ),
    },
)


__all__ = ["RUNTIME_PRESENTATION"]
