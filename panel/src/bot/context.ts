import type { CockpitSnapshot, Ref } from "../../../contract/cockpit.js";
import type { SemanticRef } from "../../../contract/semantic.js";

export interface RecordedBotAnswer {
  answer: string;
  jumps: Ref[];
  semantic_refs?: SemanticRef[];
  tool_refs?: string[];
}

export function contextFor(snapshot: CockpitSnapshot): string {
  const lines: string[] = [
    `# 快照 ${snapshot.generated_at}(${snapshot.refreshed_by} 刷新)`,
  ];
  const unavailable = Object.entries(snapshot.sources).filter(
    ([, source]) => !source.ok,
  );
  if (unavailable.length) {
    lines.push(
      `失联源:${unavailable.map(([key, source]) => `${key}(${source.detail ?? "无详情"})`).join(" · ")}`,
    );
  }

  lines.push(`\n# 焦点\n主线:${snapshot.focus.mainline}`);
  if (snapshot.focus.weekly.length)
    lines.push(`本周:${snapshot.focus.weekly.join(" · ")}`);
  if (snapshot.focus.notdoing.length)
    lines.push(`不做:${snapshot.focus.notdoing.join(" · ")}`);

  lines.push("\n# 现在需要你(按严重度)");
  for (const message of snapshot.messages) {
    lines.push(
      `- [${message.severity}/${message.group}] ${message.summary} | 证据:${message.evidence_ref.href}`,
    );
  }

  lines.push("\n# 工作项");
  if (snapshot.workitems == null) lines.push("工作项源未知");
  else if (!snapshot.workitems.length) lines.push("当前无工作项");
  else {
    for (const item of snapshot.workitems.slice(0, 100)) {
      const summary = item.execution_summary;
      lines.push(
        `- ${item.title} [business=${item.business_status} execution=${item.execution_state}]` +
          ` project=${item.project.href}` +
          ` cards=${summary.done ?? "?"}/${summary.total ?? "?"}` +
          (item.exceptions.length ? ` exceptions=${item.exceptions.map((entry) => entry.kind).join(",")}` : ""),
      );
    }
  }

  lines.push("\n# 项目");
  for (const group of snapshot.projects) {
    for (const project of group.projects) {
      const count = (value: number | null) =>
        value == null ? "未知" : String(value);
      lines.push(
        `- ${project.slug}(${project.category}/${project.substrate})` +
          `${project.attention ? ` 需关注:${project.attention.note}` : ""}` +
          ` running=${count(project.running)} blocked=${count(project.blocked)} ready=${count(project.ready)}`,
      );
    }
  }

  lines.push(
    `\n# 团队\n角色 ${snapshot.team.roles} 个:${snapshot.team.divisions.map((division) => `${division.label}=${division.count}`).join(" · ")}`,
  );
  lines.push("\n# 基础设施(能力注册表)");
  for (const group of snapshot.infra) {
    const unhealthy = group.items.filter((item) => item.health === "red");
    lines.push(
      `- ${group.category}:共 ${group.items.length} 项` +
        (unhealthy.length
          ? `,红:${unhealthy.map((item) => `${item.name}(${item.recover_how ?? "无恢复说明"})`).join(" · ")}`
          : ",全部正常"),
    );
  }

  if (snapshot.intents.length) {
    lines.push(
      `\n# 意图\n${snapshot.intents.map((intent) => `- ${intent.id} ${intent.target} ${intent.state}`).join("\n")}`,
    );
  }
  return lines.join("\n");
}

export function jumpsFor(snapshot: CockpitSnapshot, answer: string): Ref[] {
  const candidates: Ref[] = [
    ...snapshot.messages.map((message) => message.evidence_ref),
    ...snapshot.messages.flatMap((message) =>
      message.action_ref ? [message.action_ref] : [],
    ),
    ...snapshot.projects.flatMap((group) =>
      group.projects.flatMap((project) =>
        project.memory_ref ? [project.memory_ref] : [],
      ),
    ),
  ];
  const seen = new Set<string>();
  return candidates
    .filter((ref) => answer.includes(ref.label) || answer.includes(ref.href))
    .filter((ref) => (seen.has(ref.href) ? false : (seen.add(ref.href), true)))
    .slice(0, 6);
}
