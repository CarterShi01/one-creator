import type { AutomationRunnerView, ProjectAutomationReadinessView, ProjectSessionStartReceipt, ProjectSessionStartRequest, RuntimeCenterPage, RuntimeRunnerMutation, WorkspaceInstancePage } from "@oc/contract/runtime-center";
import { ocReader } from "./views/client";
import { archiveRuntimeSession, mutateRunner, probeRunner, projectAutomationReadiness, runtimeCenter,
  runtimeWorkspaces, startProjectSession, updateProjectAutomation } from "./views/runtime";

export const runtimeApi = {
  center: (signal?: AbortSignal, cursor = ""): Promise<RuntimeCenterPage> => runtimeCenter(ocReader, cursor, 50, signal),
  archiveSession: (sessionRef: string, archived = true) =>
    archiveRuntimeSession(ocReader, sessionRef, archived) as Promise<Record<string, unknown>>,
  startProjectSession: (request: ProjectSessionStartRequest) =>
    startProjectSession(ocReader, { ...request } as Record<string, unknown>) as Promise<ProjectSessionStartReceipt>,
  workspaces: (project: string, signal?: AbortSignal) =>
    runtimeWorkspaces<WorkspaceInstancePage>(ocReader, project, "", signal),
  runner: (request: RuntimeRunnerMutation) =>
    mutateRunner(ocReader, { ...request } as Record<string, unknown>) as Promise<Record<string, unknown>>,
  runnerProbe: (runnerRef: string) =>
    probeRunner<{ readonly runner: AutomationRunnerView; readonly ready: boolean }>(ocReader, runnerRef),
  projectReadiness: (project: string, signal?: AbortSignal) =>
    projectAutomationReadiness<ProjectAutomationReadinessView>(ocReader, project, signal),
  automation: (project: string, request: { readonly enabled: boolean; readonly max_concurrency?: number; readonly default_runner_ref?: string; readonly expected_revision?: number }) =>
    updateProjectAutomation(ocReader, project, { ...request }) as Promise<Record<string, unknown>>,
};
