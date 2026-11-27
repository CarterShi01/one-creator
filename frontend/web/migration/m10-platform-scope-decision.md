# M10 platform scope decision

> Historical decision. The 2026-11-26 product-evolution implementation supersedes
> its platform allocation: the installed client is the full workspace; private
> Web / phone use the light `/m` entry. See `frontend/README.md` and the current
> Surface manifest. This note does not remove any HTTP/MCP/OAuth/setup/link route.

- Decided by Founder: 2026-09-04 (Asia/Shanghai).
- Current product platforms: desktop Web and installable mobile Web application.
- Deferred from the current delivery: Capacitor/iOS and Tauri/Windows native containers, native signing and native
  store/update channels.
- Reason: concentrate the new product on the two active experience surfaces instead of spending the current cycle on
  operating-system containers.

This decision supersedes the native-container execution steps of M10/M11 for the current release, without rewriting
the frozen migration plan. Native work may restart only after a new Founder scope decision and fresh device-specific
acceptance criteria. No native dependency, generated project, entitlement or signing material remains in the current
worktree.

The mobile application is therefore the same responsive Next application delivered as an installable PWA. It keeps
same-origin Account/API/SSE behavior, exact route/deep-link semantics, safe-area navigation and a fail-closed offline
state; it does not claim long-running offline/background execution.
