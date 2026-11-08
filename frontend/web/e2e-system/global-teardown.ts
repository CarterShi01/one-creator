export default async function globalTeardown(): Promise<void> {
  if ((process.env.OC_E2E_MODE ?? "contract") !== "contract") return;
  const providerPort = process.env.OC_SYSTEM_E2E_PROVIDER_PORT ?? "5391";
  try {
    await fetch(`http://127.0.0.1:${providerPort}/__e2e/shutdown`, {
      method: "POST",
      signal: AbortSignal.timeout(3_000),
    });
    await new Promise((done) => setTimeout(done, 300));
  } catch {
    // Playwright still owns the webServer process and will terminate it. A
    // later supervisor start removes crash leftovers with the exact prefix.
  }
}
