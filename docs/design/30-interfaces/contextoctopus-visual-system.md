---
doc: design
title: "ContextOctopus Visual System"
status: current
summary: "One brand language, a plain-language public website with its own signed-in home, a complete client-first frontend, shared Workspace features, and thin native OC chrome."
canon_ref: interfaces
last_reconciled: "2026-11-10"
owns: []
---

# ContextOctopus Visual System

Terminology: [Role](../glossary.md#role), [canon](../glossary.md#canon), [authority](../glossary.md#authority), [Host](../glossary.md#host).

## 1. Decision

ContextOctopus has one visual identity, but it does not have one universal page
component library.

```text
shared brand contract
  ├── public Website kit       explanation, downloads, and "My OC" (/account)
  └── product UI kit
        ├── shared workspace  one route/nav/controller/entity implementation
        │     ├── desktop     complete primary client; independent artifact
        │     └── browser     Web/mobile compatibility; may release later
        └── native OC host    titlebar, connection, local Brain lifecycle
```

The three surfaces share the mark, semantic color roles, product vocabulary,
type roles, spacing rhythm, focus treatment, and the Context Trace signature.
The Website keeps its dependency-free HTML/CSS components. The official Account
(`/account`, "My OC") is part of the Website: it uses the Website's stylesheet,
header and buttons, and imports nothing from the product except the official
Home contract types. It does not share page layouts with Cockpit.

This boundary is deliberate:

- Website must stay fast, independently deployable, and understandable by a
  person who is not technical: plain words, one main action per screen, English
  and Chinese, light and dark. Commands, checksums and release mechanics sit
  behind a disclosure, never in the first screen.
- A signed-in visitor's home on the Website is their own OC list (`/account`);
  the introduction is for people who have not signed in.
- OC is one installed product. Its native host manages the local lifecycle;
  an unprivileged Account view reuses official identity/Plan authorities.
  `/account` is also a browser recovery fallback; `/console` and `/app` are
  compatibility redirects, not separate product destinations.
- The native host keeps a compact connection/run control at the upper right.
  Desktop React supplies the complete business navigation and bottom account
  footer, using the same entity and query controllers as Web. Workspace is a
  full-width sandboxed view under the native titlebar, without a competing
  installation sidebar or a second Web product bar.
- Native connection/Account recovery stays available through closed focus links.
  Remote views have no native IPC. Connecting an Agent over MCP and choosing
  its wake level remain in the Agent-executed enrollment flow.
- Cockpit is a quiet, information-dense instrument workspace. Marketing-scale
  typography and decoration must not enter its daily work surface.

Implementation anchors: `official/site/src/styles.css:1`,
`frontend/workspace/src/design/styles/tokens.css:1`, and
`frontend/workspace/src/design/tokens.ts:1`.

Desktop navigation keeps the five existing domains and reveals one current or
previewed branch at a time. Duplicate domain tabs give way to the visible sidebar
but return when that navigation is collapsed. Object sections and their views
remain distinct. A 40px product path bar and compact utility/account footer leave
more room for work beneath the 48px native titlebar. Project directories are
optional docked/temporary context, not a permanent second global sidebar.

## 2. Product-specific direction

The product is a privately deployed context space that all of a person's Agents
share: every Agent reads and writes the same projects, tasks and decisions, and
the space runs on the person's own computer or server. The tone on every surface
is **calm precision** (沉稳精密): light first, dark following the system, restrained
colour, plain words, one clear action per screen. The visual identity combines two ideas:

1. **Durable field** — cool, quiet neutral surfaces that feel stable and do not
   compete with the work.
2. **Context Trace** — a precise teal line connecting an Agent, a record, and a
   private Cockpit. A single coral pulse identifies the human activation point.

The logo is an octopus, because the product is named after one: a round head,
two eyes, six visible arms, and one raised arm holding a coral dot — the thing it
keeps for you. It is a simple, friendly figure, not a detailed illustration; the
branching Context Trace remains the motif for diagrams and connections.

## 3. Shared foundations

### 3.1 Color roles

| Role | Value | Meaning |
|---|---:|---|
| Abyss | `#0B1117` | primary ink and dark product chrome |
| Canvas | `#F3F6F8` | shared page field |
| Instrument | `#FFFFFF` | readable working surface |
| Graphite | `#18242D` | primary product text |
| Steel | `#5F6F7A` | supporting text and quiet navigation |
| Rule | `#DDE5EA` | structural separation |
| Trace | `#087985` | current path, connection, live context |
| Trace soft | `#E7F3F4` | selected or connected surface |
| Trace bright | `#5CC6CF` | the logo and accents on a dark ground |
| Pulse | `#FF6652` | the dot in the logo; nothing else |

Operational colors remain separate: attention `#9A5A00`, critical `#B4232D`,
and success `#247A4B`. Pulse is not an error color, and Trace is not applied to
every link or icon. The product's one filled action is Trace with the
`--oc-color-on-trace` text colour (white on light, near-black on dark); the
Website's primary action is neutral ink (Abyss on light, inverted on dark).

### 3.2 Type roles

- Website display: Schibsted Grotesk. It carries the public thesis and is never
  imported into dense Cockpit views.
- Website body: Source Sans 3. Both fall back to the stable system CJK fonts
  below for Chinese; Chinese headings use no negative letter-spacing.
- Product display/body: Red Hat Display and Red Hat Text for Latin, followed by
  stable system CJK fallbacks (`PingFang SC`, `Microsoft YaHei UI`, and
  `Noto Sans CJK SC`).
- Labels, counts and metadata use the body face with tabular figures
  (`--oc-font-data`). Monospace (`--oc-font-code`) is for code, commands and
  identifiers only. No uppercase, letter-spaced English labels above Chinese titles.
- Product scale: page title 18px, section title 15–18px, body 13–14px,
  metadata 12px, nothing below 11px.

Type sizes may differ by surface; roles, weight hierarchy, and sentence-case
behavior do not.

### 3.3 Shape, spacing, and motion

- Use a 4px base spacing unit and align major sections to an 8px rhythm.
- Product radius is 4px (small parts), 6px (controls) or 10px (frames and
  cards). A working interface is not a wall of floating cards. The Website is
  slightly softer: 14px surfaces and 10px buttons.
- Use alignment and quiet rules before shadows. Shadows are reserved for a
  temporary layer or a clearly elevated object.
- Product controls transition in 120–180ms. Respect reduced motion.
- Focus is always visible and uses a 3px outline with sufficient offset.
- Controls are 34px tall with a pointer and at least 44px on narrow screens
  (`--oc-control-size`).

#### Controls, states and words

- Every button, field and select starts from `frontend/workspace/src/design/styles/controls.css`:
  outlined by default, `.is-primary` for the one action a screen is for, `.quiet`
  for refresh/cancel/close, `.danger` for removal. A surface writes only what differs.
- State is a small pill or a dot with a word; never a coloured slab or a left stripe on text.
- An empty region says what it is for and what to do next; it does not draw an empty box.
- Chrome is Chinese and plain. Internal terms (authority, truth, digest, receipt,
  milestone codes) do not appear in titles, eyebrows or status text; provenance for
  engineers sits behind 「数据来源」 in the page footer, next to "更新于" in local time.
- Navigation icons are one line set (20px grid, 1.5 stroke) in `NavigationIcon`.

### 3.4 Shared identity asset

There is one logo, the octopus, and it is the only mark anywhere: the website,
the account, the Workspace (web and desktop), the mobile surface, the device
setup pages, the handbook, boot screens, favicons, application icons and the
share card. Letter marks such as `CO` are retired.

- **Definition**: `tools/brand/mark.mjs` holds the geometry (64×64 grid: a head
  with two cut-out eyes, six arms stroked at 5.4 with round ends, and the dot)
  and the colours.
- **Generated files**: `node tools/brand/build-brand-assets.mjs` writes the two
  favicons, the desktop icon source and the share card; `--png` also renders the
  desktop icon, the web-app icons and the share card image.
- **Repeated copies**: `BrandMark` (product), `Mark` (website account), the
  website pages, the two boot screens and the handbook header repeat the
  geometry verbatim. `tools/verify-contextoctopus-visual-contract.mjs` fails
  when any copy differs, when a generated file is stale, or when a retired mark
  reappears.
- **Colour**: on a light ground the octopus is Trace; on a dark ground it is
  Trace bright; the dot is always Pulse. A surface chooses only the logo's size
  and, through CSS `color`, which of the two it is.
- **On a tile** (favicons and application icons): an Abyss tile with the Trace
  bright octopus. Maskable web-app icons fill the square and keep the octopus in
  the safe centre.
- Do not recolour the dot, redraw the arms, add a face expression, or set the
  logo in any other colour.

## 4. Surface expression

| Property | Website | OC app / Account settings | Private Cockpit |
|---|---|---|---|
| Primary job | understand, download, and reach "My OC" | establish/join OC; manage identity and settings | perform and inspect work |
| Density | low, plain-language | low–medium | high |
| Dominant type | expressive display | product display | product UI/CJK |
| Signature | any assistant → one OC Trace | Account-to-OC custody Trace | current route and live context Trace |
| Pulse use | mark only | mark only | mark only; operations use semantic status colors |
| Navigation | small public header with language switch | Account header and task actions | stable product shell and business tree |
| Component ownership | Website kit | product UI kit | product UI kit + floorplans |

The transition must feel like entering progressively deeper layers of the same
product: download → open OC → establish or join → authorize → work.
Account sign-in opens the system browser and returns to the native app; it
never enables machine execution. Browser Workspace remains directly usable.
It must not feel like several products, or require a Console detour.

The exact promise `Keep the work. Change the agent.` is a cross-surface brand
contract. The Website's thesis is the positioning itself (`所有 Agent，共用一份上下文。` /
`One shared context for all your agents.`); the promise (Chinese: `工作留下，AI 随你换。`)
is one of its three benefits and stays in the footer. Dense Cockpit chrome uses the same mark, color roles and named
`Account & settings` and `Open OC app` transitions. A brand mark always
returns to the current surface home; it never hides a cross-surface transition.

