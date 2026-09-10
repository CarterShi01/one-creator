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

export async function ensureStudioLanding(studio: Page): Promise<void> {
  const landing = studio.getByTestId("new-chat-landing-input");
  for (let attempt = 1; attempt <= 4; attempt += 1) {
    if (await landing.isVisible().catch(() => false)) return;
    await studio.reload({ waitUntil: "domcontentloaded", timeout: 30_000 }).catch(() => undefined);
    try {
      await landing.waitFor({ state: "visible", timeout: 30_000 });
      return;
    } catch (error) {
      if (attempt === 4) throw error;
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
  marker: string,
): Promise<RealSessionReceipt> {
  const studioOrigin = new URL(studio.url()).origin;
  await studio.goto(studioOrigin, { waitUntil: "domcontentloaded", timeout: 30_000 }).catch(() => undefined);
  await ensureStudioLanding(studio);

  await studio.getByTestId("new-chat-landing-host-chip").click();
  await studio.getByTestId(`new-chat-landing-host-${target.hostId}`).click();
  await expect(studio.getByTestId("new-chat-landing-host-chip")).not.toContainText(/Select|选择/);

  await studio.getByTestId("new-chat-landing-agent-select").click();
  await studio.getByTestId(`new-chat-landing-agent-${target.agentId}`).click();

  await studio.getByTestId("new-chat-landing-workspace-chip").click();
  const pathInput = studio.getByTestId("workspace-picker-path-input");
  await pathInput.fill(target.workspace);
  await pathInput.press("Enter");

  const prompt = [
    "这是 One Creator Full E2E 的真实模型回执。不要修改文件，不要调用工具。",
    `请只回复这一行，不添加任何其他文字：${marker}`,
  ].join("\n");
  await studio.getByTestId("new-chat-landing-input").fill(prompt);
  const created = studio.waitForResponse((response) => response.request().method() === "POST"
    && new URL(response.url()).pathname === "/v1/sessions", { timeout: 180_000 });
  await expect(studio.getByTestId("new-chat-landing-submit")).toBeEnabled({ timeout: 30_000 });
  await studio.getByTestId("new-chat-landing-submit").click();
  expect((await created).ok()).toBe(true);
  await studio.waitForURL(/\/c\/[A-Za-z0-9._~-]+$/, { timeout: 180_000 });
  const id = decodeURIComponent(new URL(studio.url()).pathname.split("/").filter(Boolean).at(-1) ?? "");
  expect(id).toMatch(/^[A-Za-z0-9][A-Za-z0-9._~-]+$/);
  await expect(studio.locator('[data-testid="message-bubble"][data-role="assistant"]').filter({ hasText: marker }))
    .toBeVisible({ timeout: 300_000 });

  let detail: Record<string, unknown> = {};
  await expect.poll(async () => {
    const response = await studio.request.get(new URL(`/v1/sessions/${encodeURIComponent(id)}`, studioOrigin).toString());
    expect(response.ok()).toBe(true);
    detail = await response.json() as Record<string, unknown>;
    expect(detail.host_id).toBe(target.hostId);
    expect(detail.agent_id).toBe(target.agentId);
    return tokenTotal(detail);
  }, { timeout: 120_000, intervals: [2_000, 5_000, 10_000] }).toBeGreaterThan(0);

  return {
    id, label: target.label, machineRef: target.machineRef, harness: target.harness,
    totalTokens: tokenTotal(detail),
    modelNames: Object.keys((detail.usage_by_model as Record<string, unknown> | undefined) ?? {}),
  };
}
