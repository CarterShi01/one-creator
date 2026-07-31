/**
 * 前端对契约的入口 —— 真身在 `contract/cockpit.ts`(前后端共用的那一份)。
 *
 * ADR-0064:面板服务与 team 资源服务同仓但独立,只共用极少量准入/配置代码。
 * read-model 契约是这"极少量"之一:它是**三条 worktree 的公共接口**,必须只有一份,
 * 否则前后端各自漂移正是消毒边界糊掉的开始。
 */
export type * from "../../contract/cockpit";
/** 看板面(Card 层,ADR 0083)—— 与 WorkItem 业务层并列的另一份读模型。 */
export type * from "../../contract/board";
