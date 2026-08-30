import { expect, test } from "@playwright/test";

const cases = [
  ["Project ref", "project://one-creator", { v: "map", kind: "projects", obj: "project:one-creator" }],
  ["Area ref", "area://venture", { v: "map", kind: "goals", obj: "area:venture" }],
  ["Goal ref", "goal://ship", { v: "map", kind: "goals", obj: "goal:ship" }],
  ["Task ref", "task://one-creator/305", { v: "map", kind: "projects", obj: "project:one-creator", ptab: "work", task: "305" }],
  ["Memory ref", "memory://project/one-creator", { v: "map", kind: "projects", obj: "project:one-creator", ptab: "memory", doc: "memory://project/one-creator" }],
  ["Note ref", "notebook://inbox/example.md", { v: "memory", knowledge: "notebook", note: "inbox/example.md" }],
  ["Desk ref", "desk://inbox/example.txt", { v: "onboarding", system: "files", desk_path: "inbox/example.txt" }],
  ["Intent ref", "project-intent://one-creator/decision-1", { v: "map", kind: "projects", obj: "project:one-creator", ptab: "intent", intent: "project-intent://one-creator/decision-1" }],
  ["Machine ref", "machine://beijing", { v: "map", kind: "infra", obj: "infra:beijing" }],
  ["Infra ref", "infra://agentgateway", { v: "map", kind: "infra", obj: "infra:agentgateway" }],
  ["Deployed unit ref", "deployed-unit://core/hermes-agent", { v: "map", kind: "infra", obj: "infra:hermes-agent" }],
  ["Infra Hand ref", "hand://hermes-core", { v: "map", kind: "infra", obj: "infra:hermes-core" }],
  ["Role ref", "team://role/dev", { v: "map", kind: "team", obj: "role:dev" }],
  ["Resource ref", "team://resource/playwright", { v: "map", kind: "team", obj: "team-resource:playwright" }],
  ["Session ref", "omnigent-session://session-1", { v: "workbench", workbench: "execution", session: "omnigent-session://session-1" }],
] as const;

test("稳定引用闭集编译为真实站内 href，外部与仅复制保持不同语义", async ({ page }) => {
  const messages = [
    ...cases.map(([label, href], index) => ({
      id: `ref-${index}`, severity: "high", group: "decision", summary: label,
      evidence_ref: { label, href },
    })),
    { id: "external", severity: "high", group: "decision", summary: "External",
      evidence_ref: { label: "External ref", href: "https://example.test/path" } },
    { id: "copy", severity: "high", group: "decision", summary: "Copy",
      evidence_ref: { label: "Repo ref", href: "repo://one-creator/README.md" } },
    { id: "closed-query", severity: "high", group: "decision", summary: "Closed query",
      evidence_ref: { label: "Unknown query", href: "/?v=home&unexpected=1" } },
    { id: "encoded-separator", severity: "high", group: "decision", summary: "Encoded separator",
      evidence_ref: { label: "Encoded project separator", href: "project://one%2Fother" } },
    { id: "parent-note", severity: "high", group: "decision", summary: "Parent note",
      evidence_ref: { label: "Parent note path", href: "notebook://../private.md" } },
    { id: "parent-desk", severity: "high", group: "decision", summary: "Parent desk",
      evidence_ref: { label: "Parent desk path", href: "desk://../private.txt" } },
    { id: "nested-session", severity: "high", group: "decision", summary: "Nested session",
      evidence_ref: { label: "Nested session path", href: "omnigent-session://one/two" } },
  ];
  await page.route("**/api/overview", (route) => route.fulfill({
    status: 200, contentType: "application/json", body: JSON.stringify({
      assembled_at: "2026-08-31T00:00:00Z", focus: { mainline: "", weekly: [], notdoing: [] },
      sources: { focus: { ok: true, state: "ok" } }, messages,
    }),
  }));
  await page.goto("/");

  for (const [label, , expected] of cases) {
    const href = await page.getByRole("link", { name: label, exact: true }).getAttribute("href");
    const url = new URL(href!, "http://cockpit.test");
    for (const [key, value] of Object.entries(expected)) expect(url.searchParams.get(key)).toBe(value);
  }
  await expect(page.getByRole("link", { name: "External ref", exact: true })).toHaveAttribute("target", "_blank");
  await expect(page.getByRole("button", { name: "Repo ref", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Unknown query", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Encoded project separator", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Parent note path", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Parent desk path", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Nested session path", exact: true })).toBeVisible();
});
