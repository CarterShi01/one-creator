import type { EnrolledMachine, ManagedAgentLauncher, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import { setupOrigin } from "@oc/contract/agent-setup";

/** The Machine ref grammar the Client and device authorization both enforce. */
const MACHINE_REF = /^machine:\/\/[a-z0-9][a-z0-9._-]{0,127}$/;

/** Only deployment-owned, credential-free URLs enter copyable shell commands. */
function publicUrl(raw: string): string | null {
  try {
    if (/\s|[\x00-\x1f\x7f]/.test(raw)) return null;
    const url = new URL(raw);
    if (!["https:", "http:"].includes(url.protocol) || url.username || url.password || url.search || url.hash) return null;
    return url.href.replace(/\/+$/, "");
  } catch { return null; }
}

function shellQuote(value: string): string { return `'${value.replaceAll("'", "'\\''")}'`; }
function powershellQuote(value: string): string { return `'${value.replaceAll("'", "''")}'`; }

/** A missing catalog must not hide installation metadata or admitted Machines. */
export async function optionalAdapterCatalog(load: () => Promise<unknown>): Promise<ManagedAgentLauncher[]> {
  try {
    const result = await load() as { adapters?: ManagedAgentLauncher[] } | null;
    return Array.isArray(result?.adapters) ? result.adapters : [];
  } catch { return []; }
}

export function onboardingSetup(ocPublicUrl: string, providerPublicUrl: string, adapters: readonly ManagedAgentLauncher[] = []) {
  const oc = publicUrl(ocPublicUrl);
  const provider = publicUrl(providerPublicUrl);
  const origin = setupOrigin(ocPublicUrl);
  return {
    agent_setup_url: origin ? `${origin}/setup` : null,
    agent_instruction: origin ? `请先读取 ${origin}/api/setup 的机器可读合同，识别你自己的环境并在当前机器执行 OC 接入安装器。MCP 与 Provider Host 分别授权；未经我单独同意不要启用 Host，使用 --mcp-only。只把浏览器的一次性设备验证码交回当前 Agent，不传递密码或登录凭据。完成后说明新 Session 生效方式和原生 IDE 自动捕获限制。` : null,
    bootstrap_command: oc ? `curl -fsSL ${shellQuote(`${oc}/oc`)} | bash` : null,
    windows_claude_command: oc ? `irm ${powershellQuote(`${oc}/oc.ps1`)} | iex` : null,
    // The launcher need not be on PATH in a newly installed shell.
    connect_command: provider ? `"$HOME/.local/bin/oc" connect --server ${shellQuote(provider)}` : null,
    provider_url: provider,
    // Static support comes from OC's validated adapter catalog, never a
    // Provider-returned harness string converted into an executable command.
    managed_agent_launchers: adapters.map((item) => ({ ...item })),
  };
}

/** One client credential row as Account reports it; only Machine facts are read. */
export interface ClientCredentialRow {
  kind?: string | null;
  revoked?: boolean | null;
  machine_ref?: string | null;
  last_seen?: string | null;
}

type ProviderHost = RuntimeOnboarding["hosts"][number];

function newer(left: string | null, right: string | null): string | null {
  if (!left) return right;
  if (!right) return left;
  return right > left ? right : left;
}

/** Admitted Machines, joined to the Provider Host each one does or does not run.
 *
 * Admission is Account truth, so a Machine stays visible while the Provider is
 * unreadable; its resident state is then ``unknown`` rather than not enabled.
 * ``providerReadable`` must be false whenever the Provider observation failed,
 * because an empty Host list is indistinguishable from an unread one.
 */
export function enrolledMachines(
  credentials: readonly ClientCredentialRow[],
  hosts: readonly ProviderHost[],
  providerReadable: boolean,
  ocPublicUrl: string,
  providerPublicUrl: string,
): EnrolledMachine[] {
  const oc = publicUrl(ocPublicUrl);
  const provider = publicUrl(providerPublicUrl);
  const hostFor = new Map<string, ProviderHost>();
  for (const host of hosts) {
    const ref = String(host.machine_ref ?? "");
    if (MACHINE_REF.test(ref) && !hostFor.has(ref)) hostFor.set(ref, host);
  }
  const rows = new Map<string, EnrolledMachine>();
  for (const row of credentials) {
    const ref = String(row.machine_ref ?? "");
    // A revoked or non-client credential is not an admitted Machine, and an
    // unparsable ref must never reach a copyable command.
    if (row.kind !== "client" || row.revoked || !MACHINE_REF.test(ref)) continue;
    const lastSeen = row.last_seen ? String(row.last_seen) : null;
    const existing = rows.get(ref);
    if (existing) {
      existing.last_seen = newer(existing.last_seen, lastSeen);
      continue;
    }
    const host = hostFor.get(ref);
    rows.set(ref, {
      machine_ref: ref,
      label: host?.name?.trim() || null,
      last_seen: lastSeen,
      resident_state: !providerReadable ? "unknown" : host ? "enabled" : "not-enabled",
      host_ref: host?.ref ?? null,
      online: host ? host.online : null,
      enable_prompt: setupOrigin(ocPublicUrl) ? `请按照 ${oc}/setup#resident 并先读取 ${oc}/api/setup，核对当前机器是 ${ref}，复用已有 Agent 接入与 Host。说明 MCP 和后台执行的不同范围；只有我单独明确同意后才通过 oc enroll 启用 Host，并如实报告 Session 能力限制。` : null,
      // --machine is not optional: a Host with no Machine link is quarantined.
      enable_command: provider
        ? `"$HOME/.local/bin/oc" connect --server ${shellQuote(provider)} --machine ${shellQuote(ref)}`
        : null,
    });
  }
  return [...rows.values()].sort((left, right) => left.machine_ref.localeCompare(right.machine_ref));
}
