import { useEffect } from "react";
import { CockpitNextApplication } from "./shell/CockpitNextApplication";
import { DeviceSetupApplication } from "./setup/DeviceSetupApplication";
import { MobileNextApplication } from "../mobile-next";
import { ACCOUNT_HOME_PATH } from "@/platform/product-entry";
import { HomeApplication } from "../home/HomeApplication";

export function App() {
  const path = window.location.pathname.replace(/\/$/, "") || "/";
  if (path === "/setup" || path === "/link"
      || new URLSearchParams(window.location.search).get("setup") === "1") return <DeviceSetupApplication />;
  if (path === "/app" || path === "/console") return <LegacyApplicationRedirect />;
  if (path === ACCOUNT_HOME_PATH) return <HomeApplication />;
  if (path === "/m" || path.startsWith("/m/")) return <MobileNextApplication />;
  return <CockpitNextApplication />;
}

function LegacyApplicationRedirect() {
  useEffect(() => {
    window.location.replace(`${ACCOUNT_HOME_PATH}${window.location.search}${window.location.hash}`);
  }, []);
  return null;
}
