/**
 * Agent / runtime views, ported from the Panel routes `/api/runtime/*`,
 * `/api/agent-center`, `/api/runtime-center`, `/api/mobile-next/work-items`,
 * `/api/projects/:p/automation*` and `/api/agent-knowledge*`.
 *
 * Deployment addresses that Panel read from its environment
 * (`OC_PANEL_PUBLIC_URL`, `OC_OMNIGENT_WORKBENCH_URL`) now come from
 * `GET /v1/server-info` and are passed in as `DeploymentAddresses`.
 */
import type { AgentCenterPage } from "@oc/contract/agent-center";
import type { MobileNextWorkPage } from "@oc/contract/mobile-next";
import type { RuntimeCenterPage } from "@oc/contract/runtime-center";
import type { EnrolledMachine, RuntimeConnectionSetup, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import { agentCenterPage } from "./agent-center";
import { mobileNextWorkPage } from "./mobile-next";
import { taskDag } from "./project-tasks";
import { rejected, type OcReader } from "./reader";
import { enrolledMachines, onboardingSetup, optionalAdapterCatalog, type ClientCredentialRow } from "./runtime-onboarding";
import { hasPermission, type ViewPrincipal } from "./space";

export interface DeploymentAddresses {
  /** The public OC origin used in copyable install commands (Panel `OC_PANEL_PUBLIC_URL`). */
  readonly publicOrigin: string;
  /** The public Workbench URL (Panel `OC_OMNIGENT_WORKBENCH_URL`). */
  readonly workbenchUrl: string;
  readonly workbenchSsoEnabled: boolean;
}

export async function runtimeOnboardingPage(
  reader: OcReader,
  principal: ViewPrincipal,
  addresses: DeploymentAddresses,
  tolerateProviderFailure = false,
): Promise<RuntimeOnboarding> {
  const ocUrl = addresses.publicOrigin;
  const providerUrl = addresses.workbenchUrl;
  const adapters = await optionalAdapterCatalog(() => reader.get("/v1/hands/agent-adapters"));
  const setup = onboardingSetup(ocUrl, providerUrl, adapters);
  try {
    const observation = await reader.get("/v1/hands/onboarding") as Omit<RuntimeOnboarding, "setup" | "machines"> | null;
    if (!observation) throw new Error("runtime_onboarding_not_deployed");
    // Admission is Account truth and Hosts are Provider truth. Composing them
    // keeps an admitted Machine listed while the Provider is unreadable.
    let machines: EnrolledMachine[] | null = null;
    try {
      const credentials = await reader.account("/v1/account/hands", "GET");
      machines = enrolledMachines(
        (credentials?.hands ?? []) as ClientCredentialRow[],
        observation.hosts ?? [],
        observation.availability === "available" && !observation.error,
        ocUrl,
        providerUrl,
      );
    } catch { machines = null; }
    return { ...observation, machines, setup };
  } catch (error) {
    if (!tolerateProviderFailure) throw error;
    return {
      schema_version: "oc.runtime-onboarding/1",
      inventory_scope: "oc_configured_provider",
      availability: "unavailable",
      observed_at: null,
      owner_ref: `principal://${principal.id}`,
      error: {
        code: "runtime_onboarding_unavailable",
        message: error instanceof Error ? error.message : String(error),
      },
      hosts: [],
      machines: null,
      setup,
    };
  }
}

/** `/api/runtime/onboarding`: an unreadable observation is an error, not an empty page. */
export async function runtimeOnboarding(reader: OcReader, principal: ViewPrincipal, addresses: DeploymentAddresses): Promise<RuntimeOnboarding> {
  try {
    return await runtimeOnboardingPage(reader, principal, addresses);
  } catch (error) {
    const status = (error as { status?: unknown }).status;
    throw rejected(typeof status === "number" ? status : 503, "runtime_onboarding_unavailable");
  }
}

/** `/api/runtime/connection-setup`: deployment metadata that never waits on the Provider. */
export async function runtimeConnectionSetup(reader: OcReader, principal: ViewPrincipal, addresses: DeploymentAddresses): Promise<RuntimeConnectionSetup> {
  const adapters = await optionalAdapterCatalog(() => reader.get("/v1/hands/agent-adapters"));
  return {
    ...onboardingSetup(addresses.publicOrigin, addresses.workbenchUrl, adapters),
    can_open_workbench: hasPermission(principal, "runtime.workbench"),
    sso_enabled: addresses.workbenchSsoEnabled,
  } as RuntimeConnectionSetup;
}

function pageParams(cursor: string, limit: number, code: string): URLSearchParams {
  if (cursor.length > 256 || !Number.isInteger(limit) || limit < 1 || limit > 100) throw rejected(400, code);
  const params = new URLSearchParams({ session_limit: String(limit) });
  if (cursor) params.set("session_cursor", cursor);
  return params;
}

async function runtimeCenterRead(reader: OcReader, params: URLSearchParams, signal?: AbortSignal): Promise<RuntimeCenterPage> {
  const value = await reader.get(`/v1/runtime-center?${params.toString()}`, signal);
  if (value == null) throw rejected(404, "not_found");
  return value as RuntimeCenterPage;
}

export function runtimeCenter(reader: OcReader, cursor = "", limit = 50, signal?: AbortSignal): Promise<RuntimeCenterPage> {
  return runtimeCenterRead(reader, pageParams(cursor, limit, "invalid_runtime_cursor"), signal);
}

export async function agentCenter(
  reader: OcReader,
  principal: ViewPrincipal,
  addresses: DeploymentAddresses,
  cursor = "",
  limit = 50,
  signal?: AbortSignal,
): Promise<AgentCenterPage> {
  const params = pageParams(cursor, limit, "invalid_agent_center_cursor");
  const [runtime, connections] = await Promise.all([
    runtimeCenterRead(reader, params, signal),
    runtimeOnboardingPage(reader, principal, addresses, true),
  ]);
  return agentCenterPage(runtime, connections);
}

export async function mobileNextWork(reader: OcReader, signal?: AbortSignal): Promise<MobileNextWorkPage> {
  const runtime = await runtimeCenterRead(reader, new URLSearchParams({ session_limit: "100" }), signal);
  return mobileNextWorkPage(runtime, async (project, taskId) => taskDag(project, await reader.get(
    `/v1/work/dag?project=${encodeURIComponent(project)}&task_id=${encodeURIComponent(taskId)}&limit=100`,
  )));
}

const PROJECT = /^[A-Za-z0-9._~-]{1,128}$/;
const RUNNER = /^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$/;
const SESSION = /^[A-Za-z0-9][A-Za-z0-9._~-]{0,255}$/;

export function startProjectSession(reader: OcReader, row: Record<string, unknown>): Promise<unknown> {
  const allowed = new Set(["project", "workspace_ref", "provider_agent_ref", "idempotency_key"]);
  const project = String(row.project ?? "");
  const workspaceRef = String(row.workspace_ref ?? "");
  const agentRef = String(row.provider_agent_ref ?? "");
  const idempotencyKey = String(row.idempotency_key ?? "");
  if (Object.keys(row).some((key) => !allowed.has(key))
      || !PROJECT.test(project)
      || !workspaceRef || workspaceRef.length > 256
      || !agentRef || agentRef.length > 256
      || !idempotencyKey || idempotencyKey.length > 256) {
    throw rejected(400, "invalid_project_session_start");
  }
  return reader.post("/v1/runtime-session/start", {
    project, workspace_ref: workspaceRef, provider_agent_ref: agentRef, idempotency_key: idempotencyKey,
  });
}

export function archiveRuntimeSession(reader: OcReader, sessionRef: string, archived: boolean): Promise<unknown> {
  if (!SESSION.test(sessionRef) || typeof archived !== "boolean") throw rejected(400, "invalid_session_lifecycle_action");
  return reader.post("/v1/runtime-session/archive", { session_ref: sessionRef, archived });
}

export function probeRunner<T>(reader: OcReader, runnerRef: string): Promise<T> {
  if (!RUNNER.test(runnerRef)) throw rejected(404, "not_found");
  return reader.get(`/v1/automation/runner/probe?runner_ref=${encodeURIComponent(runnerRef)}`) as Promise<T>;
}

const RUNNER_CREATE_FIELDS = ["action", "runner_ref", "name", "machine_ref", "hand", "profile", "agent_ref", "max_concurrency", "status"];

/** Create (`action: "create"`) or update an automation runner. */
export function mutateRunner(reader: OcReader, row: Record<string, unknown>): Promise<unknown> {
  const creating = row.action === "create";
  const allowed = new Set(creating ? RUNNER_CREATE_FIELDS : [...RUNNER_CREATE_FIELDS, "expected_revision"]);
  if (Object.keys(row).some((key) => !allowed.has(key))) throw rejected(400, "invalid_runner_mutation", "unknown field");
  const runnerRef = String(row.runner_ref ?? "");
  if (!RUNNER.test(runnerRef)) throw rejected(400, "invalid_runner_mutation", "invalid runner_ref");
  const payload: Record<string, unknown> = { ...row, runner_ref: runnerRef };
  delete payload.action;
  return reader.post(creating ? "/v1/automation/runners" : "/v1/automation/runners/update", payload);
}

export function projectAutomationReadiness<T>(reader: OcReader, project: string, signal?: AbortSignal): Promise<T> {
  if (!PROJECT.test(project)) throw rejected(404, "not_found");
  return reader.get(`/v1/automation/project/readiness?project=${encodeURIComponent(project)}`, signal) as Promise<T>;
}

export function updateProjectAutomation(reader: OcReader, project: string, row: Record<string, unknown>): Promise<unknown> {
  if (!PROJECT.test(project)) throw rejected(404, "not_found");
  const allowed = new Set(["enabled", "max_concurrency", "default_runner_ref", "expected_revision"]);
  if (Object.keys(row).some((key) => !allowed.has(key))) throw rejected(400, "invalid_project_automation", "unknown field");
  return reader.post("/v1/automation/project", { project, ...row });
}

export function runtimeWorkspaces<T>(reader: OcReader, project: string, cursor = "", signal?: AbortSignal): Promise<T> {
  if (project && !PROJECT.test(project) || cursor.length > 256) throw rejected(400, "invalid_workspace_query");
  const params = new URLSearchParams({ limit: "50" });
  if (project) params.set("project", project);
  if (cursor) params.set("cursor", cursor);
  return reader.get(`/v1/workspaces?${params.toString()}`, signal) as Promise<T>;
}