## 5. Code boundary

### Reuse

Account and Cockpit should reuse only stable product foundations:

- brand mark and product name;
- semantic tokens and focus behavior;
- accessible button, field, dialog, status, and navigation primitives when the
  interaction is genuinely identical;
- wording constants such as `Account`, `Plan`, `Component`, and `Cockpit`.

### Do not reuse

- Website hero, pricing, story, and marketing navigation components do not
  enter the product bundle.
- Account identity, Plan, and OC-installation layouts do not become Cockpit
  floorplans.
- Cockpit tables, trees, boards, graph views, and runtime instruments do not
  enter Website or Account merely to look consistent.
- No package may depend on another surface's page CSS.

The token contract may be represented in more than one independently shipped
CSS artifact, but automated verification must detect drift in the shared roles.

## 6. External evidence

- [Vercel Geist](https://vercel.com/geist/introduction) separates foundations,
  brand assets, and reusable components while defining one consistent Web
  experience.
- [Vercel typography](https://vercel.com/geist/typography) explicitly assigns
  different scales to marketing heroes, dashboard headings, labels, and dense
  copy.
- [Linear's 2026 interface refresh](https://linear.app/now/behind-the-latest-design-refresh)
  keeps a shared design system while reducing visual competition in a dense
  work surface; its token recipe is synchronized with the implemented system.
- [Sentry S.C.R.A.P.S.](https://blog.sentry.io/sentry-has-a-bold-new-look/)
  describes reusable assets and patterns that bring the public brand into the
  application without turning the application into a marketing page.
- [Tailscale's device Web interface](https://tailscale.com/docs/features/client/device-web-interface)
  coexists with its official Admin Console and is separately deployed on a
  user's device, evidence for retaining private local operation independently
  of official account availability, not for retaining a required OC Console.
- [Codex authentication](https://developers.openai.com/codex/auth/) provides
  the desktop/CLI-to-system-browser-to-client sign-in precedent. OC reuses its
  own account authority, with explicit confirmation and a PKCE-bound return.

These products are evidence for the boundary, not visual templates to copy.

## 7. Incremental implementation

1. **Identity and foundation** — use one mark geometry; reconcile Canvas, Trace,
   Rule, and product font roles; preserve surface density.
2. **Product primitives** — consolidate only repeated Account/Cockpit controls
   that have the same behavior and accessibility contract.
3. **Context Trace** — make the Website handoff, Account custody boundary, and
   Cockpit active-context treatment recognizable variants of one signature.
4. **Drift gate** — verify shared color roles, mark geometry, focus visibility,
   narrow-screen layout, and reduced-motion behavior in CI.

Each step must ship behind existing route and API contracts and pass visual,
accessibility, responsive, and production smoke review. A visual unification is
not allowed to reduce Cockpit information density or Website performance.
