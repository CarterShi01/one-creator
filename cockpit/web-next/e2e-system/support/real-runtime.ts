import { expect, type Page } from "@playwright/test";

export interface RealRuntimeTarget {
  readonly label: "core" | "beijing" | "singapore";
  readonly hostId: string;
  readonly machineRef: string;
  readonly agentId: string;
  readonly harness: "codex-native" | "pi";
  readonly workspace: string;
}

export function requiredRealEnv(name: string): string {
  const value = process.env[name]?.trim();
  if (!value) throw new Error(`real-Agent Full Journey requires ${name}`);
  return value;
}

function primaryVisibleLabel(text: string): string {
  const label = text.split(/\r?\n/).map((part) => part.trim()).find(Boolean);
  if (!label) throw new Error("Studio selection option has no visible label");
  return label;
}

export function realRuntimeTargets(): readonly RealRuntimeTarget[] {
  const piAgent = requiredRealEnv("OC_E2E_PI_AGENT_ID");
  return [
    {
      label: "core", hostId: requiredRealEnv("OC_E2E_CORE_HOST_ID"), machineRef: "machine://core-host",
      agentId: requiredRealEnv("OC_E2E_CODEX_AGENT_ID"), harness: "codex-native",
      workspace: requiredRealEnv("OC_E2E_CORE_WORKSPACE"),
    },
    {
      label: "beijing", hostId: requiredRealEnv("OC_E2E_BEIJING_HOST_ID"), machineRef: "machine://beijing-public-host",
      agentId: piAgent, harness: "pi", workspace: requiredRealEnv("OC_E2E_BEIJING_WORKSPACE"),
    },
    {
      label: "singapore", hostId: requiredRealEnv("OC_E2E_SINGAPORE_HOST_ID"), machineRef: "machine://l3-host",
      agentId: piAgent, harness: "pi", workspace: requiredRealEnv("OC_E2E_SINGAPORE_WORKSPACE"),
    },
  ];
}

export interface RealSessionReceipt {
  readonly id: string;
  readonly label: RealRuntimeTarget["label"];
  readonly machineRef: string;
  readonly harness: RealRuntimeTarget["harness"];
  readonly totalTokens: number;
  readonly modelNames: readonly string[];
}

export async function archiveRuntimeSessions(page: Page, refs: readonly string[]): Promise<void> {
  const search = page.getByRole("searchbox", { name: "查找现场" });
  for (const value of refs) {
    const id = value.replace(/^omnigent-session:\/\//, "");
    await search.fill(id.slice(-8));
    const card = page.locator("article").filter({ hasText: id.slice(-8) }).first();
    await expect(card).toBeVisible();
    await card.getByRole("button", { name: "结束现场" }).click();
    const dialog = page.getByRole("alertdialog", { name: "确认运行操作" });
    await expect(dialog).toContainText("结束现场");
    let archiveStatus = 0;
    for (let attempt = 1; attempt <= 3; attempt += 1) {
      const archived = page.waitForResponse((response) => response.request().method() === "POST"
        && new URL(response.url()).pathname === `/api/runtime/sessions/${id}/archive`);
      await dialog.getByRole("button", { name: "确认执行" }).click();
      const response = await archived;
      archiveStatus = response.status();
      if (response.ok()) break;
      await expect(page.getByRole("alert").first(), `archive failure ${archiveStatus} must be visible before retry`)
        .toBeVisible();
    }
    expect(archiveStatus, "visible archive retry must recover a transient Runtime tunnel failure")
      .toBeGreaterThanOrEqual(200);
    expect(archiveStatus).toBeLessThan(300);
    await expect(card).toHaveCount(0);
  }
  await search.fill("");
}

export async function ensureStudioLanding(studio: Page): Promise<void> {
  const landing = studio.getByTestId("new-chat-landing-input");
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    if (attempt > 1) await studio.reload({ waitUntil: "commit", timeout: 30_000 }).catch(() => undefined);
    try {
      await landing.waitFor({ state: "visible", timeout: 150_000 });
      return;
    } catch (error) {
      if (attempt === 3) throw error;
    }
  }
}

function tokenTotal(value: Record<string, unknown>): number {
  const direct = Number(value.last_total_tokens ?? 0);
  if (Number.isFinite(direct) && direct > 0) return direct;
  const byModel = value.usage_by_model;
  if (!byModel || typeof byModel !== "object") return 0;
  return Object.values(byModel).reduce((sum, item) => {
    if (!item || typeof item !== "object") return sum;
    const usage = item as Record<string, unknown>;
    return sum + Number(usage.input_tokens ?? 0) + Number(usage.output_tokens ?? 0)
      + Number(usage.cache_read_input_tokens ?? 0) + Number(usage.cache_creation_input_tokens ?? 0);
  }, 0);
}

