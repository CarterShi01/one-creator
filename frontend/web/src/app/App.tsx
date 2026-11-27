import { lazy, Suspense, useEffect, useState } from "react";
import { privateWebHref } from "@frontend/frontend-core";
import { safeOrigin, serverInfoApi } from "@/query/server-info.api";

/** Official Account paths belong to the official website, never to this OC server. */
const OFFICIAL_ACCOUNT_PATHS = new Set(["/account", "/console", "/app"]);
const DeviceSetupApplication = lazy(() => import("./setup/DeviceSetupApplication").then((module) => ({ default: module.DeviceSetupApplication })));
const MobileNextApplication = lazy(() => import("../mobile-next").then((module) => ({ default: module.MobileNextApplication })));

export function isDeviceSetupEntry(location: Pick<Location, "pathname" | "search"> = window.location): boolean {
  const path = location.pathname.replace(/\/$/, "") || "/";
  return path === "/setup" || path === "/link"
    || new URLSearchParams(location.search).get("setup") === "1";
}

export function App() {
  return <Suspense fallback={<main role="status">正在打开 OC…</main>}><Entry /></Suspense>;
}
function Entry() {
  const path = window.location.pathname.replace(/\/$/, "") || "/";
  if (isDeviceSetupEntry()) return <DeviceSetupApplication />;
  if (OFFICIAL_ACCOUNT_PATHS.has(path)) return <OfficialAccountRedirect />;
  if (path === "/m" || path.startsWith("/m/")) return <MobileNextApplication />;
  return <PrivateWebEntry />;
}

function PrivateWebEntry() {
  const [target] = useState(() => privateWebHref(`${window.location.pathname}${window.location.search}${window.location.hash}`));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    window.history.replaceState(null, "", target);
    setReady(true);
  }, [target]);
  return ready ? <MobileNextApplication /> : <main role="status">正在打开私有实例轻量工作台…</main>;
}

/**
 * The server Edge already redirects these paths to the official website. This
 * covers development servers and stale links: go to the official Account page
 * when this OC announces an official origin, otherwise back to the Workspace.
 */
function OfficialAccountRedirect() {
  useEffect(() => {
    let cancelled = false;
    void serverInfoApi.get().then((info) => safeOrigin(info.official_origin), () => null).then((origin) => {
      if (cancelled) return;
      window.location.replace(origin ? `${origin}/account${window.location.search}` : "/cockpit");
    });
    return () => { cancelled = true; };
  }, []);
  return null;
}
