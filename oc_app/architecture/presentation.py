"""Localized presentation for the independent OC Architecture MCP surface."""

from contexture import (
    GatewayPresentation,
    NodePresentation,
    Presentation,
    PresentationCatalog,
)

ARCHITECTURE_PRESENTATION = PresentationCatalog(
    default_locale="zh-CN",
    locales={
        "zh-CN": Presentation(
            title="One Creator 架构",
            description="浏览 One Creator 的系统边界、业务能力与实现关系。",
            gateway=GatewayPresentation(
                discover="浏览 One Creator 架构",
                inspect="比较 One Creator 架构对象",
                open="打开 One Creator 架构对象",
                invoke_read_only="读取 One Creator 架构数据",
                invoke="变更 One Creator 架构",
            ),
            nodes={
                "one-creator-system": NodePresentation(
                    title="系统架构",
                    description="按稳定的产品职责和权威边界阅读 One Creator。",
                ),
                "one-creator-business": NodePresentation(
                    title="业务架构",
                    description="按真实业务领域的所有权边界阅读 OC App。",
                ),
            },
        ),
        "en": Presentation(
            title="One Creator Architecture",
            description="Browse One Creator system boundaries, business capabilities, and implementation relationships.",
            gateway=GatewayPresentation(
                discover="Browse One Creator architecture",
                inspect="Compare architecture objects",
                open="Open an architecture object",
                invoke_read_only="Read architecture data",
                invoke="Change One Creator architecture",
            ),
            nodes={
                "one-creator-system": NodePresentation(
                    title="System architecture",
                    description="Read One Creator by stable product responsibilities and authority seams.",
                ),
                "one-creator-business": NodePresentation(
                    title="Business architecture",
                    description="Read OC App through its real business-domain ownership boundaries.",
                ),
            },
        ),
    },
)


__all__ = ["ARCHITECTURE_PRESENTATION"]
