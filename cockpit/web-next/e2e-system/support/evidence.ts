import { writeFile } from "node:fs/promises";
import type { Page, TestInfo } from "@playwright/test";

export interface TransportEntry {
  readonly method: string;
  readonly path: string;
  readonly status: number;
}

export interface JourneyCheckpoint {
  readonly case_id: string;
  readonly step: string;
  readonly at: string;
  readonly page_url: string;
  readonly visible: string;
  readonly authority?: Readonly<Record<string, unknown>>;
  readonly founder_review: string;
}

export function observeTransport(page: Page, entries: TransportEntry[]): void {
  page.on("response", (response) => {
    const request = response.request();
    const path = new URL(response.url()).pathname;
    if (path.startsWith("/api/")) entries.push({ method: request.method(), path, status: response.status() });
  });
}

export async function checkpoint(
  page: Page,
  testInfo: TestInfo,
  timeline: JourneyCheckpoint[],
  item: Omit<JourneyCheckpoint, "at" | "page_url">,
  options: { readonly screenshot?: boolean } = {},
): Promise<void> {
  if (options.screenshot !== false) {
    const filename = `${String(timeline.length + 1).padStart(2, "0")}-${item.case_id.toLowerCase()}-${item.step}.png`;
    const path = testInfo.outputPath(filename);
    await page.screenshot({ path, fullPage: true });
    await testInfo.attach(filename, { path, contentType: "image/png" });
  }
  timeline.push({ ...item, at: new Date().toISOString(), page_url: page.url() });
}

export async function attachJourneyEvidence(
  testInfo: TestInfo,
  journeyId: string,
  mode: string,
  timeline: JourneyCheckpoint[],
  transport: TransportEntry[],
): Promise<void> {
  const path = testInfo.outputPath("timeline.json");
  await writeFile(path, `${JSON.stringify({
    schema_version: "oc.system-e2e-timeline/2",
    journey: journeyId,
    mode,
    timeline,
    transport,
  }, null, 2)}\n`, "utf8");
  await testInfo.attach("timeline.json", { path, contentType: "application/json" });
}
