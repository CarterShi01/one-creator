import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { probeQueries } from "@/query";
import { DeploymentProbeView, type ProbeLine } from "@/ui/enterprise";
import { CockpitNextApplication } from "./shell/CockpitNextApplication";
import { DeviceSetupApplication } from "./setup/DeviceSetupApplication";
import { MobileNextApplication } from "../mobile-next";
import { ACCOUNT_HOME_PATH } from "@/platform/product-entry";
import { HomeApplication } from "../home/HomeApplication";
import { DesktopSignInApplication } from "./setup/DesktopSignInApplication";

const channel = import.meta.env.VITE_APP_CHANNEL ?? "next";
const buildRevision = import.meta.env.VITE_BUILD_REVISION ?? "local";

function lineFromQuery(
  label: string,
  pending: boolean,
  error: Error | null,
  detail: string,
): ProbeLine {
  if (pending) return { label, state: "checking", detail: "正在验证" };
  if (error) return { label, state: "failed", detail: error.message };
  return { label, state: "passed", detail };
}

export function App() {
  const path = window.location.pathname.replace(/\/$/, "") || "/";
  if (path === "/setup" || path === "/link"
      || new URLSearchParams(window.location.search).get("setup") === "1") return <DeviceSetupApplication />;
  if (path === "/app" || path === "/console") return <LegacyApplicationRedirect />;
  if (path === ACCOUNT_HOME_PATH) return <HomeApplication />;
  if (path === "/desktop-auth") return <DesktopSignInApplication />;
  if (path === "/milestones/m1") return <DeploymentProbe />;
  if (path === "/m" || path.startsWith("/m/")) return <MobileNextApplication />;
  return <CockpitNextApplication />;
}

function DeploymentProbe() {
  const health = useQuery(probeQueries.health());
  const principal = useQuery(probeQueries.principal());

  const principalDetail = principal.data?.authed
    ? `${principal.data.principal?.kind ?? "unknown"}:${principal.data.principal?.id ?? principal.data.user ?? "unknown"}`
    : principal.data?.login_required
      ? "登录门已启用；当前会话未认证"
      : "开发环境未启用登录门";

  const lines: ProbeLine[] = [
    { label: "Next bundle", state: "passed", detail: `revision ${buildRevision}` },
    lineFromQuery(
      "Panel API",
      health.isPending,
      health.error,
      health.data?.facade ? "已连接 · OC App facade" : "已连接",
    ),
    lineFromQuery("Principal", principal.isPending, principal.error, principalDetail),
    { label: "Canonical release", state: "passed", detail: "唯一 Cockpit Web 产物" },
  ];

  const checking = health.isPending || principal.isPending;
  const failed = health.isError || principal.isError;

  return (
    <DeploymentProbeView
      channel={channel}
      buildRevision={buildRevision}
      overallState={checking ? "checking" : failed ? "failed" : "passed"}
      lines={lines}
      previewHref={ACCOUNT_HOME_PATH}
      onRetry={() => {
        void health.refetch();
        void principal.refetch();
      }}
    />
  );
}

function LegacyApplicationRedirect() {
  useEffect(() => {
    window.location.replace(`${ACCOUNT_HOME_PATH}${window.location.search}${window.location.hash}`);
  }, []);
  return null;
}
