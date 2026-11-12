import type { RouteSnapshot } from "@frontend/frontend-core";

const handbookRoot = "/handbook";

type HandbookChapter = { readonly file: string; readonly title: string };

const chapters = {
  start: { file: "00-start-here.html", title: "从这里开始" },
  account: { file: "01-account.html", title: "账号、身份与登录" },
  machine: { file: "02-connect-machine.html", title: "连接 OC 与 Agent" },
  direction: { file: "03-direction.html", title: "查看方向与项目意图" },
  project: { file: "04-project.html", title: "打开 Project" },
  workMode: { file: "05-choose-a-work-mode.html", title: "选择推进方式" },
  today: { file: "06-daily-loop.html", title: "每天从消息开始" },
  planning: { file: "07-plan-and-track-work.html", title: "创建与跟踪工作" },
  interactive: { file: "08-interactive-work.html", title: "使用交互式 Agent" },
  automatic: { file: "09-automatic-work.html", title: "跟踪自动执行" },
  assistant: { file: "10-agent-and-automation.html", title: "外部 Agent 与自动化观察" },
  knowledge: { file: "11-information-and-knowledge.html", title: "信息、资料与知识" },
  team: { file: "12-team.html", title: "团队能力与治理" },
  recovery: { file: "13-recovery.html", title: "诊断、恢复与安全退出" },
  owner: { file: "14-owner-administration.html", title: "Owner：成员、权限与凭据" },
} as const;

function chapterFor(surfaceId: string, route: RouteSnapshot): HandbookChapter {
  if (surfaceId === "today.attention") return route.params.today_view === "direction" ? chapters.direction : chapters.today;
  if (surfaceId === "agent.providers") return chapters.assistant;
  // The runtime overview shows which Agents are reachable and what they hold.
  if (surfaceId === "agent.runtime") return chapters.automatic;
  if (surfaceId === "agent.connections") return chapters.machine;
  if (surfaceId === "agent.autopilot") return chapters.machine;
  if (surfaceId === "agent.knowledge") return chapters.knowledge;
  if (surfaceId.startsWith("agent.automation.")) return chapters.assistant;
  if (surfaceId === "projects.intent-extension") return chapters.direction;
  if (surfaceId === "projects.content") return chapters.knowledge;
  if (surfaceId.startsWith("projects.")) return chapters.project;
  // Dispatch shows the Tasks Agents claim and complete on their own.
  if (surfaceId === "work.dispatch" || surfaceId === "work.automation") return chapters.automatic;
  if (surfaceId.startsWith("work.")) return chapters.planning;
  if (surfaceId === "system.integrations") return chapters.assistant;
  if (surfaceId === "system.files") return chapters.knowledge;
  if (surfaceId.startsWith("team.") || surfaceId === "system.architecture") return chapters.team;
  if (surfaceId === "system.connections") return chapters.owner;
  if (surfaceId === "system.health" || surfaceId === "system.infrastructure") return chapters.recovery;
  return chapters.start;
}

export function handbookLink(surfaceId: string, route: RouteSnapshot): HandbookChapter & { readonly href: string } {
  const chapter = chapterFor(surfaceId, route);
  return { ...chapter, href: `${handbookRoot}/${chapter.file}` };
}
