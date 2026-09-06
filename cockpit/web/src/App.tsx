import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Login } from "@/components/Login";
import { OFFLINE, UNAUTHORIZED_EVENT, fetchMe, logout, type PrincipalInfo } from "./api";
import { normalizeWorkbenchUrl } from "./workbench-url";
import {
  resetWorkbenchSso,
  resumeOidcAuthorization,
  shouldResumeOidcAuthorization,
  workbenchLogoutUrl,
} from "./workbench-sso";

/**
 * The frontend side of the admission gate.
 *
 * Three states, not two — a checking state is necessary. Defaulting to
 * logged-out would flash the login page for an already-logged-in person on
 * every refresh; defaulting to logged-in would show a not-logged-in person
 * a screen of failed fetches first. Either default puts false information
 * in front of a person.
 *
 * The criterion comes from a server endpoint, never anything stored
 * locally: the session is an HttpOnly cookie, invisible to the frontend,
 * so only the server is qualified to answer whether someone is logged in.
 */
type Auth =
  | { state: "checking" }
  | { state: "out" }
  | { state: "in"; user: string | null; bypass: boolean; principal: PrincipalInfo };

function App() {
  const [auth, setAuth] = useState<Auth>({ state: "checking" });

  const check = useCallback(async () => {
    // offline development never touches the backend, so the admission
    // gate is never queried either — otherwise "fully offline" would only
    // be half true
    if (OFFLINE) return setAuth({ state: "in", user: null, bypass: false, principal: {
      kind: "founder", id: "offline", permission_revision: 1,
      permissions: ["account.manage", "assistant.use", "schedule.manage", "automation.manage", "runtime.workbench", "runtime.infrastructure", "team.govern", "team.optimize", "information.manage", "architecture.use"],
    } });

    try {
      const me = await fetchMe();
      if (me.authed && me.principal && shouldResumeOidcAuthorization()) {
        resumeOidcAuthorization();
        return;
      }
      setAuth(me.authed && me.principal
        ? { state: "in", user: me.user, bypass: me.bypass === true, principal: me.principal }
        : { state: "out" });
    } catch {
      // failing to reach the identity endpoint at all means the service is
      // unreachable, not "not logged in" — never paper over a network
      // failure with the login page. Letting it through lets the shell
      // itself report that the panel is unreachable, the actual cause
      setAuth({ state: "in", user: null, bypass: false, principal: {
        kind: "founder", id: "unavailable", permissions: [], permission_revision: 0,
      } });
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  // a session expiring mid-use: any request hitting a 401 broadcasts it,
  // caught here to fall back to the login page
  useEffect(() => {
    const onExpired = () => setAuth({ state: "out" });
    window.addEventListener(UNAUTHORIZED_EVENT, onExpired);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onExpired);
  }, []);

  if (auth.state === "checking") return null;
  if (auth.state === "out")
    return <Login onDone={(result) => {
      if (shouldResumeOidcAuthorization()) {
        resumeOidcAuthorization();
        return;
      }
      setAuth({ state: "in", user: result.user, bypass: false, principal: result.principal });
    }} />;

  return (
    <Shell
      user={auth.user}
      principal={auth.principal}
      loginBypass={auth.bypass}
      onLogout={async () => {
        await logout().catch(() => undefined); // exits the UI even if the cookie fails to clear, never stranding
// someone inside
        resetWorkbenchSso();
        const runtimeUrl = normalizeWorkbenchUrl(
          import.meta.env.VITE_OMNIGENT_WORKBENCH_URL,
          import.meta.env.PROD,
          window.location.origin,
        );
        const runtimeLogout = workbenchLogoutUrl(runtimeUrl);
        if (runtimeLogout) {
          window.location.replace(runtimeLogout);
          return;
        }
        setAuth({ state: "out" });
      }}
    />
  );
}

export default App;
