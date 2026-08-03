import { useCallback, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { Login } from "@/components/Login";
import { OFFLINE, UNAUTHORIZED_EVENT, fetchMe, logout, type PrincipalInfo } from "./api";

/**
 * 准入闸的前端一侧。
 *
 * 三态而不是两态:`checking` 是必要的 —— 默认"没登录"会让已登录的人每次刷新先闪一下登录页,
 * 默认"已登录"则会让没登录的人先看到一屏拉取失败。两种都是在人脸上摆假信息。
 *
 * 判据来自服务端的 `/api/me`,不是本地存的任何东西:会话是 HttpOnly cookie、前端**看不见**它,
 * 所以"我登没登录"这件事只有服务端有资格回答。
 */
type Auth =
  | { state: "checking" }
  | { state: "out" }
  | { state: "in"; user: string | null; bypass: boolean; principal: PrincipalInfo };

function App() {
  const [auth, setAuth] = useState<Auth>({ state: "checking" });

  const check = useCallback(async () => {
    // 离线开发不碰后端,准入闸自然也不问 —— 否则"完全离线"就成了半句话
    if (OFFLINE) return setAuth({ state: "in", user: null, bypass: false, principal: { kind: "founder", id: "offline" } });

    try {
      const me = await fetchMe();
      setAuth(me.authed && me.principal
        ? { state: "in", user: me.user, bypass: me.bypass === true, principal: me.principal }
        : { state: "out" });
    } catch {
      // 连 /api/me 都问不到 = 服务不可达。这不是"没登录",别用登录页盖掉一个网络故障 ——
      // 放行让 Shell 自己去报"面板服务不可达",那才是真因由。
      setAuth({ state: "in", user: null, bypass: false, principal: { kind: "founder", id: "unavailable" } });
    }
  }, []);

  useEffect(() => {
    void check();
  }, [check]);

  // 会话中途过期:任何请求吃到 401 都会广播(api.ts),这里接住并退回登录页
  useEffect(() => {
    const onExpired = () => setAuth({ state: "out" });
    window.addEventListener(UNAUTHORIZED_EVENT, onExpired);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onExpired);
  }, []);

  if (auth.state === "checking") return null;
  if (auth.state === "out")
    return <Login onDone={(result) => setAuth({ state: "in", user: result.user, bypass: false, principal: result.principal })} />;

  return (
    <Shell
      user={auth.user}
      principal={auth.principal}
      loginBypass={auth.bypass}
      onLogout={async () => {
        await logout().catch(() => undefined); // cookie 清不掉也照样退出界面,别把人卡在里面
        setAuth({ state: "out" });
      }}
    />
  );
}

export default App;
