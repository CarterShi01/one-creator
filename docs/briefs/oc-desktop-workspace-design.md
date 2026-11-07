# Professional OC desktop: shared product workspace, distinct shell

Date: 2026-11-07.
Status: implementation contract.

## Goal and observed root cause

The installed application must present the complete OC business product, not
an installation dashboard. Existing desktop code reserves a 240px utility
sidebar and 76px header, then renders the full Web application inside the
remaining rectangle. The Web application already owns its own first/second/
third-level navigation. Two shells compete for space and product identity;
when no OC is connected the installation page is the only visible content.

The fix is not copying business pages into `desktop/ui` or manually recreating
their navigation. One workspace controller, route resolver, navigation model,
query layer and set of entity surfaces must serve browser and desktop.

The product retains Agent-led enrollment: the native app does not discover,
install or take control of arbitrary Agents. It is not a vendor LLM chat client.
Codex/Copilot-like professionalism means clear hierarchy, restrained chrome,
keyboard navigation and an uninterrupted work surface, not copying their
branding, inventing a chat runtime or hiding OC's actual business entities.

## Shared entity/functional coverage

| OC area | Shared UI responsibility | Desktop treatment |
|---|---|---|
| Messages | attention, disposition and business source refs | same actual page/mutations, quieter frame |
| External Agent observations | Provider reports and freshness | same authority/limitations |
| Agent | runtime, connections, knowledge, automations | same routes, sessions and scoped control |
| Space/Projects | tree, object overview/content/work and Task/DAG details | shared nested navigation and object-level tabs |
| Team | roles/capabilities, build, governance, learning | same lazy-loaded domain surfaces |
| Notebook/Architecture | owner content and structural views | same deep links and queries |
| System | access, integrations, health, infrastructure | same privileges and recovery semantics |
| Account/plan | official identity and existing settings | app entry opens official Account; private membership remains separate |
| Connection/Brain lifecycle | current OC location, local start/stop, recovery | native, explicitly scoped utility page |

Component preferences and authorization still filter availability. Desktop
does not make hidden/unauthorized surfaces accessible by rendering a new menu.
Disconnected or unauthenticated states must explain what is missing rather
than presenting fabricated content.

## Architecture and directory responsibilities

```text
desktop/
  main + lib/        native window, remote-view lifecycle, connection, PKCE
  ui/               trusted connection/account bootstrap and recovery only
                     no business menus, DTOs or shadow domain state

cockpit/web-next/src/
  app/workspace/    shared controller, route/focus lifecycle, surface dispatch
  app/shell/        browser and desktop compositions, not duplicated use cases
  app/navigation/   one primary/nested navigation model and actions
  app/chrome/       reusable brand/account controls and desktop-specific chrome
  platform/         presentation context and existing browser/native contracts
  surfaces/         existing domain/entity features, presentation-neutral
  query/            shared APIs, scoped queries/mutations and cache rules
  state/            per-workspace UI/preferences, not business authority
  floorplans/ui/    stable object/page patterns and token-based primitives
```

Extract the existing monolithic shell's surface dispatch and shared behavior
into coherent workspace modules where it clarifies reuse. Avoid a plugin
framework or per-platform copies of domain code. Browser-specific mobile
sheets/navigation stay in its shell; desktop composition consumes the same
resolved route, preferences, enabled components and principal.

## Desktop presentation contract

The native host loads `/cockpit?surface=desktop`. The `surface` hint affects
presentation only, is never an authorization signal and grants no native API.
A first-class presentation module reads the hint once for the document and
retains it across internal route/navigation updates and reload/deep-link paths.
It must not use private tokens, a remote-configurable preload or unchecked
global `window.oc` assumptions.

The native header is small and consistent, with current connection/run state
at the upper right. While displaying Workspace, the remote view uses the full
width below that header: the native utility sidebar is not simultaneously
displayed. Desktop React owns the complete business tree and its account/help
footer at the lower left. Account/native connection actions use only the
existing safe `contextoctopus` focus routes; no remote management IPC.

The browser retains its existing Web/mobile shell and cross-surface links.
Desktop may choose a distinct sidebar/header/command-palette composition;
both shells call the same navigation and entity controllers.

After official Account opens a private OC through scoped SSO, the native host
retains desktop presentation on the final canonical Workspace URL. It never
changes the signed handoff or callback URL, credentials or cookie scope.

## Professional interaction/visual treatment

- Single 224px-class sidebar, complete first-level areas with expandable nested
  groups; object views retain their established internal tabs.
- Compact neutral header/breadcrumb/action hierarchy instead of duplicate
  product logos, debug milestone labels or large onboarding banners.
- Native and product chrome use aligned brand colors, restrained surfaces,
  readable CJK text, consistent 36-40px controls and clear focus states.
- `Ctrl/Cmd+K` navigation palette: jump only to registered available product
  destinations, not invented global semantic search or an LLM chat.
- Sidebar collapse, keyboard Escape/focus return, reload, Back/Forward and
  navigation depth preserve the existing preferences/route contract.
- Account popovers at the bottom open upward; private logout and official
  account-management links remain correctly scoped.
- Loading, no OC, expired identity, offline, missing Provider and unavailable
  domain states are not disguised as an empty functioning dashboard.
- Browser/phone Web Push opt-in is not mounted in the native desktop shell.
  Native notifications are not implemented or implied; message queries and
  business disposition remain shared.

## Acceptance

- Actual Electron-connected desktop displays all enabled OC primary branches
  and the same internal Agent/Space/Team/System destinations as Web.
- Representative entity pages, nested route restoration and real fixture-backed
  mutations work in both shells; no duplicated business API implementations.
- Exactly one business sidebar, no second Web product bar inside a native frame.
- User can always reach native connection recovery and official account entry.
- Remote Workspace/Account content has no Node/preload/management IPC.
- Desktop shell fits minimum native size and resized windows; command palette,
  collapse/expand, long names, focus and offline/error cases are tested.
- Browser/mobile existing navigation and authorization/component filtering stay
  compatible.
- Type-check/build/lint, route/nav contracts, browser accessibility and actual
  packaged Windows startup are verified locally; real Mac/Provider/identity
  deployment acceptance remains separately documented.