/** Drive the public Studio solely through its visible landing composer. */
export async function runRealSession(
  studio: Page,
  target: RealRuntimeTarget,
): Promise<RealSessionReceipt> {
  const studioOrigin = new URL(studio.url()).origin;
  const landing = studio.getByTestId("new-chat-landing-input");
  if (!await landing.isVisible().catch(() => false)) {
    await studio.goto(studioOrigin, { waitUntil: "commit", timeout: 30_000 }).catch(() => undefined);
    await ensureStudioLanding(studio);
  }
  await studio.getByRole("link", { name: "New session", exact: true }).click();
  await expect(landing).toBeVisible();

  const hostChip = studio.getByTestId("new-chat-landing-host-chip");
  await hostChip.click();
  const hostOption = studio.getByTestId(`new-chat-landing-host-${target.hostId}`);
  const hostLabel = primaryVisibleLabel(await hostOption.innerText());
  await hostOption.click();
  await expect(hostChip, `${target.label} Host selection must settle before Agent inventory is read`)
    .toContainText(hostLabel);

  const agentSelect = studio.getByTestId("new-chat-landing-agent-select");
  await agentSelect.click();
  const agentOption = studio.getByTestId(`new-chat-landing-agent-${target.agentId}`);
  if (!await agentOption.isVisible({ timeout: 1_000 }).catch(() => false)) {
    const customAgents = studio.getByTestId("new-chat-landing-custom-agents");
    if (await customAgents.isVisible({ timeout: 1_000 }).catch(() => false)) await customAgents.click();
  }
  const agentLabel = primaryVisibleLabel(await agentOption.innerText());
  await agentOption.click();
  await expect(agentSelect, `${target.label} Agent selection must settle before configuration`)
    .toContainText(agentLabel);

  if (target.harness === "codex-native") {
    const modelLabel = process.env.OC_E2E_CODEX_MODEL_LABEL?.trim() || "GPT-5.6-Sol";
    let selected = false;
    for (let attempt = 1; attempt <= 3; attempt += 1) {
      await studio.getByTestId("new-chat-landing-config-gear").click();
      const model = studio.getByTestId("new-chat-landing-config-model");
      await model.click();
      const search = studio.getByTestId("new-chat-landing-config-model-search");
      if (await search.isVisible({ timeout: 1_000 }).catch(() => false)) await search.fill(modelLabel);
      const option = studio.getByText(modelLabel, { exact: true }).last();
      if (await option.isVisible({ timeout: 30_000 }).catch(() => false)) {
        await option.click();
        await expect(model).toContainText(modelLabel);
        await studio.getByTestId("new-chat-landing-config-save").click();
        selected = true;
        break;
      }
      await studio.keyboard.press("Escape");
      await studio.getByTestId("new-chat-landing-config-cancel").click();
    }
    expect(selected, `Studio must offer the verified Codex model ${modelLabel} after visible retries`).toBe(true);
  }

  const workspaceChip = studio.getByTestId("new-chat-landing-workspace-chip");
  const workspaceLabel = target.workspace.replace(/\/+$/, "").split("/").at(-1) ?? target.workspace;
  let workspaceSelected = false;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    await workspaceChip.click();
    const pathInput = studio.getByTestId("workspace-picker-path-input");
    await pathInput.fill(target.workspace);
    if (await pathInput.isVisible().catch(() => false)) await pathInput.press("Enter");
    workspaceSelected = await workspaceChip.getByText(workspaceLabel, { exact: false })
      .isVisible({ timeout: 10_000 }).catch(() => false);
    if (workspaceSelected) break;
  }
  expect(workspaceSelected, `${target.label} Workspace must settle after visible picker retries`).toBe(true);

  const challenges = {
    core: { expression: "17 加 25", answer: "42" },
    beijing: { expression: "19 加 24", answer: "43" },
    singapore: { expression: "21 加 23", answer: "44" },
  } as const;
  const challenge = challenges[target.label];
  const prompt = `请计算 ${challenge.expression}，并用一句简短的中文句子回答。`;
  await studio.getByTestId("new-chat-landing-input").fill(prompt);
  const submittedAt = Math.floor(Date.now() / 1_000);
  const created = studio.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === "/v1/sessions", { timeout: 180_000 });
  await expect(studio.getByTestId("new-chat-landing-submit")).toBeEnabled({ timeout: 30_000 });
  await studio.getByTestId("new-chat-landing-submit").click();
  expect((await created).ok()).toBe(true);
  await studio.waitForURL(/\/c\/[A-Za-z0-9._~-]+$/, { timeout: 180_000 });
  const id = decodeURIComponent(new URL(studio.url()).pathname.split("/").filter(Boolean).at(-1) ?? "");
  expect(id).toMatch(/^[A-Za-z0-9][A-Za-z0-9._~-]+$/);
  const assistantReply = studio.locator('[data-testid="message-bubble"][data-role="assistant"]')
    .filter({ hasText: challenge.answer });
  await expect.poll(async () => {
    if (await assistantReply.isVisible().catch(() => false)) return "complete";
    const response = await studio.request.get(new URL(`/v1/sessions/${encodeURIComponent(id)}`, studioOrigin).toString());
    if (!response.ok()) return "pending";
    const current = await response.json() as { status?: string; last_task_error?: { code?: string; message?: string } };
    if (current.status === "failed") {
      const failure = current.last_task_error;
      throw new Error(`Real Agent Session failed (${failure?.code ?? "unknown"}): ${failure?.message ?? "no detail"}`);
    }
    return "pending";
  }, { timeout: 300_000, intervals: [1_000, 2_000, 5_000, 10_000] }).toBe("complete");

  let detail: Record<string, unknown> = {};
  await expect.poll(async () => {
    const response = await studio.request.get(new URL(`/v1/sessions/${encodeURIComponent(id)}`, studioOrigin).toString());
    expect(response.ok()).toBe(true);
    detail = await response.json() as Record<string, unknown>;
    expect(detail.host_id).toBe(target.hostId);
    expect(detail.agent_id).toBe(target.agentId);
    expect(Number(detail.created_at), "Studio must create a new Session for this Journey step")
      .toBeGreaterThanOrEqual(submittedAt - 5);
    return tokenTotal(detail);
  }, { timeout: 120_000, intervals: [2_000, 5_000, 10_000] }).toBeGreaterThan(0);

  return {
    id, label: target.label, machineRef: target.machineRef, harness: target.harness,
    totalTokens: tokenTotal(detail),
    modelNames: Object.keys((detail.usage_by_model as Record<string, unknown> | undefined) ?? {}),
  };
}
