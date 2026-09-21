import type { RouteSnapshot } from "@cockpit/frontend-core";

const handbookRoot = "/handbook";

type HandbookChapter = { readonly file: string; readonly title: string };

const chapters = {
  start: { file: "00-start-here.html", title: "从这里开始" },
  account: { file: "01-account.html", title: "账号、激活与登录恢复" },
  machine: { file: "02-connect-machine.html", title: "接入第一台机器和 Agent" },
  direction: { file: "03-direction.html", title: "方向：Area、Goal 与 Focus" },
  project: { file: "04-project.html", title: "打开、创建或接管 Project" },
  workMode: { file: "05-choose-a-work-mode.html", title: "选择正确的使用方式" },
  today: { file: "06-daily-loop.html", title: "每天从“今天”开始" },
  planning: { file: "07-plan-and-track-work.html", title: "从一句意图到可验收工作" },
  interactive: { file: "08-interactive-work.html", title: "使用交互式 Agent" },
  automatic: { file: "09-automatic-work.html", title: "让 OC 自动执行" },
  assistant: { file: "10-resident-assistant.html", title: "使用聊天与自动化" },
  knowledge: { file: "11-information-and-knowledge.html", title: "信息、文件、记忆与知识" },
  team: { file: "12-team.html", title: "团队能力与治理" },
  recovery: { file: "13-recovery.html", title: "诊断、恢复与安全退出" },
  owner: { file: "14-owner-administration.html", title: "Owner：成员、权限与凭据" },
} as const;

function chapterFor(surfaceId: string, route: RouteSnapshot): HandbookChapter {
  const p = route.params;
  if (surfaceId === "today.attention") return chapters.today;
  if (surfaceId === "chat.conversation" || surfaceId === "automation.schedules") return chapters.assistant;
  if (surfaceId === "workbench.center") return p.runtime_view === "schedules" ? chapters.automatic : chapters.interactive;
  if (surfaceId === "workbench.execution") {
    return p.lane === "automation" ? chapters.automatic : chapters.interactive;
  }
  if (surfaceId.startsWith("space.goal") || surfaceId === "space.goals.index") return chapters.direction;
  if (surfaceId === "space.projects.index") return chapters.project;
  if (surfaceId === "space.project.overview") return chapters.project;
  if (surfaceId === "space.project.intent") return chapters.project;
  if (surfaceId === "space.project.tasks" || surfaceId === "space.tasks") return chapters.planning;
  if (["space.project.memory", "space.project.documents", "space.project.knowledge"].includes(surfaceId)
    || surfaceId.startsWith("knowledge.")) return chapters.knowledge;
  if (surfaceId === "system.integrations") return chapters.knowledge;
  if (surfaceId.startsWith("space.team.") || surfaceId === "space.architecture") return chapters.team;
  if (surfaceId === "system.connections") {
    return p.connection_view === "members" || p.connection_view === "programs" ? chapters.owner : chapters.machine;
  }
  if (surfaceId === "system.health" || surfaceId === "system.infrastructure") return chapters.recovery;
  return chapters.start;
}

export function handbookLink(surfaceId: string, route: RouteSnapshot): HandbookChapter & { readonly href: string } {
  const chapter = chapterFor(surfaceId, route);
  return { ...chapter, href: `${handbookRoot}/${chapter.file}` };
}
