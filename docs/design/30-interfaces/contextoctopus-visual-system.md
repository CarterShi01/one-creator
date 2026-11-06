---
doc: design
title: "ContextOctopus Visual System"
status: current
summary: "One brand language, two component systems, and three purpose-specific surfaces for Website, Console, and private Cockpit."
canon_ref: interfaces
last_reconciled: "2026-11-04"
owns: []
---

# ContextOctopus Visual System

Terminology: [Role](../glossary.md#role), [canon](../glossary.md#canon).

## 1. Decision

ContextOctopus has one visual identity, but it does not have one universal page
component library.

```text
shared brand contract
  ├── public Website kit       marketing, explanation, conversion
  └── product UI kit
        ├── official Console   account, Plan, deployment, Cockpit links
        └── private Cockpit    projects, work, expert teams, Agent context
```

The three surfaces share the mark, semantic color roles, product vocabulary,
type roles, spacing rhythm, focus treatment, and the Context Trace signature.
The Website keeps its dependency-free HTML/CSS components. Console and Cockpit
may share low-level React product primitives because they ship in the same Web
application, but they do not share page layouts.

This boundary is deliberate:

- Website must stay fast, independently deployable, and expressive enough to
  explain the product.
- Console is a calm, low-density bridge between an Account and its private
  Cockpits.
- Cockpit is a quiet, information-dense instrument workspace. Marketing-scale
  typography and decoration must not enter its daily work surface.

Implementation anchors: `website/src/styles.css:1`,
`cockpit/web-next/src/design/styles/tokens.css:1`, and
`cockpit/web-next/src/design/tokens.ts:1`.

## 2. Product-specific direction

The subject is a durable, private context layer that lets work survive a change
of Agent. The visual identity therefore combines two ideas:

1. **Durable field** — cool, quiet neutral surfaces that feel stable and do not
   compete with the work.
2. **Context Trace** — a precise teal line connecting an Agent, a record, and a
   private Cockpit. A single coral pulse identifies the human activation point.

The octopus is expressed as a networked mark and branching context paths, not as
a literal mascot or decorative tentacle illustration.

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
| Pulse | `#FF6652` | brand activation point; used sparingly |

Operational colors remain separate: attention `#9A5A00`, critical `#B4232D`,
and success `#247A4B`. Pulse is not an error color, and Trace is not applied to
every link or icon.

### 3.2 Type roles

- Website display: Schibsted Grotesk. It carries the public thesis and is never
  imported into dense Cockpit views.
- Website body: Source Sans 3.
- Product display/body: Red Hat Display and Red Hat Text for Latin, followed by
  stable system CJK fallbacks (`PingFang SC`, `Microsoft YaHei UI`, and
  `Noto Sans CJK SC`).
- Data and utility labels: Red Hat Mono or IBM Plex Mono with system monospace
  fallbacks.

Type sizes may differ by surface; roles, weight hierarchy, and sentence-case
behavior do not.

### 3.3 Shape, spacing, and motion

- Use a 4px base spacing unit and align major sections to an 8px rhythm.
- Radius is 0, 4, or 6px. A working interface is not a wall of floating cards.
- Use alignment and quiet rules before shadows. Shadows are reserved for a
  temporary layer or a clearly elevated object.
- Product controls transition in 120–180ms. Respect reduced motion.
- Focus is always visible and uses a 3px outline with sufficient offset.
- Primary touch targets are at least 44px on narrow screens.

### 3.4 Shared identity asset

The canonical mark has a central context node, eight outward paths, and one
Pulse endpoint. Website may render it in open space; Console and Cockpit place
the same geometry in their product chrome. `CO` remains an accessible text
fallback, not a competing logo.

## 4. Surface expression

| Property | Website | Official Console | Private Cockpit |
|---|---|---|---|
| Primary job | understand and start | manage Account and Cockpit links | perform and inspect work |
| Density | low, editorial | low–medium | high |
| Dominant type | expressive display | product display | product UI/CJK |
| Signature | Agent-to-record Trace | Account-to-Cockpit custody Trace | current route and live context Trace |
| Pulse use | primary CTA and mark | mark or one activation moment | mark only; operations use semantic status colors |
| Navigation | small public header | Account header and task actions | stable product shell and business tree |
| Component ownership | Website kit | product UI kit | product UI kit + floorplans |

The transition must feel like entering progressively deeper layers of the same
product: public promise → official control plane → private work plane. It must
not feel like three cloned pages, or three unrelated companies.

The exact promise `Keep the work. Change the agent.` is a cross-surface brand
contract. Website uses it as the public thesis; Console repeats it as the ready
Cockpit thesis. Dense Cockpit chrome does not repeat marketing copy, but uses
the same mark, color roles and named `Console` transition. A brand mark always
returns to the current surface home; it never hides a cross-surface transition.

## 5. Code boundary

### Reuse

Console and Cockpit should reuse only stable product foundations:

- brand mark and product name;
- semantic tokens and focus behavior;
- accessible button, field, dialog, status, and navigation primitives when the
  interaction is genuinely identical;
- wording constants such as `Account`, `Plan`, `Component`, and `Cockpit`.

### Do not reuse

- Website hero, pricing, story, and marketing navigation components do not
  enter the product bundle.
- Console placement, Plan, and Cockpit-link layouts do not become Cockpit
  floorplans.
- Cockpit tables, trees, boards, graph views, and runtime instruments do not
  enter Website or Console merely to look consistent.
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
  user's device, a useful precedent for ContextOctopus Console and private
  Cockpit.

These products are evidence for the boundary, not visual templates to copy.

## 7. Incremental implementation

1. **Identity and foundation** — use one mark geometry; reconcile Canvas, Trace,
   Rule, and product font roles; preserve surface density.
2. **Product primitives** — consolidate only repeated Console/Cockpit controls
   that have the same behavior and accessibility contract.
3. **Context Trace** — make the Website handoff, Console custody boundary, and
   Cockpit active-context treatment recognizable variants of one signature.
4. **Drift gate** — verify shared color roles, mark geometry, focus visibility,
   narrow-screen layout, and reduced-motion behavior in CI.

Each step must ship behind existing route and API contracts and pass visual,
accessibility, responsive, and production smoke review. A visual unification is
not allowed to reduce Cockpit information density or Website performance.
