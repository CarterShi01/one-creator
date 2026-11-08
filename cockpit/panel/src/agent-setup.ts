import type { AgentSetupContract } from "../../contract/runtime-onboarding.js";
import { setupOrigin, validateAgentSetup } from "../../contract/agent-setup.js";

export { setupOrigin, validateAgentSetup };

const MAX_BYTES = 32 * 1024;

export async function readAgentSetup(
  appUrl: string, publicUrl: string, fetcher: typeof fetch = fetch,
): Promise<AgentSetupContract> {
  const origin = setupOrigin(publicUrl);
  if (!origin || !appUrl) throw new Error("setup_not_configured");
  const response = await fetcher(`${appUrl.replace(/\/+$/, "")}/api/setup`, {
    method: "GET", headers: { accept: "application/json" },
    credentials: "omit", redirect: "error", signal: AbortSignal.timeout(10_000),
  });
  if (!response.ok || !response.headers.get("content-type")?.startsWith("application/json")) {
    throw new Error("setup_unavailable");
  }
  if (Number(response.headers.get("content-length")) > MAX_BYTES) throw new Error("invalid_setup_contract");
  const reader = response.body?.getReader();
  if (!reader) throw new Error("invalid_setup_contract");
  const chunks: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.length;
      if (size > MAX_BYTES) throw new Error("invalid_setup_contract");
      chunks.push(value);
    }
  } finally { await reader.cancel(); }
  return validateAgentSetup(JSON.parse(Buffer.concat(chunks).toString("utf8")), origin);
}
